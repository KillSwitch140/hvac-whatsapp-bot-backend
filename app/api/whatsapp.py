"""WhatsApp inbound webhook route using provider adapters."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request

from app.config import settings
from app.domain.models import ChatSession, OutboundMessage
from app.orchestration.router import process_inbound_message
from app.providers.twilio_whatsapp import TwilioWhatsAppProvider
from app.repositories import get_repository_registry
from app.services.messaging_service import MessagingService
from app.utils.logging import get_logger
from app.utils.text import normalize_text

try:
    from twilio.request_validator import RequestValidator
except Exception:  # pragma: no cover - optional in some environments
    RequestValidator = None  # type: ignore[assignment]

logger = get_logger(__name__)

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

_provider = TwilioWhatsAppProvider()
_messaging_service = MessagingService(provider=_provider)


def _is_signature_verification_enabled() -> bool:
    return bool(settings.twilio_account_sid.strip() and settings.twilio_auth_token.strip())


def verify_twilio_request(request: Request, form_data: dict[str, Any]) -> bool:
    """Verify inbound Twilio webhook signatures when Twilio credentials are configured."""
    if settings.twilio_skip_signature_verification:
        logger.warning("Twilio signature verification is disabled by configuration.")
        return True

    if not _is_signature_verification_enabled():
        return True

    if RequestValidator is None:
        logger.warning("Twilio signature verification unavailable: twilio SDK request validator missing.")
        return False

    signature = request.headers.get("X-Twilio-Signature", "").strip()
    if not signature:
        logger.warning("Twilio signature missing on inbound webhook request.")
        return False

    validator = RequestValidator(settings.twilio_auth_token)
    normalized_params = {key: str(value) for key, value in form_data.items()}
    request_url = settings.twilio_signature_validation_url.strip() or str(request.url)
    is_valid = validator.validate(request_url, normalized_params, signature)
    if not is_valid:
        logger.warning("Invalid Twilio signature for inbound webhook request.")
    return is_valid


async def _parse_payload(request: Request) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "").lower()

    if "application/json" in content_type:
        payload = await request.json()
        if isinstance(payload, dict):
            return payload
        raise HTTPException(status_code=400, detail="JSON payload must be an object")

    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        if form:
            return {key: str(value) for key, value in form.items()}

    try:
        payload = await request.json()
        if isinstance(payload, dict):
            return payload
    except Exception:
        pass

    raw_body = (await request.body()).decode("utf-8")
    parsed = parse_qs(raw_body)
    return {key: values[0] if values else "" for key, values in parsed.items()}


async def _log_delivery_outcomes(
    *,
    session: ChatSession,
    outbound_messages: list[OutboundMessage],
    delivery_outcomes: list[dict[str, Any]],
) -> None:
    if not session.conversation_id:
        return
    if not delivery_outcomes:
        return

    try:
        repos = get_repository_registry()
        for idx, outcome in enumerate(delivery_outcomes):
            message_payload: dict[str, Any] | None = None
            if idx < len(outbound_messages):
                message_payload = outbound_messages[idx].model_dump(mode="json")

            await repos.turns.create_turn(
                conversation_id=session.conversation_id,
                direction="outbound",
                actor="system",
                message_type="DELIVERY",
                body=str(outcome.get("reason_code") or ""),
                payload={
                    "delivery": outcome,
                    "outbound_message": message_payload,
                },
                provider_message_id=outcome.get("provider_message_id"),
            )
    except Exception as exc:
        logger.warning(
            "Delivery outcome persistence failed | phone=%s | conversation_id=%s | error=%s",
            session.phone_number,
            session.conversation_id,
            exc,
        )


@router.post("/inbound")
async def whatsapp_inbound(request: Request) -> dict[str, Any]:
    """Process inbound WhatsApp payloads through the full orchestration flow."""
    if not settings.is_supabase_configured:
        raise HTTPException(
            status_code=503,
            detail="Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY.",
        )

    payload = await _parse_payload(request)
    if not verify_twilio_request(request, payload):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature.")

    inbound = _provider.parse_inbound_webhook(payload)
    if not normalize_text(inbound.phone_number):
        raise HTTPException(status_code=400, detail="Missing phone number")

    session, outbound_messages = await process_inbound_message(inbound)
    delivery_outcomes = _messaging_service.send_outbound_messages(
        phone_number=inbound.phone_number,
        messages=outbound_messages,
        session=session,
    )
    await _log_delivery_outcomes(
        session=session,
        outbound_messages=outbound_messages,
        delivery_outcomes=delivery_outcomes,
    )

    return {
        "status": "accepted",
        "provider": inbound.provider,
        "session_state": session.state.value,
        "outbound_count": len(outbound_messages),
    }
