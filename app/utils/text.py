"""General text normalization and validation helpers."""

import re


BOOKING_REFERENCE_PATTERN = re.compile(r"^bk_[A-Za-z0-9][A-Za-z0-9_-]{5,31}$", flags=re.IGNORECASE)


def normalize_text(text: str | None) -> str:
    """Normalize text by trimming and collapsing whitespace."""
    if text is None:
        return ""
    normalized = re.sub(r"\s+", " ", text.strip())
    return normalized


def is_blank(text: str | None) -> bool:
    """Return True when text is missing or blank."""
    return normalize_text(text) == ""


def looks_like_booking_reference(text: str | None) -> bool:
    """Validate booking references like `bk_abc123` with sane length constraints."""
    candidate = normalize_text(text)
    if not candidate:
        return False
    return BOOKING_REFERENCE_PATTERN.fullmatch(candidate) is not None
