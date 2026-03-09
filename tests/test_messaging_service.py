"""Tests for structured outbound send outcomes in messaging service."""

from datetime import timedelta

from app.domain.enums import ChatState, OutboundMessageKind
from app.domain.models import ButtonOption, ChatSession, ChatSlots, OutboundMessage
from app.services.messaging_service import MessagingService
from app.utils.dates import utc_now


class _FakeProvider:
    def send_text(self, to: str, body: str) -> dict:
        return {
            "status": "sent",
            "reason_code": "sent_ok",
            "provider": "twilio_whatsapp",
            "provider_message_id": "SM_TEXT_1",
            "to": to,
            "body": body,
        }

    def send_buttons(self, to: str, body: str, buttons, button_text=None) -> dict:
        return {
            "status": "fallback",
            "reason_code": "content_template_not_configured",
            "provider": "twilio_whatsapp",
            "provider_message_id": "SM_BTN_1",
            "to": to,
            "body": body,
        }

    def send_list(self, to: str, body: str, sections) -> dict:
        return {
            "status": "fallback",
            "reason_code": "interactive_list_text_fallback",
            "provider": "twilio_whatsapp",
            "provider_message_id": "SM_LIST_1",
            "to": to,
            "body": body,
        }

    def send_template(self, to: str, template_name: str, variables=None) -> dict:
        return {
            "status": "sent",
            "reason_code": "sent_ok",
            "provider": "twilio_whatsapp",
            "provider_message_id": "SM_TPL_1",
            "to": to,
            "template_name": template_name,
            "variables": variables or {},
        }


class _ErrorProvider(_FakeProvider):
    def send_text(self, to: str, body: str) -> dict:
        raise RuntimeError("provider unavailable")


def _session() -> ChatSession:
    return ChatSession(
        phone_number="whatsapp:+14165557777",
        state=ChatState.COLLECTING_CUSTOMER_NAME,
        slots=ChatSlots(),
        active=True,
        conversation_id="conv_msg_service",
    )


def test_send_outbound_messages_returns_fallback_reason_codes() -> None:
    service = MessagingService(provider=_FakeProvider())  # type: ignore[arg-type]
    session = _session()
    session.last_inbound_at = utc_now() - timedelta(minutes=10)

    outcomes = service.send_outbound_messages(
        phone_number=session.phone_number,
        session=session,
        messages=[
            OutboundMessage(
                kind=OutboundMessageKind.BUTTONS,
                body="Choose one",
                buttons=[ButtonOption(id="a", title="A")],
                button_text="Select",
            )
        ],
    )

    assert len(outcomes) == 1
    assert outcomes[0]["delivery_status"] == "fallback"
    assert outcomes[0]["reason_code"] == "content_template_not_configured"
    assert outcomes[0]["policy_adjusted"] is False


def test_send_outbound_messages_tracks_policy_adjustment_to_template() -> None:
    service = MessagingService(provider=_FakeProvider())  # type: ignore[arg-type]
    session = _session()
    session.last_inbound_at = utc_now() - timedelta(hours=26)

    outcomes = service.send_outbound_messages(
        phone_number=session.phone_number,
        session=session,
        messages=[
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="Hello outside window",
            )
        ],
    )

    assert len(outcomes) == 1
    assert outcomes[0]["original_kind"] == OutboundMessageKind.TEXT.value
    assert outcomes[0]["final_kind"] == OutboundMessageKind.TEMPLATE.value
    assert outcomes[0]["policy_adjusted"] is True


def test_send_outbound_messages_captures_provider_exception_reason() -> None:
    service = MessagingService(provider=_ErrorProvider())  # type: ignore[arg-type]
    session = _session()
    session.last_inbound_at = utc_now() - timedelta(minutes=10)

    outcomes = service.send_outbound_messages(
        phone_number=session.phone_number,
        session=session,
        messages=[OutboundMessage(kind=OutboundMessageKind.TEXT, body="test")],
    )

    assert len(outcomes) == 1
    assert outcomes[0]["delivery_status"] == "failed"
    assert outcomes[0]["reason_code"] == "provider_send_exception"
