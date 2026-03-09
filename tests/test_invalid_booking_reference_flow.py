"""Tests for invalid booking reference handling in orchestration."""

import asyncio

from app.domain.enums import ChatState, Intent, MessageType
from app.domain.models import ChatSession, ChatSlots, InboundMessage
from app.orchestration.router import process_inbound_message
from app.repositories import set_repository_registry
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def test_malformed_booking_reference_reprompts_and_stays_collecting() -> None:
    registry = build_fake_repository_registry()
    existing_session = ChatSession(
        phone_number="+14165550301",
        state=ChatState.COLLECTING_BOOKING_REF,
        intent=Intent.CANCEL,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        active=True,
        conversation_id="conv_bad_ref_1",
    )
    asyncio.run(registry.sessions.upsert_session(existing_session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_bad_ref_1",
        phone_number="+14165550301",
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="12345",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        session, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert session.state == ChatState.COLLECTING_BOOKING_REF
    assert session.slots.booking_id is None
    assert "I couldnt find that booking reference" in outbound[0].body


def test_unknown_booking_reference_reprompts_and_stays_collecting() -> None:
    registry = build_fake_repository_registry()
    existing_session = ChatSession(
        phone_number="+14165550302",
        state=ChatState.COLLECTING_BOOKING_REF,
        intent=Intent.CANCEL,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        active=True,
        conversation_id="conv_bad_ref_2",
    )
    asyncio.run(registry.sessions.upsert_session(existing_session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_bad_ref_2",
        phone_number="+14165550302",
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="bk_unknown1",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        session, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert session.state == ChatState.COLLECTING_BOOKING_REF
    assert session.slots.booking_id is None
    assert "I couldnt find that booking reference" in outbound[0].body
