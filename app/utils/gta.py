"""Utilities for GTA service area checks."""

import re


GTA_CITIES: tuple[str, ...] = (
    "Toronto",
    "North York",
    "Scarborough",
    "Etobicoke",
    "Mississauga",
    "Brampton",
    "Vaughan",
    "Markham",
    "Richmond Hill",
    "Oakville",
    "Burlington",
    "Milton",
    "Pickering",
    "Ajax",
    "Whitby",
    "Oshawa",
)

_NORMALIZED_GTA_CITIES: set[str] = set()


def normalize_city_name(city: str) -> str:
    """Normalize a city name for deterministic comparison."""
    normalized = re.sub(r"\s+", " ", city.strip())
    return normalized.casefold()


for _city in GTA_CITIES:
    _NORMALIZED_GTA_CITIES.add(normalize_city_name(_city))


def is_gta_city(city: str | None) -> bool:
    """Return True when the city is in the GTA allowlist."""
    if city is None:
        return False
    return normalize_city_name(city) in _NORMALIZED_GTA_CITIES
