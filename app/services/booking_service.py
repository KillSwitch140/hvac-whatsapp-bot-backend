"""Booking service with domain rules over repository-backed persistence."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.domain.models import BookingActionResult, ChatSession
from app.repositories import SupabaseRepositoryError, get_repository_registry
from app.utils.dates import is_past_date
from app.utils.logging import get_logger
from app.utils.text import looks_like_booking_reference

logger = get_logger(__name__)

INVALID_REFERENCE_MESSAGE = (
    "I couldnt find that booking reference. Please double-check it and send it again, like bk_abc123."
)


def _conflict_result() -> BookingActionResult:
    return BookingActionResult(
        success=False,
        conflict=True,
        escalate=False,
        message="Im sorry, that time was just taken. Here are the latest available appointments.",
    )


def _invalid_reference_result() -> BookingActionResult:
    return BookingActionResult(
        success=False,
        conflict=False,
        invalid_reference=True,
        escalate=False,
        message=INVALID_REFERENCE_MESSAGE,
    )


def _db_failure_result(message: str) -> BookingActionResult:
    return BookingActionResult(
        success=False,
        conflict=False,
        invalid_reference=False,
        escalate=True,
        message=message,
    )


async def lookup_booking_reference(booking_id: str | None) -> dict[str, Any] | None:
    """Lookup booking by reference, returning None for malformed or unknown IDs."""
    if not looks_like_booking_reference(booking_id):
        return None
    repos = get_repository_registry()
    try:
        return await repos.bookings.get_booking_by_reference(str(booking_id))
    except SupabaseRepositoryError as exc:
        logger.warning("Booking lookup failed | booking_id=%s | error=%s", booking_id, exc)
        raise


async def create_booking(session: ChatSession) -> BookingActionResult:
    """Create a booking with required validated fields."""
    slots = session.slots
    required = {
        "customer_name": slots.customer_name,
        "city": slots.city,
        "issue_description": slots.issue_description,
        "preferred_date": slots.preferred_date,
        "preferred_start_time": slots.preferred_start_time,
        "preferred_end_time": slots.preferred_end_time,
        "pricing_tier": slots.pricing_tier.value if slots.pricing_tier else None,
    }
    missing = [field for field, value in required.items() if value in (None, "")]
    if missing:
        return BookingActionResult(
            success=False,
            conflict=False,
            invalid_reference=False,
            escalate=True,
            message=f"Missing required fields for booking: {', '.join(missing)}.",
        )

    repos = get_repository_registry()
    booking_reference = slots.booking_id or f"bk_{uuid4().hex[:10]}"

    try:
        await repos.customers.upsert_customer(
            phone_number=session.phone_number,
            customer_name=slots.customer_name,
            city=slots.city,
        )
        await repos.bookings.create_booking(
            {
                "booking_id": booking_reference,
                "phone_number": session.phone_number,
                "conversation_id": session.conversation_id,
                "customer_name": slots.customer_name,
                "city": slots.city,
                "issue_description": slots.issue_description,
                "preferred_date": slots.preferred_date,
                "preferred_start_time": slots.preferred_start_time,
                "preferred_end_time": slots.preferred_end_time,
                "pricing_tier": slots.pricing_tier.value if slots.pricing_tier else None,
                "status": "booked",
                "active": True,
            }
        )
    except SupabaseRepositoryError as exc:
        if exc.is_conflict:
            return _conflict_result()
        logger.warning("Booking create failed | phone=%s | error=%s", session.phone_number, exc)
        return _db_failure_result("Unable to create booking right now. A team member will follow up.")
    except Exception as exc:  # pragma: no cover - defensive path
        logger.warning("Unexpected booking create failure | phone=%s | error=%s", session.phone_number, exc)
        return _db_failure_result("Unable to create booking right now. A team member will follow up.")

    session.slots.booking_id = booking_reference
    return BookingActionResult(
        success=True,
        conflict=False,
        invalid_reference=False,
        escalate=False,
        message=f"Booking created successfully. Reference: {booking_reference}.",
    )


async def reschedule_booking(session: ChatSession) -> BookingActionResult:
    """Reschedule an existing booking by reference."""
    slots = session.slots
    if not looks_like_booking_reference(slots.booking_id):
        return _invalid_reference_result()
    if not slots.preferred_date or not slots.preferred_start_time or not slots.preferred_end_time:
        return BookingActionResult(
            success=False,
            conflict=False,
            invalid_reference=False,
            escalate=True,
            message="Missing preferred slot details for reschedule.",
        )

    repos = get_repository_registry()
    try:
        existing = await repos.bookings.get_booking_by_reference(str(slots.booking_id))
    except SupabaseRepositoryError as exc:
        logger.warning("Booking lookup failed during reschedule | booking_id=%s | error=%s", slots.booking_id, exc)
        return _db_failure_result("Unable to verify that booking reference right now.")

    if not existing:
        return _invalid_reference_result()

    existing_date = str(existing.get("preferred_date") or existing.get("date") or "")
    if is_past_date(existing_date):
        return BookingActionResult(
            success=False,
            conflict=False,
            invalid_reference=False,
            escalate=True,
            message="This booking is in the past and requires a team member to reschedule.",
        )

    try:
        await repos.bookings.update_booking(
            booking_id=str(slots.booking_id),
            payload={
                "preferred_date": slots.preferred_date,
                "preferred_start_time": slots.preferred_start_time,
                "preferred_end_time": slots.preferred_end_time,
                "pricing_tier": slots.pricing_tier.value if slots.pricing_tier else existing.get("pricing_tier"),
                "status": "rescheduled",
            },
        )
    except SupabaseRepositoryError as exc:
        if exc.is_conflict:
            return _conflict_result()
        logger.warning("Booking reschedule failed | booking_id=%s | error=%s", slots.booking_id, exc)
        return _db_failure_result("Unable to reschedule this booking right now.")

    return BookingActionResult(
        success=True,
        conflict=False,
        invalid_reference=False,
        escalate=False,
        message=f"Booking {slots.booking_id} rescheduled successfully.",
    )


async def cancel_booking(session: ChatSession) -> BookingActionResult:
    """Cancel an existing booking by reference."""
    slots = session.slots
    if not looks_like_booking_reference(slots.booking_id):
        return _invalid_reference_result()

    repos = get_repository_registry()
    try:
        existing = await repos.bookings.get_booking_by_reference(str(slots.booking_id))
    except SupabaseRepositoryError as exc:
        logger.warning("Booking lookup failed during cancel | booking_id=%s | error=%s", slots.booking_id, exc)
        return _db_failure_result("Unable to verify that booking reference right now.")

    if not existing:
        return _invalid_reference_result()

    existing_date = str(existing.get("preferred_date") or existing.get("date") or "")
    if is_past_date(existing_date):
        return BookingActionResult(
            success=False,
            conflict=False,
            invalid_reference=False,
            escalate=True,
            message="This booking is in the past and requires a team member to cancel.",
        )

    try:
        await repos.bookings.cancel_booking(str(slots.booking_id))
    except SupabaseRepositoryError as exc:
        logger.warning("Booking cancellation failed | booking_id=%s | error=%s", slots.booking_id, exc)
        return _db_failure_result("Unable to cancel this booking right now.")

    return BookingActionResult(
        success=True,
        conflict=False,
        invalid_reference=False,
        escalate=False,
        message=f"Booking {slots.booking_id} cancelled successfully.",
    )
