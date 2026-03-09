"""Prompt builders for narrow, state-aware structured extraction."""

from __future__ import annotations

from app.domain.enums import ChatState, Intent
from app.domain.models import ChatSlots

_STATE_RELEVANT_FIELDS: dict[ChatState, tuple[str, ...]] = {
    ChatState.INTENT_DETECTION: ("intent", "is_emergency", "confidence"),
    ChatState.COLLECTING_CUSTOMER_NAME: ("customer_name", "is_emergency", "confidence"),
    ChatState.COLLECTING_CITY: ("city", "is_emergency", "confidence"),
    ChatState.COLLECTING_BOOKING_REF: ("booking_id", "is_emergency", "confidence"),
    ChatState.COLLECTING_ISSUE_DESCRIPTION: (
        "issue_description",
        "requested_date",
        "requested_time_of_day",
        "is_emergency",
        "confidence",
    ),
    ChatState.OFFERING_SLOT: (
        "requested_date",
        "requested_time_of_day",
        "yes_no",
        "is_emergency",
        "confidence",
    ),
    ChatState.AFTER_HOURS_DISCLOSURE: ("yes_no", "is_emergency", "confidence"),
    ChatState.CONFIRMING_BOOKING: ("yes_no", "is_emergency", "confidence"),
    ChatState.PRICING_FOLLOWUP: ("yes_no", "intent", "is_emergency", "confidence"),
    ChatState.WRAP_UP: ("yes_no", "intent", "is_emergency", "confidence"),
}


def _format_slots(slots: ChatSlots) -> str:
    return (
        f"customer_name={slots.customer_name!r}, city={slots.city!r}, booking_id={slots.booking_id!r}, "
        f"issue_description={slots.issue_description!r}, requested_date={slots.requested_date!r}, "
        f"requested_time_of_day={slots.requested_time_of_day!r}, preferred_date={slots.preferred_date!r}, "
        f"preferred_start_time={slots.preferred_start_time!r}, preferred_end_time={slots.preferred_end_time!r}, "
        f"pricing_tier={slots.pricing_tier!r}, confirmed={slots.confirmed!r}, "
        f"after_hours_accepted={slots.after_hours_accepted!r}, more_help={slots.more_help!r}"
    )


def build_extraction_prompt(
    state: ChatState,
    intent: Intent | None,
    session_slots: ChatSlots,
    user_message: str | None,
) -> str:
    """Build a strict extraction prompt scoped to the current state."""
    allowed_fields = _STATE_RELEVANT_FIELDS.get(state, ("is_emergency", "confidence"))

    return (
        "Extract structured fields from one customer message for an HVAC WhatsApp assistant.\n"
        "You are an extraction component, not a chatbot.\n"
        "Do not write user-facing replies.\n"
        "Only return values that are strongly supported by the message.\n"
        "Never invent details.\n"
        "If uncertain, return null for that field.\n"
        "Mark is_emergency=true only for strong signals (gas leak, carbon monoxide, fire, smoke, sparks).\n"
        "yes_no must be one of: yes, no, null.\n"
        "intent must be one of: NEW_BOOKING, RESCHEDULE, CANCEL, PRICING, ESCALATE, UNKNOWN, null.\n"
        "requested_time_of_day must be one of: MORNING, AFTERNOON, EVENING, null.\n"
        f"Current state: {state.value}.\n"
        f"Current intent: {(intent.value if intent else 'null')}.\n"
        f"Relevant fields for this state: {', '.join(allowed_fields)}.\n"
        f"Current known slots: {_format_slots(session_slots)}.\n"
        f"Customer message: {user_message!r}.\n"
        "Return structured output only."
    )
