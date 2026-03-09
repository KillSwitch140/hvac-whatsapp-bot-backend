"""Deterministic availability service backed by persisted bookings."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.domain.enums import PricingTier, TimeOfDay
from app.domain.models import SlotOption
from app.domain.policies import SLOT_SCHEDULE_BY_DAY, SlotWindow
from app.repositories import get_repository_registry
from app.utils.dates import utc_now

MAX_SLOT_OPTIONS = 3
LOOKAHEAD_DAYS = 30


def _windows_for_date(slot_date: date) -> list[SlotWindow]:
    if slot_date.weekday() == 5:
        return SLOT_SCHEDULE_BY_DAY["saturday"]
    if slot_date.weekday() == 6:
        return SLOT_SCHEDULE_BY_DAY["sunday"]
    return SLOT_SCHEDULE_BY_DAY["weekday"]


def _to_time_of_day(start_time: str) -> TimeOfDay:
    hour = int(start_time.split(":", maxsplit=1)[0])
    if hour < 12:
        return TimeOfDay.MORNING
    if hour < 16:
        return TimeOfDay.AFTERNOON
    return TimeOfDay.EVENING


def _is_active_booking(row: dict[str, Any]) -> bool:
    active_value = row.get("active")
    if isinstance(active_value, bool) and not active_value:
        return False

    status = str(row.get("status") or "").casefold()
    if status in {"cancelled", "canceled"}:
        return False
    return True


def _extract_slot_key(row: dict[str, Any]) -> tuple[str, str, str] | None:
    slot_date = row.get("preferred_date") or row.get("date")
    start_time = row.get("preferred_start_time") or row.get("start_time")
    end_time = row.get("preferred_end_time") or row.get("end_time")
    if not slot_date or not start_time or not end_time:
        return None
    return str(slot_date), str(start_time), str(end_time)


async def get_available_slots(
    *,
    requested_date: str | None = None,
    requested_time_of_day: TimeOfDay | None = None,
    standard_only: bool = False,
) -> list[SlotOption]:
    """Return available candidate slots from tomorrow through 30 days out."""
    tomorrow = utc_now().date() + timedelta(days=1)
    horizon_end = tomorrow + timedelta(days=29)

    date_candidates: list[date]
    if requested_date:
        try:
            explicit_date = date.fromisoformat(requested_date)
        except ValueError:
            return []
        if explicit_date < tomorrow or explicit_date > horizon_end:
            return []
        date_candidates = [explicit_date]
    else:
        date_candidates = [tomorrow + timedelta(days=offset) for offset in range(LOOKAHEAD_DAYS)]

    repos = get_repository_registry()
    available: list[SlotOption] = []
    for slot_date in date_candidates:
        rows = await repos.bookings.get_bookings_for_date(slot_date.isoformat())
        booked_keys_for_day: set[tuple[str, str, str]] = set()
        for row in rows:
            if not _is_active_booking(row):
                continue
            key = _extract_slot_key(row)
            if key:
                booked_keys_for_day.add(key)

        day_windows = _windows_for_date(slot_date)
        for window in day_windows:
            pricing_tier = PricingTier(window["pricing_tier"])
            if standard_only and pricing_tier != PricingTier.STANDARD:
                continue
            if requested_time_of_day and _to_time_of_day(window["start_time"]) != requested_time_of_day:
                continue

            key = (slot_date.isoformat(), window["start_time"], window["end_time"])
            if key in booked_keys_for_day:
                continue

            available.append(
                SlotOption(
                    date=slot_date.isoformat(),
                    start_time=window["start_time"],
                    end_time=window["end_time"],
                    pricing_tier=pricing_tier,
                )
            )
            if len(available) >= MAX_SLOT_OPTIONS:
                return available

    return available
