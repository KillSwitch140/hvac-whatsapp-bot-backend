"""Tests for deterministic state-machine transitions."""

from app.domain.enums import ChatState, Intent
from app.domain.models import ChatSession, ChatSlots
from app.orchestration.state_machine import apply_user_input


def _session(state: ChatState) -> ChatSession:
    return ChatSession(
        phone_number="+14165550100",
        state=state,
        slots=ChatSlots(),
    )


def test_greeting_progresses_to_name_collection() -> None:
    session = _session(ChatState.GREETING)

    updated = apply_user_input(session=session, text="Hello")

    assert updated.state == ChatState.COLLECTING_CUSTOMER_NAME


def test_name_input_moves_to_city_collection() -> None:
    session = _session(ChatState.COLLECTING_CUSTOMER_NAME)

    updated = apply_user_input(session=session, text="Alex Johnson")

    assert updated.state == ChatState.COLLECTING_CITY
    assert updated.slots.customer_name == "Alex Johnson"


def test_gta_city_moves_to_intent_detection() -> None:
    session = _session(ChatState.COLLECTING_CITY)

    updated = apply_user_input(session=session, text="Toronto")

    assert updated.state == ChatState.INTENT_DETECTION
    assert updated.slots.city == "Toronto"


def test_non_gta_city_moves_to_out_of_area() -> None:
    session = _session(ChatState.COLLECTING_CITY)

    updated = apply_user_input(session=session, text="Montreal")

    assert updated.state == ChatState.OUT_OF_AREA


def test_booking_intent_moves_to_issue_description() -> None:
    session = _session(ChatState.INTENT_DETECTION)

    updated = apply_user_input(session=session, detected_intent=Intent.NEW_BOOKING)

    assert updated.state == ChatState.COLLECTING_ISSUE_DESCRIPTION
    assert updated.intent == Intent.NEW_BOOKING
