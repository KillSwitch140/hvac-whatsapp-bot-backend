"""Minimal datetime helpers used across deterministic workflows."""

from datetime import date, datetime, timedelta, timezone


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


def add_hours(dt: datetime, hours: int) -> datetime:
    """Return dt shifted by the provided number of hours."""
    return dt + timedelta(hours=hours)


def parse_date_safe(date_str: str) -> date | None:
    """Parse ISO date safely, returning None on invalid input."""
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        return None


def is_past_date(date_str: str) -> bool:
    """Return True when the ISO date string is before today's UTC date."""
    parsed = parse_date_safe(date_str)
    if parsed is None:
        return False
    return parsed < utc_now().date()
