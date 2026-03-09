"""Tests for restarting when stale/ended sessions receive new inbound messages."""

import asyncio

from app.domain.enums import ChatState, MessageType
from app.domain.models import ChatSession, ChatSlots, InboundMessage
from app.orchestration.router import process_inbound_message
from app.repositories import set_repository_registry
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def test_ended_session_starts_new_active_conversation() -> None:
    registry = build_fake_repository_registry()
    ended_session = ChatSession(
        phone_number="+14165550401",
        state=ChatState.ENDED,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        active=True,
        conversation_id="conv_old",
    )
    asyncio.run(registry.sessions.upsert_session(ended_session))

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_stale_1",
        phone_number="+14165550401",
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="hello again",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        session, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert session.state == ChatState.COLLECTING_CUSTOMER_NAME
    assert session.active is True
    assert session.conversation_id != "conv_old"
    assert "Could I get your name" in outbound[0].body
