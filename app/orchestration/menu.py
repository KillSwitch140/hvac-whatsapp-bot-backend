"""Menu constants and helpers for deterministic intent menus."""

from __future__ import annotations

from app.domain.enums import Intent
from app.domain.models import ButtonOption
from app.utils.text import normalize_text

PRIMARY_MENU_CONTEXT = "primary"
OTHER_MENU_CONTEXT = "other"

MENU_BOOK_NEW_ID = "menu_book_new"
MENU_CANCEL_ID = "menu_cancel"
MENU_OTHER_ID = "menu_other"
MENU_RESCHEDULE_ID = "menu_reschedule"
MENU_PRICING_ID = "menu_pricing"
MENU_BACK_ID = "menu_back"

PRIMARY_MENU_BUTTONS: list[ButtonOption] = [
    ButtonOption(id=MENU_BOOK_NEW_ID, title="Book new"),
    ButtonOption(id=MENU_CANCEL_ID, title="Cancel"),
    ButtonOption(id=MENU_OTHER_ID, title="Other"),
]

OTHER_MENU_BUTTONS: list[ButtonOption] = [
    ButtonOption(id=MENU_RESCHEDULE_ID, title="Reschedule"),
    ButtonOption(id=MENU_PRICING_ID, title="Pricing"),
    ButtonOption(id=MENU_BACK_ID, title="Back"),
]

_INTENT_BUTTON_MAP: dict[str, Intent] = {
    MENU_BOOK_NEW_ID: Intent.NEW_BOOKING,
    MENU_CANCEL_ID: Intent.CANCEL,
    MENU_RESCHEDULE_ID: Intent.RESCHEDULE,
    MENU_PRICING_ID: Intent.PRICING,
    # Backward compatibility for older button payloads.
    "book_service": Intent.NEW_BOOKING,
    "cancel_booking": Intent.CANCEL,
    "reschedule": Intent.RESCHEDULE,
    "pricing": Intent.PRICING,
    "speak_to_person": Intent.ESCALATE,
}

_CONTEXT_BUTTON_MAP: dict[str, str] = {
    MENU_OTHER_ID: OTHER_MENU_CONTEXT,
    MENU_BACK_ID: PRIMARY_MENU_CONTEXT,
}

_PRIMARY_NUMERIC_MENU_MAP: dict[str, str] = {
    "1": MENU_BOOK_NEW_ID,
    "2": MENU_CANCEL_ID,
    "3": MENU_OTHER_ID,
}

_OTHER_NUMERIC_MENU_MAP: dict[str, str] = {
    "1": MENU_RESCHEDULE_ID,
    "2": MENU_PRICING_ID,
    "3": MENU_BACK_ID,
}

_PRIMARY_TEXT_MENU_MAP: dict[str, str] = {
    "book": MENU_BOOK_NEW_ID,
    "book new": MENU_BOOK_NEW_ID,
    "cancel": MENU_CANCEL_ID,
    "other": MENU_OTHER_ID,
}

_OTHER_TEXT_MENU_MAP: dict[str, str] = {
    "reschedule": MENU_RESCHEDULE_ID,
    "pricing": MENU_PRICING_ID,
    "back": MENU_BACK_ID,
    "go back": MENU_BACK_ID,
    "main menu": MENU_BACK_ID,
}


def normalize_menu_context(value: str | None) -> str:
    if normalize_text(value).casefold() == OTHER_MENU_CONTEXT:
        return OTHER_MENU_CONTEXT
    return PRIMARY_MENU_CONTEXT


def resolve_menu_selection_id(*, menu_context: str, selection_text: str | None) -> str | None:
    candidate = normalize_text(selection_text).casefold()
    if not candidate:
        return None
    if normalize_menu_context(menu_context) == OTHER_MENU_CONTEXT:
        return _OTHER_NUMERIC_MENU_MAP.get(candidate) or _OTHER_TEXT_MENU_MAP.get(candidate)
    return _PRIMARY_NUMERIC_MENU_MAP.get(candidate) or _PRIMARY_TEXT_MENU_MAP.get(candidate)


def intent_from_menu_selection(selection_id: str | None) -> Intent | None:
    candidate = normalize_text(selection_id).casefold()
    if not candidate:
        return None
    return _INTENT_BUTTON_MAP.get(candidate)


def menu_context_from_selection(selection_id: str | None) -> str | None:
    candidate = normalize_text(selection_id).casefold()
    if not candidate:
        return None
    return _CONTEXT_BUTTON_MAP.get(candidate)
