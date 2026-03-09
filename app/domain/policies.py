"""Business policy constants for deterministic HVAC automation."""

from typing import Final, TypedDict

from app.domain.enums import PricingTier


STANDARD_DIAGNOSTIC_RANGE: Final[str] = "$89\u2013$129"
AFTER_HOURS_SURCHARGE_RANGE: Final[str] = "$120\u2013$180"


class SlotWindow(TypedDict):
    start_time: str
    end_time: str
    pricing_tier: PricingTier


WEEKDAY_SLOT_WINDOWS: Final[list[SlotWindow]] = [
    {"start_time": "08:00", "end_time": "10:00", "pricing_tier": PricingTier.STANDARD},
    {"start_time": "10:00", "end_time": "12:00", "pricing_tier": PricingTier.STANDARD},
    {"start_time": "12:00", "end_time": "14:00", "pricing_tier": PricingTier.STANDARD},
    {"start_time": "14:00", "end_time": "16:00", "pricing_tier": PricingTier.STANDARD},
    {"start_time": "16:00", "end_time": "18:00", "pricing_tier": PricingTier.SURGE},
    {"start_time": "18:00", "end_time": "20:00", "pricing_tier": PricingTier.SURGE},
]

SATURDAY_SLOT_WINDOWS: Final[list[SlotWindow]] = [
    {"start_time": "09:00", "end_time": "11:00", "pricing_tier": PricingTier.STANDARD},
    {"start_time": "11:00", "end_time": "13:00", "pricing_tier": PricingTier.STANDARD},
    {"start_time": "13:00", "end_time": "15:00", "pricing_tier": PricingTier.SURGE},
    {"start_time": "15:00", "end_time": "17:00", "pricing_tier": PricingTier.SURGE},
]

SUNDAY_SLOT_WINDOWS: Final[list[SlotWindow]] = [
    {"start_time": "09:00", "end_time": "11:00", "pricing_tier": PricingTier.SURGE},
    {"start_time": "11:00", "end_time": "13:00", "pricing_tier": PricingTier.SURGE},
    {"start_time": "13:00", "end_time": "15:00", "pricing_tier": PricingTier.SURGE},
    {"start_time": "15:00", "end_time": "17:00", "pricing_tier": PricingTier.SURGE},
]

SLOT_SCHEDULE_BY_DAY: Final[dict[str, list[SlotWindow]]] = {
    "weekday": WEEKDAY_SLOT_WINDOWS,
    "saturday": SATURDAY_SLOT_WINDOWS,
    "sunday": SUNDAY_SLOT_WINDOWS,
}
