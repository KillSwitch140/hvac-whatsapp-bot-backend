"""Tests for booking service persistence and error translation."""

import asyncio
from datetime import timedelta

from app.domain.enums import ChatState, Intent, PricingTier
from app.domain.models import ChatSession, ChatSlots
from app.repositories import SupabaseRepositoryError, set_repository_registry
from app.services import booking_service
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def _session_for_create() -> ChatSession:
    tomorrow = (utc_now().date() + timedelta(days=1)).isoformat()
    return ChatSession(
        phone_number="+14165550111",
        state=ChatState.CLOSING,
        intent=Intent.NEW_BOOKING,
        slots=ChatSlots(
            customer_name="Alex",
            city="Toronto",
            issue_description="AC not cooling",
            preferred_date=tomorrow,
            preferred_start_time="10:00",
            preferred_end_time="12:00",
            pricing_tier=PricingTier.STANDARD,
            confirmed=True,
        ),
        active=True,
        conversation_id="conv_create",
    )


def test_create_booking_success() -> None:
    registry = build_fake_repository_registry()
    session = _session_for_create()

    set_repository_registry(registry)
    try:
        result = asyncio.run(booking_service.create_booking(session))
    finally:
        set_repository_registry(None)

    assert result.success is True
    assert result.conflict is False
    assert result.invalid_reference is False
    assert session.slots.booking_id is not None
    stored = asyncio.run(registry.bookings.get_booking_by_reference(session.slots.booking_id))
    assert stored is not None
    assert stored["phone_number"] == session.phone_number


class _ConflictBookingsRepo:
    async def get_booking_by_reference(self, booking_id: str):
        return None

    async def get_bookings_for_date(self, date: str):
        return []

    async def create_booking(self, payload: dict):
        raise SupabaseRepositoryError("duplicate key value violates unique constraint", status_code=409, code="23505")

    async def update_booking(self, booking_id: str, payload: dict):
        return {}

    async def cancel_booking(self, booking_id: str):
        return {}


def test_create_booking_conflict_returns_conflict_result() -> None:
    registry = build_fake_repository_registry()
    registry.bookings = _ConflictBookingsRepo()  # type: ignore[assignment]
    session = _session_for_create()

    set_repository_registry(registry)
    try:
        result = asyncio.run(booking_service.create_booking(session))
    finally:
        set_repository_registry(None)

    assert result.success is False
    assert result.conflict is True
    assert result.invalid_reference is False
    assert result.escalate is False


def test_reschedule_invalid_reference_returns_user_friendly_error() -> None:
    registry = build_fake_repository_registry()
    tomorrow = (utc_now().date() + timedelta(days=1)).isoformat()
    session = ChatSession(
        phone_number="+14165550112",
        state=ChatState.CLOSING,
        intent=Intent.RESCHEDULE,
        slots=ChatSlots(
            booking_id="bk_missing",
            preferred_date=tomorrow,
            preferred_start_time="12:00",
            preferred_end_time="14:00",
            confirmed=True,
        ),
        active=True,
        conversation_id="conv_reschedule_missing",
    )

    set_repository_registry(registry)
    try:
        result = asyncio.run(booking_service.reschedule_booking(session))
    finally:
        set_repository_registry(None)

    assert result.success is False
    assert result.invalid_reference is True
    assert result.escalate is False
    assert "couldnt find that booking reference" in result.message.lower()


def test_reschedule_past_date_escalates() -> None:
    registry = build_fake_repository_registry()
    yesterday = (utc_now().date() - timedelta(days=1)).isoformat()
    tomorrow = (utc_now().date() + timedelta(days=1)).isoformat()
    asyncio.run(
        registry.bookings.create_booking(
            {
                "booking_id": "bk_past01",
                "preferred_date": yesterday,
                "preferred_start_time": "10:00",
                "preferred_end_time": "12:00",
                "status": "booked",
                "active": True,
            }
        )
    )
    session = ChatSession(
        phone_number="+14165550113",
        state=ChatState.CLOSING,
        intent=Intent.RESCHEDULE,
        slots=ChatSlots(
            booking_id="bk_past01",
            preferred_date=tomorrow,
            preferred_start_time="14:00",
            preferred_end_time="16:00",
            confirmed=True,
        ),
        active=True,
        conversation_id="conv_reschedule_past",
    )

    set_repository_registry(registry)
    try:
        result = asyncio.run(booking_service.reschedule_booking(session))
    finally:
        set_repository_registry(None)

    assert result.success is False
    assert result.invalid_reference is False
    assert result.escalate is True
    assert result.conflict is False
