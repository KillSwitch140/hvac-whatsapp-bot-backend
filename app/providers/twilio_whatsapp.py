"""Twilio WhatsApp provider adapter with safe local fallbacks."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.config import settings
from app.domain.enums import MessageType
from app.domain.models import ButtonOption, InboundMessage, ListSection
from app.utils.dates import utc_now
from app.utils.logging import get_logger
from app.utils.text import normalize_text

try:
    from twilio.rest import Client as TwilioClient
except Exception:  # pragma: no cover - optional dependency in some test environments
    TwilioClient = None  # type: ignore[assignment]

logger = get_logger(__name__)

_PROVIDER_NAME = "twilio_whatsapp"
_PRIMARY_MENU_BUTTON_IDS = ("menu_book_new", "menu_cancel", "menu_other")
_OTHER_MENU_BUTTON_IDS = ("menu_reschedule", "menu_pricing", "menu_back")
_YES_NO_BUTTON_IDS = ("yes", "no")


class TwilioWhatsAppProvider:
    """Adapter for parsing/sending WhatsApp messages via Twilio."""

    def __init__(
        self,
        account_sid: str | None = None,
        auth_token: str | None = None,
        whatsapp_number: str | None = None,
    ) -> None:
        self.account_sid = (account_sid if account_sid is not None else settings.twilio_account_sid).strip()
        self.auth_token = (auth_token if auth_token is not None else settings.twilio_auth_token).strip()
        self.whatsapp_number = (
            whatsapp_number if whatsapp_number is not None else settings.twilio_whatsapp_number
        ).strip()

        self._client: TwilioClient | None = None
        if self.account_sid and self.auth_token and TwilioClient is not None:
            self._client = TwilioClient(self.account_sid, self.auth_token)
        elif self.account_sid and self.auth_token and TwilioClient is None:
            logger.warning("Twilio credentials provided but twilio package is not installed.")

    @property
    def is_configured(self) -> bool:
        return bool(self._client and self.whatsapp_number)

    def parse_inbound_webhook(self, payload: dict[str, Any]) -> InboundMessage:
        """Map a Twilio webhook payload to a normalized InboundMessage."""
        phone_number = self._first_value(payload, "From", "from", "WaId", "waid", "phone_number") or ""
        provider_message_id = (
            self._first_value(payload, "MessageSid", "SmsMessageSid", "message_sid", "message_id")
            or f"wa_{uuid4().hex}"
        )

        text = self._first_value(payload, "Body", "body", "text")
        button_id = self._first_value(
            payload,
            "ButtonPayload",
            "ButtonId",
            "button_payload",
            "button_id",
            "InteractiveButtonReplyId",
            "interactive_button_reply_id",
        )
        button_title = self._first_value(
            payload,
            "ButtonText",
            "button_text",
            "button_title",
            "InteractiveButtonReplyTitle",
            "interactive_button_reply_title",
        )
        list_row_id = self._first_value(
            payload,
            "ListRowId",
            "ListId",
            "list_row_id",
            "list_id",
            "InteractiveListReplyId",
            "interactive_list_reply_id",
        )
        list_row_title = self._first_value(
            payload,
            "ListTitle",
            "ListRowTitle",
            "list_title",
            "list_row_title",
            "InteractiveListReplyTitle",
            "interactive_list_reply_title",
        )

        return InboundMessage(
            provider=_PROVIDER_NAME,
            provider_message_id=provider_message_id,
            phone_number=phone_number,
            profile_name=self._first_value(payload, "ProfileName", "WaName", "profile_name", "wa_name"),
            timestamp=self._parse_timestamp(payload),
            message_type=self._infer_message_type(
                text=text,
                button_id=button_id,
                list_row_id=list_row_id,
            ),
            text=text,
            button_id=button_id,
            button_title=button_title,
            list_row_id=list_row_id,
            list_row_title=list_row_title,
            raw_payload=dict(payload),
        )

    def send_text(self, to: str, body: str) -> dict[str, Any]:
        """Send plain text when configured, otherwise return a local mock response."""
        to_address = self._ensure_whatsapp_address(to)
        from_address = self._ensure_whatsapp_address(self.whatsapp_number)

        if self.is_configured and self._client is not None:
            message = self._client.messages.create(
                from_=from_address,
                to=to_address,
                body=body,
            )
            return {
                "status": "sent",
                "reason_code": "sent_ok",
                "provider": _PROVIDER_NAME,
                "provider_message_id": message.sid,
                "to": to_address,
                "body": body,
            }

        logger.info(
            "Twilio mock send_text | to=%s | from=%s | body=%s",
            to_address,
            from_address,
            body,
        )
        return {
            "status": "mock",
            "reason_code": "provider_not_configured",
            "provider": _PROVIDER_NAME,
            "provider_message_id": f"mock_{uuid4().hex}",
            "to": to_address,
            "body": body,
        }

    def send_buttons(
        self,
        to: str,
        body: str,
        buttons: list[ButtonOption],
        button_text: str | None = None,
    ) -> dict[str, Any]:
        """Send WhatsApp quick-reply buttons via Content SID when configured."""
        if not buttons:
            return self.send_text(to=to, body=body)

        button_signature = tuple(normalize_text(button.id).casefold() for button in buttons)
        content_sid = self._content_sid_for_button_signature(button_signature)
        if content_sid:
            content_vars: dict[str, Any] | None = None
            if button_signature == _YES_NO_BUTTON_IDS:
                content_vars = {"1": body}

            try:
                return self._send_content(
                    to=to,
                    content_sid=content_sid,
                    variables=content_vars,
                    mode="buttons",
                )
            except Exception as exc:
                logger.warning(
                    "Twilio interactive send failed; falling back to text | to=%s | error=%s",
                    to,
                    exc,
                )
                fallback_result = self.send_text(to=to, body=body)
                fallback_result["status"] = "fallback"
                fallback_result["reason_code"] = "interactive_send_exception_fallback"
                fallback_result["fallback_from"] = "buttons"
                return fallback_result

        options = "\n".join(f"{index}. {button.title}" for index, button in enumerate(buttons, start=1))
        fallback = f"{body}\n\n{button_text or 'Reply with one option:'}\n{options}"
        logger.info("Twilio interactive buttons fallback to text (Content SID not configured).")
        fallback_result = self.send_text(to=to, body=fallback)
        fallback_result["status"] = "fallback"
        fallback_result["reason_code"] = "content_template_not_configured"
        fallback_result["fallback_from"] = "buttons"
        return fallback_result

    def send_list(self, to: str, body: str, sections: list[ListSection]) -> dict[str, Any]:
        """Send list-like content with a text fallback for this phase."""
        if not sections:
            return self.send_text(to=to, body=body)

        lines: list[str] = [body, ""]
        option_number = 1
        for section in sections:
            lines.append(section.title)
            for row in section.rows:
                lines.append(f"{option_number}. {row.title}")
                option_number += 1
            lines.append("")

        logger.info("Twilio interactive list fallback to text for provider compatibility.")
        fallback_result = self.send_text(to=to, body="\n".join(lines).strip())
        fallback_result["status"] = "fallback"
        fallback_result["reason_code"] = "interactive_list_text_fallback"
        fallback_result["fallback_from"] = "list"
        return fallback_result

    def send_template(
        self,
        to: str,
        template_name: str,
        variables: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send a WhatsApp template-style message through Twilio Content API when possible.

        Twilio requires a Content SID (`HX...`) and JSON-serialized variables.
        """
        return self._send_content(
            to=to,
            content_sid=template_name,
            variables=variables or {},
            mode="template",
        )

    def _content_sid_for_button_signature(self, button_signature: tuple[str, ...]) -> str:
        if button_signature == _PRIMARY_MENU_BUTTON_IDS:
            return settings.twilio_content_sid_menu_primary.strip()
        if button_signature == _OTHER_MENU_BUTTON_IDS:
            return settings.twilio_content_sid_menu_other.strip()
        if button_signature == _YES_NO_BUTTON_IDS:
            return settings.twilio_content_sid_yes_no.strip()
        return ""

    def _send_content(
        self,
        *,
        to: str,
        content_sid: str,
        variables: dict[str, Any] | None,
        mode: str,
    ) -> dict[str, Any]:
        content_variables = variables or {}
        to_address = self._ensure_whatsapp_address(to)
        from_address = self._ensure_whatsapp_address(self.whatsapp_number)

        if not self.is_configured or self._client is None:
            logger.info(
                "Twilio mock send_%s | to=%s | content_sid=%s | variables=%s",
                mode,
                to_address,
                content_sid,
                content_variables,
            )
            return {
                "status": "mock",
                "reason_code": "provider_not_configured",
                "provider": _PROVIDER_NAME,
                "provider_message_id": f"mock_{uuid4().hex}",
                "to": to_address,
                "template_name": content_sid,
                "variables": content_variables,
            }

        if not content_sid.startswith("HX"):
            logger.warning(
                "Twilio %s send skipped: content_sid is not a Content SID (HX...) | content_sid=%s",
                mode,
                content_sid,
            )
            return {
                "status": "unsupported_template",
                "reason_code": "content_sid_signature_mismatch",
                "provider": _PROVIDER_NAME,
                "to": to_address,
                "template_name": content_sid,
                "variables": content_variables,
            }

        create_kwargs: dict[str, Any] = {
            "from_": from_address,
            "to": to_address,
            "content_sid": content_sid,
        }
        if content_variables:
            create_kwargs["content_variables"] = json.dumps(content_variables)

        message = self._client.messages.create(**create_kwargs)
        return {
            "status": "sent",
            "reason_code": "sent_ok",
            "provider": _PROVIDER_NAME,
            "provider_message_id": message.sid,
            "to": to_address,
            "template_name": content_sid,
            "variables": content_variables,
        }

    @staticmethod
    def _first_value(payload: dict[str, Any], *keys: str) -> str | None:
        for key in keys:
            value = payload.get(key)
            if value is None:
                continue
            if isinstance(value, list):
                if not value:
                    continue
                return normalize_text(str(value[0]))
            return normalize_text(str(value))
        return None

    @staticmethod
    def _ensure_whatsapp_address(value: str) -> str:
        normalized = normalize_text(value)
        if not normalized:
            return normalized
        if normalized.startswith("whatsapp:"):
            return normalized
        return f"whatsapp:{normalized}"

    @classmethod
    def _infer_message_type(
        cls,
        *,
        text: str | None,
        button_id: str | None,
        list_row_id: str | None,
    ) -> MessageType:
        if button_id:
            return MessageType.BUTTON
        if list_row_id:
            return MessageType.LIST
        if text:
            return MessageType.TEXT
        return MessageType.UNKNOWN

    @staticmethod
    def _parse_timestamp(payload: dict[str, Any]) -> datetime:
        raw_timestamp = TwilioWhatsAppProvider._first_value(
            payload,
            "Timestamp",
            "timestamp",
            "DateCreated",
            "date_created",
            "MessageDate",
        )
        if not raw_timestamp:
            return utc_now()

        if raw_timestamp.isdigit():
            try:
                ts_value = int(raw_timestamp)
                if ts_value > 10_000_000_000:
                    ts_value = ts_value / 1000
                return datetime.fromtimestamp(ts_value, tz=timezone.utc)
            except (ValueError, OSError):
                return utc_now()

        iso_value = raw_timestamp.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(iso_value)
        except ValueError:
            return utc_now()

        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
