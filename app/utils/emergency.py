"""Deterministic emergency phrase detection utilities."""

import re


EMERGENCY_PHRASES: tuple[str, ...] = (
    "gas leak",
    "smell gas",
    "smell of gas",
    "carbon monoxide",
    "co alarm",
    "fire",
    "smoke from furnace",
    "sparks",
    "electrical burning smell",
)


def normalize_text(text: str | None) -> str:
    """Normalize text for deterministic phrase matching."""
    if text is None:
        return ""
    normalized = re.sub(r"\s+", " ", text.strip())
    return normalized.casefold()


def contains_emergency_phrase(text: str | None) -> bool:
    """Return True if any hard-coded emergency phrase is present."""
    normalized = normalize_text(text)
    if not normalized:
        return False
    return any(phrase in normalized for phrase in EMERGENCY_PHRASES)
