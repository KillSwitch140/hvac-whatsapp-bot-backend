"""Tests for deterministic availability query behavior."""

import asyncio
from datetime import timedelta

from app.domain.enums import PricingTier
from app.repositories import set_repository_registry
from app.services import availability_service
from app.utils.dates import utc_now
from tests.fakes import build_fake_repository_registry


def test_get_available_slots_caps_to_three_and_stops_early(monkeypatch) -> None:
    registry = build_fake_repository_registry()

    def _dense_windows(_):
        return [
            {"start_time": "08:00", "end_time": "10:00", "pricing_tier": PricingTier.STANDARD},
            {"start_time": "10:00", "end_time": "12:00", "pricing_tier": PricingTier.STANDARD},
            {"start_time": "12:00", "end_time": "14:00", "pricing_tier": PricingTier.STANDARD},
            {"start_time": "14:00", "end_time": "16:00", "pricing_tier": PricingTier.SURGE},
        ]

    monkeypatch.setattr(availability_service, "_windows_for_date", _dense_windows)

    set_repository_registry(registry)
    try:
        slots = asyncio.run(availability_service.get_available_slots())
    finally:
        set_repository_registry(None)

    assert len(slots) == 3
    assert len(registry.bookings.query_dates) == 1


def test_get_available_slots_with_requested_date_queries_single_day() -> None:
    registry = build_fake_repository_registry()
    requested_date = (utc_now().date() + timedelta(days=1)).isoformat()

    set_repository_registry(registry)
    try:
        slots = asyncio.run(availability_service.get_available_slots(requested_date=requested_date))
    finally:
        set_repository_registry(None)

    assert len(slots) <= 3
    assert registry.bookings.query_dates == [requested_date]
