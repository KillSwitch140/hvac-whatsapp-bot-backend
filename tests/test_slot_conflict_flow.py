"""Tests for slot conflict recovery flow."""

import asyncio
from datetime import timedelta

from app.domain.enums import ChatState, Intent, MessageType, PricingTier
from app.domain.models import BookingActionResult, ChatSession, ChatSlots, InboundMessage
from app.orchestration.router import process_inbound_message
from app.repositories import set_repository_registry
from app.services import booking_service
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def test_slot_conflict_returns_to_offering_and_clears_preferred_slot(monkeypatch) -> None:
    registry = build_fake_repository_registry()
    tomorrow = (utc_now().date() + timedelta(days=1)).isoformat()
    existing_session = ChatSession(
        phone_number="+14165550201",
        state=ChatState.CLOSING,
        intent=Intent.NEW_BOOKING,
        slots=ChatSlots(
            customer_name="Alex",
            city="Toronto",
            issue_description="No cooling",
            preferred_date=tomorrow,
            preferred_start_time="10:00",
            preferred_end_time="12:00",
            pricing_tier=PricingTier.STANDARD,
            confirmed=True,
        ),
        active=True,
        conversation_id="conv_conflict",
    )
    asyncio.run(registry.sessions.upsert_session(existing_session))

    async def _conflict_create_booking(_session: ChatSession) -> BookingActionResult:
        return BookingActionResult(
            success=False,
            conflict=True,
            invalid_reference=False,
            escalate=False,
            message="Im sorry, that time was just taken. Here are the latest available appointments.",
        )

    monkeypatch.setattr(booking_service, "create_booking", _conflict_create_booking)

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_conflict_1",
        phone_number="+14165550201",
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="yes",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        session, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert session.state == ChatState.OFFERING_SLOT
    assert session.slots.preferred_date is None
    assert session.slots.preferred_start_time is None
    assert session.slots.preferred_end_time is None
    assert session.slots.pricing_tier is None
    assert len(session.available_slots) > 0
    assert outbound[0].body.startswith("Im sorry, that time was just taken")
    assert "Here are the next available appointments" in outbound[-1].body
