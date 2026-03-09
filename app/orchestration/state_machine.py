"""Deterministic chat state transition logic."""

from __future__ import annotations

from app.domain.enums import ChatState, Intent, PricingTier
from app.domain.models import ChatSession, SlotOption
from app.orchestration.handlers import parse_city, parse_name
from app.utils.gta import is_gta_city
from app.utils.text import is_blank, looks_like_booking_reference, normalize_text


def _enter_confirming_booking(session: ChatSession) -> None:
    session.state = ChatState.CONFIRMING_BOOKING
    session.slots.confirmed = False


def apply_user_input(
    session: ChatSession,
    text: str | None = None,
    selected_slot: SlotOption | None = None,
    parsed_yes_no: str | None = None,
    detected_intent: Intent | None = None,
) -> ChatSession:
    """Apply deterministic transition rules for one user turn."""
    state = session.state

    if state == ChatState.GREETING:
        session.state = ChatState.COLLECTING_CUSTOMER_NAME
        return session

    if state == ChatState.COLLECTING_CUSTOMER_NAME:
        customer_name = parse_name(text)
        if customer_name:
            session.slots.customer_name = customer_name
            session.state = ChatState.COLLECTING_CITY
        return session

    if state == ChatState.COLLECTING_CITY:
        city = parse_city(text)
        if city:
            session.slots.city = city
            session.state = ChatState.INTENT_DETECTION if is_gta_city(city) else ChatState.OUT_OF_AREA
        return session

    if state == ChatState.INTENT_DETECTION:
        intent = detected_intent or Intent.UNKNOWN
        session.intent = intent

        if intent == Intent.NEW_BOOKING:
            session.state = ChatState.COLLECTING_ISSUE_DESCRIPTION
        elif intent in (Intent.RESCHEDULE, Intent.CANCEL):
            session.state = ChatState.COLLECTING_BOOKING_REF
        elif intent == Intent.PRICING:
            session.state = ChatState.PRICING
        elif intent == Intent.ESCALATE:
            session.state = ChatState.ESCALATING
        return session

    if state == ChatState.COLLECTING_BOOKING_REF:
        if looks_like_booking_reference(text):
            session.slots.booking_id = normalize_text(text)
            if session.intent == Intent.CANCEL:
                _enter_confirming_booking(session)
            elif session.intent == Intent.RESCHEDULE:
                session.state = ChatState.OFFERING_SLOT
        return session

    if state == ChatState.COLLECTING_ISSUE_DESCRIPTION:
        if not is_blank(text):
            session.slots.issue_description = normalize_text(text)
            session.state = ChatState.OFFERING_SLOT
        return session

    if state == ChatState.OFFERING_SLOT:
        if selected_slot:
            session.slots.preferred_date = selected_slot.date
            session.slots.preferred_start_time = selected_slot.start_time
            session.slots.preferred_end_time = selected_slot.end_time
            session.slots.pricing_tier = selected_slot.pricing_tier
            session.slots.confirmed = False
            if selected_slot.pricing_tier == PricingTier.SURGE:
                session.state = ChatState.AFTER_HOURS_DISCLOSURE
            else:
                _enter_confirming_booking(session)
        return session

    if state == ChatState.AFTER_HOURS_DISCLOSURE:
        if parsed_yes_no == "yes":
            session.slots.after_hours_accepted = True
            _enter_confirming_booking(session)
        elif parsed_yes_no == "no":
            session.slots.after_hours_accepted = False
            session.slots.preferred_date = None
            session.slots.preferred_start_time = None
            session.slots.preferred_end_time = None
            session.slots.pricing_tier = None
            session.slots.confirmed = False
            session.state = ChatState.OFFERING_SLOT
        return session

    if state == ChatState.CONFIRMING_BOOKING:
        if parsed_yes_no != "yes":
            session.slots.confirmed = False

        if parsed_yes_no == "yes":
            session.slots.confirmed = True
            session.state = ChatState.CLOSING
        elif parsed_yes_no == "no":
            if session.intent in (Intent.NEW_BOOKING, Intent.RESCHEDULE):
                session.state = ChatState.OFFERING_SLOT
            elif session.intent == Intent.CANCEL:
                session.state = ChatState.WRAP_UP
        return session

    if state == ChatState.CLOSING:
        return session

    if state == ChatState.PRICING:
        session.state = ChatState.PRICING_FOLLOWUP
        return session

    if state == ChatState.PRICING_FOLLOWUP:
        if parsed_yes_no == "yes":
            session.intent = Intent.NEW_BOOKING
            session.state = ChatState.COLLECTING_ISSUE_DESCRIPTION
        elif parsed_yes_no == "no":
            session.state = ChatState.WRAP_UP
        return session

    if state == ChatState.WRAP_UP:
        if parsed_yes_no == "yes":
            session.slots.more_help = True
            session.state = ChatState.INTENT_DETECTION
        elif parsed_yes_no == "no":
            session.slots.more_help = False
            session.active = False
            session.state = ChatState.ENDED
        return session

    if state in (ChatState.ESCALATING, ChatState.OUT_OF_AREA, ChatState.ENDED):
        return session

    return session
