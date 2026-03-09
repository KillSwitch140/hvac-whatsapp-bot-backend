"""Tests for duplicate inbound idempotency behavior."""

import asyncio

from app.domain.enums import ChatState, MessageType
from app.domain.models import ChatSession, ChatSlots, InboundMessage
from app.orchestration.router import process_inbound_message
from app.repositories import set_repository_registry
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def test_duplicate_inbound_returns_existing_session_without_new_records() -> None:
    registry = build_fake_repository_registry()
    existing = ChatSession(
        phone_number="+14165550701",
        state=ChatState.ENDED,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        active=False,
        conversation_id="conv_old",
    )
    asyncio.run(registry.sessions.upsert_session(existing))
    asyncio.run(registry.idempotency.mark_processed("simulate", "msg_dup_1", "+14165550701"))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_dup_1",
        phone_number="+14165550701",
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="hello",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        session, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert outbound == []
    assert session.conversation_id == "conv_old"
    assert registry.conversations.rows == {}


def test_duplicate_inbound_without_existing_session_is_side_effect_free() -> None:
    registry = build_fake_repository_registry()
    asyncio.run(registry.idempotency.mark_processed("simulate", "msg_dup_2", "+14165550702"))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_dup_2",
        phone_number="+14165550702",
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="hello",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        session, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert outbound == []
    assert session.state == ChatState.GREETING
    assert registry.sessions.rows == {}
    assert registry.conversations.rows == {}
