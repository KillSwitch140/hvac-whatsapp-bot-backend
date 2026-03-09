"""Deterministic parsing helpers and LLM merge helpers for orchestration."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.domain.enums import ChatState, Intent, MessageType, TimeOfDay
from app.domain.models import ChatSession, InboundMessage, LLMTurnResult, SlotOption
from app.utils.dates import utc_now
from app.utils.text import looks_like_booking_reference, normalize_text

_HANDOFF_PHRASES: tuple[str, ...] = (
    "human",
    "person",
    "representative",
    "agent",
    "talk to someone",
    "real person",
    "customer support",
)

_YES_VALUES: set[str] = {
    "yes",
    "y",
    "yeah",
    "yep",
    "yup",
    "sure",
    "ok",
    "okay",
    "proceed",
    "confirm",
}

_NO_VALUES: set[str] = {
    "no",
    "n",
    "nope",
    "nah",
    "cancel",
    "stop",
}

_ORDINAL_TO_INDEX: dict[str, int] = {
    "first": 0,
    "1st": 0,
    "second": 1,
    "2nd": 1,
    "third": 2,
    "3rd": 2,
    "fourth": 3,
    "4th": 3,
    "fifth": 4,
    "5th": 4,
}

_MONTH_TO_NUMBER: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def _normalized_lower(text: str | None) -> str:
    return normalize_text(text).casefold()


def detect_human_handoff(text: str | None) -> bool:
    """Detect explicit user requests for a human representative."""
    candidate = _normalized_lower(text)
    if not candidate:
        return False
    return any(phrase in candidate for phrase in _HANDOFF_PHRASES)


def parse_yes_no(text: str | None) -> str | None:
    """Parse user input into a yes/no signal when possible."""
    candidate = _normalized_lower(text)
    if not candidate:
        return None

    cleaned = re.sub(r"[^a-z0-9\s]", "", candidate).strip()
    if not cleaned:
        return None

    if cleaned in _YES_VALUES:
        return "yes"
    if cleaned in _NO_VALUES:
        return "no"
    if cleaned.startswith("yes ") or cleaned.startswith("okay ") or cleaned.startswith("ok "):
        return "yes"
    if cleaned.startswith("no "):
        return "no"

    tokens = set(cleaned.split())
    if tokens.intersection(_YES_VALUES):
        return "yes"
    if tokens.intersection(_NO_VALUES):
        return "no"

    return None


def parse_intent_from_text(text: str | None) -> Intent:
    """Deterministically map free-text requests to an intent."""
    candidate = _normalized_lower(text)
    if not candidate:
        return Intent.UNKNOWN

    if detect_human_handoff(candidate):
        return Intent.ESCALATE

    if any(
        phrase in candidate
        for phrase in (
            "reschedule",
            "change appointment",
            "move appointment",
            "move my appointment",
            "different time",
            "new time",
        )
    ):
        return Intent.RESCHEDULE

    if any(
        phrase in candidate
        for phrase in (
            "cancel booking",
            "cancel appointment",
            "cancel my booking",
            "cancel",
            "cancellation",
        )
    ):
        return Intent.CANCEL

    if any(
        phrase in candidate
        for phrase in (
            "price",
            "pricing",
            "cost",
            "rate",
            "fee",
            "how much",
            "quote",
        )
    ):
        return Intent.PRICING

    if any(
        phrase in candidate
        for phrase in (
            "book",
            "booking",
            "schedule",
            "appointment",
            "service call",
            "send technician",
        )
    ):
        return Intent.NEW_BOOKING

    return Intent.UNKNOWN


def parse_name(text: str | None) -> str | None:
    """Fallback parser for collecting a customer name."""
    candidate = normalize_text(text)
    if not candidate:
        return None

    lowered = candidate.casefold()
    for prefix in ("my name is ", "i am ", "im ", "this is "):
        if lowered.startswith(prefix):
            candidate = candidate[len(prefix) :].strip()
            lowered = candidate.casefold()
            break

    if not candidate or len(candidate) > 60:
        return None
    if len(candidate.split()) > 6:
        return None
    if any(ch.isdigit() for ch in candidate):
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", candidate):
        return None
    return candidate


def parse_city(text: str | None) -> str | None:
    """Fallback parser for collecting a city name."""
    candidate = normalize_text(text)
    if not candidate:
        return None

    lowered = candidate.casefold()
    for prefix in ("i am in ", "in ", "city is "):
        if lowered.startswith(prefix):
            candidate = candidate[len(prefix) :].strip()
            break

    if not candidate or len(candidate) > 80:
        return None
    if any(ch.isdigit() for ch in candidate):
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", candidate):
        return None
    return candidate


def _slot_by_index(index: int, available_slots: list[SlotOption]) -> SlotOption | None:
    if index < 0 or index >= len(available_slots):
        return None
    return available_slots[index]


def parse_slot_selection(text: str | None, available_slots: list[SlotOption]) -> SlotOption | None:
    """Parse slot selection from text using number or ordinal word."""
    if not available_slots:
        return None

    candidate = _normalized_lower(text)
    if not candidate:
        return None

    if candidate.isdigit():
        return _slot_by_index(int(candidate) - 1, available_slots)

    slot_match = re.search(r"\b(?:slot|option|choice)\s*#?\s*(\d+)\b", candidate)
    if slot_match:
        return _slot_by_index(int(slot_match.group(1)) - 1, available_slots)

    standalone_number = re.fullmatch(r".*\b(\d+)\b.*", candidate)
    if standalone_number and len(candidate.split()) <= 5:
        return _slot_by_index(int(standalone_number.group(1)) - 1, available_slots)

    for label, index in _ORDINAL_TO_INDEX.items():
        if re.search(rf"\b{re.escape(label)}\b", candidate):
            return _slot_by_index(index, available_slots)

    return None


def parse_requested_time_of_day(text: str | None) -> TimeOfDay | None:
    """Parse coarse time-of-day preference from natural language."""
    candidate = _normalized_lower(text)
    if not candidate:
        return None

    explicit_time = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", candidate)
    if explicit_time:
        hour = int(explicit_time.group(1))
        meridian = explicit_time.group(3)
        if meridian == "am":
            normalized_hour = 0 if hour == 12 else hour
        else:
            normalized_hour = 12 if hour == 12 else hour + 12

        if normalized_hour < 12:
            return TimeOfDay.MORNING
        if normalized_hour < 16:
            return TimeOfDay.AFTERNOON
        return TimeOfDay.EVENING

    if any(token in candidate for token in ("morning", "before noon")):
        return TimeOfDay.MORNING
    if any(token in candidate for token in ("afternoon", "midday", "noon")):
        return TimeOfDay.AFTERNOON
    if any(token in candidate for token in ("evening", "after work", "night", "tonight")):
        return TimeOfDay.EVENING
    return None


def _normalize_month_day(month_name: str, day_str: str, *, today: date) -> str | None:
    month_number = _MONTH_TO_NUMBER.get(month_name.casefold())
    if month_number is None:
        return None

    try:
        day = int(day_str)
    except ValueError:
        return None

    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month_number, day)
        except ValueError:
            return None
        if candidate >= today:
            return candidate.isoformat()
    return None


def parse_requested_date(text: str | None) -> str | None:
    """Parse requested date from common natural-language forms into ISO date."""
    candidate = _normalized_lower(text)
    if not candidate:
        return None

    today = utc_now().date()
    compact = re.sub(r"[,.]", " ", candidate)

    if "today" in compact:
        return today.isoformat()
    if "tomorrow" in compact:
        return date.fromordinal(today.toordinal() + 1).isoformat()

    iso_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", compact)
    if iso_match:
        return iso_match.group(1)

    month_day = re.search(
        r"\b("
        r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
        r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
        r")\s+(\d{1,2})(?:st|nd|rd|th)?\b",
        compact,
    )
    if month_day:
        parsed = _normalize_month_day(month_day.group(1), month_day.group(2), today=today)
        if parsed:
            return parsed

    day_month = re.search(
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+("
        r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
        r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
        r")\b",
        compact,
    )
    if day_month:
        parsed = _normalize_month_day(day_month.group(2), day_month.group(1), today=today)
        if parsed:
            return parsed

    return None


def parse_slot_navigation_command(text: str | None) -> str | None:
    """Parse pagination-like navigation commands while offering slots."""
    candidate = _normalized_lower(text)
    if not candidate:
        return None

    if any(token in candidate for token in ("next", "more", "another option", "another one", "show more")):
        return "next"
    if any(token in candidate for token in ("back", "previous", "go back")):
        return "back"
    return None


def should_use_llm(session: ChatSession, msg: InboundMessage) -> bool:
    """Decide whether this turn should call the extractor after deterministic parsing."""
    if msg.message_type in {MessageType.BUTTON, MessageType.LIST, MessageType.INTERACTIVE}:
        return False
    if msg.button_id or msg.list_row_id:
        return False

    text = normalize_text(msg.text)
    if not text:
        return False

    yes_no_states = {
        ChatState.AFTER_HOURS_DISCLOSURE,
        ChatState.CONFIRMING_BOOKING,
        ChatState.PRICING_FOLLOWUP,
        ChatState.WRAP_UP,
    }

    if session.state in yes_no_states and parse_yes_no(text) is not None:
        return False

    if session.state == ChatState.COLLECTING_BOOKING_REF and looks_like_booking_reference(text):
        return False

    if session.state == ChatState.OFFERING_SLOT and parse_slot_selection(text, session.available_slots) is not None:
        return False

    if session.state == ChatState.INTENT_DETECTION:
        return parse_intent_from_text(text) == Intent.UNKNOWN

    if session.state in {
        ChatState.COLLECTING_ISSUE_DESCRIPTION,
        ChatState.COLLECTING_BOOKING_REF,
        ChatState.OFFERING_SLOT,
    }:
        return True

    if session.state in yes_no_states:
        return parse_yes_no(text) is None

    return False


def _time_of_day_for_slot(slot: SlotOption) -> TimeOfDay | None:
    if not slot.start_time:
        return None
    try:
        hour = int(slot.start_time.split(":", maxsplit=1)[0])
    except (ValueError, IndexError):
        return None

    if hour < 12:
        return TimeOfDay.MORNING
    if hour < 16:
        return TimeOfDay.AFTERNOON
    return TimeOfDay.EVENING


def _choose_slot_from_llm(
    available_slots: list[SlotOption],
    requested_date: str | None,
    requested_time_of_day: TimeOfDay | None,
) -> SlotOption | None:
    if not available_slots:
        return None

    if requested_date:
        for slot in available_slots:
            if slot.date == requested_date and (
                requested_time_of_day is None or _time_of_day_for_slot(slot) == requested_time_of_day
            ):
                return slot

    if requested_time_of_day is not None:
        for slot in available_slots:
            if _time_of_day_for_slot(slot) == requested_time_of_day:
                return slot

    return None


def apply_llm_result_to_inputs(
    *,
    session: ChatSession,
    llm_result: LLMTurnResult,
    parsed_inputs: dict[str, Any],
) -> dict[str, Any]:
    """Merge LLM extraction into normalized state-machine inputs."""
    merged = dict(parsed_inputs)
    detected_intent = merged.get("detected_intent")
    if detected_intent in (None, Intent.UNKNOWN) and llm_result.intent is not None:
        merged["detected_intent"] = llm_result.intent

    if not merged.get("parsed_yes_no") and llm_result.yes_no in {"yes", "no"}:
        merged["parsed_yes_no"] = llm_result.yes_no

    if not merged.get("selected_slot"):
        merged["selected_slot"] = _choose_slot_from_llm(
            available_slots=session.available_slots,
            requested_date=llm_result.requested_date,
            requested_time_of_day=llm_result.requested_time_of_day,
        )

    slot_updates: dict[str, Any] = dict(merged.get("slot_updates") or {})
    if llm_result.customer_name and not session.slots.customer_name:
        slot_updates["customer_name"] = llm_result.customer_name
    if llm_result.city and not session.slots.city:
        slot_updates["city"] = llm_result.city
    if llm_result.booking_id and not session.slots.booking_id:
        slot_updates["booking_id"] = llm_result.booking_id
    if llm_result.issue_description and not session.slots.issue_description:
        slot_updates["issue_description"] = llm_result.issue_description
    if llm_result.requested_date:
        slot_updates["requested_date"] = llm_result.requested_date
    if llm_result.requested_time_of_day:
        slot_updates["requested_time_of_day"] = llm_result.requested_time_of_day
    if slot_updates:
        merged["slot_updates"] = slot_updates

    if llm_result.is_emergency:
        merged["is_emergency"] = True

    if not normalize_text(merged.get("text")):
        for candidate in (
            llm_result.booking_id,
            llm_result.customer_name,
            llm_result.city,
            llm_result.issue_description,
        ):
            if candidate:
                merged["text"] = candidate
                break

    return merged
