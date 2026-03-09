"""Outbound messaging orchestration backed by provider adapters."""

from __future__ import annotations

from typing import Any

from app.domain.enums import OutboundMessageKind
from app.domain.models import ChatSession, OutboundMessage
from app.providers.twilio_whatsapp import TwilioWhatsAppProvider
from app.services.message_policy_service import MessagePolicyService
from app.utils.logging import get_logger

logger = get_logger(__name__)


class MessagingService:
    """Send normalized outbound messages through policy + provider adapters."""

    def __init__(
        self,
        provider: TwilioWhatsAppProvider | None = None,
        policy_service: MessagePolicyService | None = None,
    ) -> None:
        self.provider = provider or TwilioWhatsAppProvider()
        self.policy_service = policy_service or MessagePolicyService()

    def _apply_policy(self, session: ChatSession | None, message: OutboundMessage) -> OutboundMessage:
        if session is None:
            return message
        adjusted = self.policy_service.choose_message_kind(session, message)
        if adjusted.kind != message.kind:
            logger.warning(
                "Outbound adjusted by policy | phone=%s | from=%s | to=%s",
                session.phone_number,
                message.kind.value,
                adjusted.kind.value,
            )
        return adjusted

    @staticmethod
    def _normalize_send_outcome(
        *,
        original: OutboundMessage,
        outbound: OutboundMessage,
        provider_result: dict[str, Any] | None,
        error: Exception | None = None,
    ) -> dict[str, Any]:
        if error is not None:
            return {
                "delivery_status": "failed",
                "reason_code": "provider_send_exception",
                "provider": "twilio_whatsapp",
                "provider_message_id": None,
                "original_kind": original.kind.value,
                "final_kind": outbound.kind.value,
                "policy_adjusted": outbound.kind != original.kind,
                "error": str(error),
            }

        result = provider_result or {}
        status = str(result.get("status") or "unknown").casefold()
        reason_code = str(result.get("reason_code") or "").strip()

        if not reason_code:
            if outbound.kind == OutboundMessageKind.TEMPLATE and original.kind != OutboundMessageKind.TEMPLATE:
                reason_code = "policy_requires_template"
            elif status == "sent":
                reason_code = "sent_ok"
            elif status == "mock":
                reason_code = "provider_not_configured"
            elif status == "unsupported_template":
                reason_code = "provider_unsupported_template"
            elif status == "fallback":
                reason_code = "interactive_fallback_to_text"
            else:
                reason_code = "unknown_send_status"

        return {
            "delivery_status": status,
            "reason_code": reason_code,
            "provider": result.get("provider", "twilio_whatsapp"),
            "provider_message_id": result.get("provider_message_id"),
            "template_name": result.get("template_name"),
            "original_kind": original.kind.value,
            "final_kind": outbound.kind.value,
            "policy_adjusted": outbound.kind != original.kind,
            "provider_result": result,
        }

    @staticmethod
    def _log_send_outcome(phone_number: str, outcome: dict[str, Any]) -> None:
        delivery_status = str(outcome.get("delivery_status") or "")
        reason_code = str(outcome.get("reason_code") or "unknown_send_status")
        kind = str(outcome.get("final_kind") or "UNKNOWN")
        template_name = outcome.get("template_name")
        provider_message_id = outcome.get("provider_message_id")

        if delivery_status in {"failed", "fallback", "unsupported_template", "unknown"}:
            logger.warning(
                "Outbound send issue | phone=%s | kind=%s | status=%s | reason_code=%s | template=%s | provider_message_id=%s",
                phone_number,
                kind,
                delivery_status,
                reason_code,
                template_name,
                provider_message_id,
            )
        else:
            logger.info(
                "Outbound send result | phone=%s | kind=%s | status=%s | reason_code=%s | provider_message_id=%s",
                phone_number,
                kind,
                delivery_status,
                reason_code,
                provider_message_id,
            )

    def send_outbound_messages(
        self,
        phone_number: str,
        messages: list[OutboundMessage],
        session: ChatSession | None = None,
    ) -> list[dict[str, Any]]:
        outcomes: list[dict[str, Any]] = []
        for message in messages:
            outbound = self._apply_policy(session, message)
            try:
                result: dict | None = None
                if outbound.kind == OutboundMessageKind.TEXT:
                    result = self.provider.send_text(to=phone_number, body=outbound.body)
                elif outbound.kind == OutboundMessageKind.BUTTONS:
                    result = self.provider.send_buttons(
                        to=phone_number,
                        body=outbound.body,
                        buttons=outbound.buttons,
                        button_text=outbound.button_text,
                    )
                elif outbound.kind == OutboundMessageKind.LIST:
                    result = self.provider.send_list(
                        to=phone_number,
                        body=outbound.body,
                        sections=outbound.sections,
                    )
                elif outbound.kind == OutboundMessageKind.TEMPLATE:
                    template_name = outbound.template_name or "service_update_generic"
                    result = self.provider.send_template(
                        to=phone_number,
                        template_name=template_name,
                        variables=outbound.template_variables,
                    )
                else:
                    result = {
                        "status": "failed",
                        "reason_code": "unsupported_outbound_kind",
                        "provider": "twilio_whatsapp",
                    }
                outcome = self._normalize_send_outcome(
                    original=message,
                    outbound=outbound,
                    provider_result=result,
                )
                outcomes.append(outcome)
                self._log_send_outcome(phone_number, outcome)
            except Exception as exc:
                outcome = self._normalize_send_outcome(
                    original=message,
                    outbound=outbound,
                    provider_result=None,
                    error=exc,
                )
                outcomes.append(outcome)
                self._log_send_outcome(phone_number, outcome)
        return outcomes


_default_messaging_service = MessagingService()


def send_outbound_messages(
    phone_number: str,
    messages: list[OutboundMessage],
    session: ChatSession | None = None,
) -> list[dict[str, Any]]:
    """Compatibility wrapper used by existing routes."""
    return _default_messaging_service.send_outbound_messages(
        phone_number=phone_number,
        messages=messages,
        session=session,
    )
