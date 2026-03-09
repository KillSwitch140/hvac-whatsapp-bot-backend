"""Tests for slot preference navigation in OFFERING_SLOT state."""

import asyncio

from app.domain.enums import ChatState, Intent, MessageType, PricingTier, TimeOfDay
from app.domain.models import ChatSession, ChatSlots, InboundMessage, SlotOption
from app.orchestration.router import process_inbound_message
from app.repositories import set_repository_registry
from app.services import availability_service
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def _offering_session(phone_number: str) -> ChatSession:
    return ChatSession(
        phone_number=phone_number,
        state=ChatState.OFFERING_SLOT,
        intent=Intent.NEW_BOOKING,
        slots=ChatSlots(
            customer_name="Alex",
            city="Toronto",
            issue_description="Heat not working",
        ),
        available_slots=[
            SlotOption(
                date="2026-03-10",
                start_time="08:00",
                end_time="10:00",
                pricing_tier=PricingTier.STANDARD,
            ),
            SlotOption(
                date="2026-03-10",
                start_time="10:00",
                end_time="12:00",
                pricing_tier=PricingTier.STANDARD,
            ),
            SlotOption(
                date="2026-03-10",
                start_time="12:00",
                end_time="14:00",
                pricing_tier=PricingTier.STANDARD,
            ),
            SlotOption(
                date="2026-03-10",
                start_time="14:00",
                end_time="16:00",
                pricing_tier=PricingTier.STANDARD,
            ),
            SlotOption(
                date="2026-03-10",
                start_time="16:00",
                end_time="18:00",
                pricing_tier=PricingTier.SURGE,
            ),
            SlotOption(
                date="2026-03-10",
                start_time="18:00",
                end_time="20:00",
                pricing_tier=PricingTier.SURGE,
            ),
        ],
        active=True,
        conversation_id="conv_pref",
    )


def test_slot_preference_requeries_availability(monkeypatch) -> None:
    registry = build_fake_repository_registry()
    session = _offering_session("+14165557001")
    asyncio.run(registry.sessions.upsert_session(session))
    calls: list[tuple[str | None, TimeOfDay | None]] = []

    async def _fake_get_available_slots(
        *,
        requested_date: str | None = None,
        requested_time_of_day: TimeOfDay | None = None,
        standard_only: bool = False,
    ) -> list[SlotOption]:
        del standard_only
        calls.append((requested_date, requested_time_of_day))
        return [
            SlotOption(
                date="2026-03-13",
                start_time="16:00",
                end_time="18:00",
                pricing_tier=PricingTier.SURGE,
            ),
            SlotOption(
                date="2026-03-13",
                start_time="18:00",
                end_time="20:00",
                pricing_tier=PricingTier.SURGE,
            ),
        ]

    monkeypatch.setattr(availability_service, "get_available_slots", _fake_get_available_slots)

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_pref_1",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="is there anything for March 13th in the evening",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert calls
    assert calls[0][0] == "2026-03-13"
    assert calls[0][1] == TimeOfDay.EVENING
    assert updated.state == ChatState.OFFERING_SLOT
    assert updated.slot_offer_index == 0
    assert updated.slots.requested_date is None
    assert updated.slots.requested_time_of_day is None
    assert any(slot.date == "2026-03-13" for slot in updated.available_slots)
    assert "Mar 13" in outbound[0].body


def test_decline_advances_slot_page(monkeypatch) -> None:
    registry = build_fake_repository_registry()
    session = _offering_session("+14165557002")
    asyncio.run(registry.sessions.upsert_session(session))

    async def _should_not_call(**kwargs):
        raise AssertionError(f"Unexpected availability refresh: {kwargs}")

    monkeypatch.setattr(availability_service, "get_available_slots", _should_not_call)

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_pref_2",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="no",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert updated.state == ChatState.OFFERING_SLOT
    assert updated.slot_offer_index == 3
    assert "Reply with the number of the slot you want" in outbound[0].body


def test_preference_with_word_slot_and_time_is_not_treated_as_stale_selection(monkeypatch) -> None:
    registry = build_fake_repository_registry()
    session = _offering_session("+14165557003")
    asyncio.run(registry.sessions.upsert_session(session))
    calls: list[tuple[str | None, TimeOfDay | None]] = []

    async def _fake_get_available_slots(
        *,
        requested_date: str | None = None,
        requested_time_of_day: TimeOfDay | None = None,
        standard_only: bool = False,
    ) -> list[SlotOption]:
        del standard_only
        calls.append((requested_date, requested_time_of_day))
        return [
            SlotOption(
                date="2026-03-10",
                start_time="16:00",
                end_time="18:00",
                pricing_tier=PricingTier.SURGE,
            ),
            SlotOption(
                date="2026-03-10",
                start_time="18:00",
                end_time="20:00",
                pricing_tier=PricingTier.SURGE,
            ),
        ]

    monkeypatch.setattr(availability_service, "get_available_slots", _fake_get_available_slots)

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id="msg_pref_3",
        phone_number=session.phone_number,
        timestamp=utc_now(),
        message_type=MessageType.TEXT,
        text="is there an earlier slot at 4pm",
        raw_payload={},
    )

    set_repository_registry(registry)
    try:
        updated, outbound = asyncio.run(process_inbound_message(inbound))
    finally:
        set_repository_registry(None)

    assert calls
    assert calls[0][1] == TimeOfDay.EVENING
    assert updated.state == ChatState.OFFERING_SLOT
    assert len(outbound) == 1
    assert "That option is no longer available" not in outbound[0].body
    assert "4:00 PM to 6:00 PM" in outbound[0].body
