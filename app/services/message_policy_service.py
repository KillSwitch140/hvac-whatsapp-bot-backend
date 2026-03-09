"""WhatsApp outbound message policy for freeform vs template usage."""

from __future__ import annotations

from datetime import timedelta

from app.domain.enums import OutboundMessageKind
from app.domain.models import ChatSession, OutboundMessage
from app.utils.dates import utc_now
from app.utils.logging import get_logger

logger = get_logger(__name__)

WINDOW_HOURS = 24
DEFAULT_TEMPLATE_NAME = "service_update_generic"
DEFAULT_TEMPLATE_BODY = "We have an update regarding your HVAC request."


def can_send_freeform(session: ChatSession) -> bool:
    """Allow freeform messaging if user activity is within WhatsApp's 24-hour window."""
    now = utc_now()
    if session.customer_service_window_expires_at is not None:
        return now <= session.customer_service_window_expires_at
    if session.last_inbound_at is None:
        return False
    return now - session.last_inbound_at <= timedelta(hours=WINDOW_HOURS)


def must_use_template(session: ChatSession) -> bool:
    """Return True when outbound should use templates only."""
    return not can_send_freeform(session)


def choose_message_kind(session: ChatSession, outbound: OutboundMessage) -> OutboundMessage:
    """Return an outbound message compatible with current WhatsApp policy window."""
    if can_send_freeform(session):
        return outbound

    if outbound.kind == OutboundMessageKind.TEMPLATE:
        return outbound

    template_variables = dict(outbound.template_variables or {})
    if "body" not in template_variables:
        template_variables["body"] = outbound.body or DEFAULT_TEMPLATE_BODY

    logger.warning(
        "Freeform blocked outside 24-hour window; converting to template | phone=%s | kind=%s",
        session.phone_number,
        outbound.kind.value,
    )
    return OutboundMessage(
        kind=OutboundMessageKind.TEMPLATE,
        body=outbound.body or DEFAULT_TEMPLATE_BODY,
        template_name=outbound.template_name or DEFAULT_TEMPLATE_NAME,
        template_variables=template_variables,
    )


class MessagePolicyService:
    """Service wrapper for outbound policy decisions."""

    def can_send_freeform(self, session: ChatSession) -> bool:
        return can_send_freeform(session)

    def must_use_template(self, session: ChatSession) -> bool:
        return must_use_template(session)

    def choose_message_kind(self, session: ChatSession, outbound: OutboundMessage) -> OutboundMessage:
        return choose_message_kind(session, outbound)
