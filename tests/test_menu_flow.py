"""Tests for primary/secondary intent menu behavior."""

import asyncio

from app.domain.enums import ChatState, Intent, MessageType, OutboundMessageKind
from app.domain.models import ChatSession, ChatSlots, InboundMessage
from app.orchestration.router import process_inbound_message
from app.repositories import set_repository_registry
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def _intent_session(phone_number: str, menu_context: str = "primary") -> ChatSession:
    return ChatSession(
        phone_number=phone_number,
        state=ChatState.INTENT_DETECTION,
        intent=None,
        slots=ChatSlots(customer_name="Alex", city="Toronto", menu_context=menu_context),
        active=True,
        conversation_id=f"conv_{phone_number[-4:]}",
    )


def test_primary_menu_shows_three_buttons() -> None:
    registry = build_fake_repository_registry()
    session = _intent_session("+14165551001", menu_context="primary")
    asyncio.run(registry.sessions.upsert_session(session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="menu_msg_1",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="hello",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        _, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert outbound[0].kind == OutboundMessageKind.BUTTONS
    assert [button.id for button in outbound[0].buttons] == [
        "menu_book_new",
        "menu_cancel",
        "menu_other",
    ]


def test_other_menu_and_back_navigation() -> None:
    registry = build_fake_repository_registry()
    session = _intent_session("+14165551002", menu_context="primary")
    asyncio.run(registry.sessions.upsert_session(session))

    set_repository_registry(registry)
    try:
        inbound_other = InboundMessage(
            provider="simulate",
            provider_message_id="menu_msg_2a",
            phone_number=session.phone_number,
            timestamp=utc_now(),
            message_type=MessageType.BUTTON,
            button_id="menu_other",
            raw_payload={},
        )
        session_after_other, outbound_other = asyncio.run(process_inbound_message(inbound_other))

        inbound_back = InboundMessage(
            provider="simulate",
            provider_message_id="menu_msg_2b",
            phone_number=session.phone_number,
            timestamp=utc_now(),
            message_type=MessageType.BUTTON,
            button_id="menu_back",
            raw_payload={},
        )
        session_after_back, outbound_back = asyncio.run(process_inbound_message(inbound_back))
    finally:
        set_repository_registry(None)

    assert session_after_other.state == ChatState.INTENT_DETECTION
    assert session_after_other.slots.menu_context == "other"
    assert [button.id for button in outbound_other[0].buttons] == [
        "menu_reschedule",
        "menu_pricing",
        "menu_back",
    ]

    assert session_after_back.state == ChatState.INTENT_DETECTION
    assert session_after_back.slots.menu_context == "primary"
    assert [button.id for button in outbound_back[0].buttons] == [
        "menu_book_new",
        "menu_cancel",
        "menu_other",
    ]


def test_numeric_menu_selection_supports_text_fallback() -> None:
    registry = build_fake_repository_registry()
    session = _intent_session("+14165551006", menu_context="primary")
    asyncio.run(registry.sessions.upsert_session(session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="menu_msg_6",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="3",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert updated.state == ChatState.INTENT_DETECTION
    assert updated.slots.menu_context == "other"
    assert [button.id for button in outbound[0].buttons] == [
        "menu_reschedule",
        "menu_pricing",
        "menu_back",
    ]


def test_text_intent_override_works_from_other_menu() -> None:
    registry = build_fake_repository_registry()
    session = _intent_session("+14165551003", menu_context="other")
    asyncio.run(registry.sessions.upsert_session(session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="menu_msg_3",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="cancel booking",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert updated.intent == Intent.CANCEL
    assert updated.state == ChatState.COLLECTING_BOOKING_REF
    assert updated.slots.menu_context == "primary"
    assert "booking reference" in outbound[0].body.lower()


def test_collecting_booking_ref_can_switch_to_pricing_without_invalid_ref_prompt() -> None:
    registry = build_fake_repository_registry()
    session = ChatSession(
        phone_number="+14165551004",
        state=ChatState.COLLECTING_BOOKING_REF,
        intent=Intent.CANCEL,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        active=True,
        conversation_id="conv_menu_4",
    )
    asyncio.run(registry.sessions.upsert_session(session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="menu_msg_4",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="pricing",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert updated.state == ChatState.PRICING_FOLLOWUP
    assert "diagnostic fee" in outbound[0].body.lower()
    assert "couldnt find that booking reference" not in outbound[0].body.lower()


def test_unknown_menu_button_reprompts_current_menu() -> None:
    registry = build_fake_repository_registry()
    session = _intent_session("+14165551005", menu_context="other")
    asyncio.run(registry.sessions.upsert_session(session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="menu_msg_5",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.BUTTON,
        button_id="menu_legacy_old",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert updated.state == ChatState.INTENT_DETECTION
    assert updated.slots.menu_context == "other"
    assert "no longer valid" in outbound[0].body.lower()
    assert [button.id for button in outbound[1].buttons] == [
        "menu_reschedule",
        "menu_pricing",
        "menu_back",
    ]


def test_primary_menu_compatibility_with_five_option_payloads() -> None:
    registry = build_fake_repository_registry()
    session = _intent_session("+14165551007", menu_context="primary")
    asyncio.run(registry.sessions.upsert_session(session))

    cases = {
        "menu_book_new": ChatState.COLLECTING_ISSUE_DESCRIPTION,
        "menu_cancel": ChatState.COLLECTING_BOOKING_REF,
        "menu_reschedule": ChatState.COLLECTING_BOOKING_REF,
        "menu_pricing": ChatState.PRICING_FOLLOWUP,
        "speak_to_person": ChatState.ESCALATING,
    }

    set_repository_registry(registry)
    try:
        for button_id, expected_state in cases.items():
            inbound = InboundMessage(
                provider="simulate",
                provider_message_id=f"menu_msg_7_{button_id}",
                phone_number=session.phone_number,
                timestamp=utc_now(),
                message_type=MessageType.BUTTON,
                button_id=button_id,
                raw_payload={},
            )
            updated, _ = asyncio.run(process_inbound_message(inbound))
            assert updated.state == expected_state
    finally:
        set_repository_registry(None)
