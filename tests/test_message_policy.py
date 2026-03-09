"""Tests for WhatsApp freeform/template outbound policy."""

from datetime import timedelta

from app.domain.enums import ChatState, OutboundMessageKind
from app.domain.models import ChatSession, ChatSlots, OutboundMessage
from app.services.message_policy_service import can_send_freeform, choose_message_kind, must_use_template
from app.utils.dates import add_hours, utc_now


def _session() -> ChatSession:
    return ChatSession(
        phone_number="+14165550190",
        state=ChatState.COLLECTING_CUSTOMER_NAME,
        slots=ChatSlots(),
        active=True,
        conversation_id="conv_policy",
    )


def test_freeform_allowed_inside_24h_window() -> None:
    session = _session()
    session.last_inbound_at = utc_now() - timedelta(hours=2)
    assert can_send_freeform(session) is True
    assert must_use_template(session) is False


def test_template_required_outside_24h_window() -> None:
    session = _session()
    session.last_inbound_at = utc_now() - timedelta(hours=25)
    assert can_send_freeform(session) is False
    assert must_use_template(session) is True


def test_template_outbound_passes_unchanged() -> None:
    session = _session()
    session.last_inbound_at = utc_now() - timedelta(hours=30)
    outbound = OutboundMessage(
        kind=OutboundMessageKind.TEMPLATE,
        body="Template message",
        template_name="HX123",
        template_variables={"body": "Template message"},
    )
    adjusted = choose_message_kind(session, outbound)
    assert adjusted.kind == OutboundMessageKind.TEMPLATE
    assert adjusted.template_name == "HX123"


def test_non_template_outbound_is_downgraded_to_template_outside_window() -> None:
    session = _session()
    session.customer_service_window_expires_at = add_hours(utc_now(), -1)
    outbound = OutboundMessage(
        kind=OutboundMessageKind.BUTTONS,
        body="Would you like to confirm?",
    )
    adjusted = choose_message_kind(session, outbound)
    assert adjusted.kind == OutboundMessageKind.TEMPLATE
    assert adjusted.template_name == "service_update_generic"
    assert adjusted.template_variables.get("body") == "Would you like to confirm?"
