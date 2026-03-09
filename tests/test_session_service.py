"""Tests for persistent session service behavior."""

import asyncio

from app.domain.enums import ChatState, Intent, PricingTier
from app.domain.models import ChatSession, ChatSlots, SlotOption
from app.repositories import set_repository_registry
from app.services import session_service
from tests.fakes import build_fake_repository_registry


def test_get_or_create_session_hydrates_existing_row() -> None:
    registry = build_fake_repository_registry()
    existing = ChatSession(
        phone_number="+14165550001",
        state=ChatState.OFFERING_SLOT,
        intent=Intent.NEW_BOOKING,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        available_slots=[
            SlotOption(
                date="2026-03-12",
                start_time="10:00",
                end_time="12:00",
                pricing_tier=PricingTier.STANDARD,
            )
        ],
        slot_offer_index=1,
        active=True,
        conversation_id="conv_existing",
    )
    asyncio.run(registry.sessions.upsert_session(existing))

    set_repository_registry(registry)
    try:
        hydrated = asyncio.run(session_service.get_or_create_session("+14165550001"))
    finally:
        set_repository_registry(None)

    assert hydrated.state == ChatState.OFFERING_SLOT
    assert hydrated.intent == Intent.NEW_BOOKING
    assert hydrated.slots.customer_name == "Alex"
    assert hydrated.available_slots[0].pricing_tier == PricingTier.STANDARD
    assert hydrated.conversation_id == "conv_existing"


def test_save_session_persists_serialized_state() -> None:
    registry = build_fake_repository_registry()
    set_repository_registry(registry)
    try:
        session = ChatSession(
            phone_number="+14165550002",
            state=ChatState.COLLECTING_CITY,
            slots=ChatSlots(customer_name="Jamie"),
            active=True,
            conversation_id="conv_2",
        )

        saved = asyncio.run(session_service.save_session(session))
        stored = asyncio.run(registry.sessions.get_by_phone_number("+14165550002"))
    finally:
        set_repository_registry(None)

    assert saved.state == ChatState.COLLECTING_CITY
    assert saved.slots.customer_name == "Jamie"
    assert stored is not None
    assert stored["state"] == "COLLECTING_CITY"
    assert stored["slots"]["customer_name"] == "Jamie"


def test_get_existing_session_returns_none_without_creating_records() -> None:
    registry = build_fake_repository_registry()

    set_repository_registry(registry)
    try:
        existing = asyncio.run(session_service.get_existing_session("+14165559901"))
    finally:
        set_repository_registry(None)

    assert existing is None
    assert registry.sessions.rows == {}
    assert registry.conversations.rows == {}
