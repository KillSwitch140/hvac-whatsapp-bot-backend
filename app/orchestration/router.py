"""Main deterministic orchestration entrypoint for inbound messages."""

from __future__ import annotations

import re
from typing import Any

from app.domain.enums import ChatState, Intent, OutboundMessageKind
from app.domain.models import ChatSession, ChatSlots, InboundMessage, OutboundMessage, SlotOption
from app.llm.extractor import OpenAIExtractor
from app.orchestration.handlers import (
    apply_llm_result_to_inputs,
    detect_human_handoff,
    parse_requested_date,
    parse_requested_time_of_day,
    parse_intent_from_text,
    parse_slot_navigation_command,
    parse_slot_selection,
    parse_yes_no,
    should_use_llm,
)
from app.orchestration.menu import (
    PRIMARY_MENU_CONTEXT,
    intent_from_menu_selection,
    menu_context_from_selection,
    normalize_menu_context,
    resolve_menu_selection_id,
)
from app.orchestration.response_builder import (
    build_invalid_booking_reference_prompt,
    build_response,
    build_slot_conflict_prompt,
    build_stale_slot_prompt,
)
from app.orchestration.state_machine import apply_user_input
from app.repositories import get_repository_registry
from app.services import (
    availability_service,
    booking_service,
    escalation_service,
    idempotency_service,
    session_service,
)
from app.utils.dates import add_hours
from app.utils.emergency import contains_emergency_phrase
from app.utils.logging import get_logger
from app.utils.text import looks_like_booking_reference, normalize_text

logger = get_logger(__name__)

extractor = OpenAIExtractor()

EMERGENCY_SAFETY_TEXT = (
    "If you suspect gas, carbon monoxide, or fire, please leave the building immediately "
    "and call emergency services if needed. For gas-related emergencies, contact your gas "
    "utility right away. A team member will follow up."
)

INFRASTRUCTURE_ESCALATION_TEXT = (
    "I am having trouble accessing scheduling right now. "
    "I am escalating this conversation to a team member for follow-up."
)

STALE_MENU_SELECTION_TEXT = "That option is no longer valid. Please choose from the current menu."

_YES_NO_STATES = {
    ChatState.AFTER_HOURS_DISCLOSURE,
    ChatState.CONFIRMING_BOOKING,
    ChatState.PRICING_FOLLOWUP,
    ChatState.WRAP_UP,
}

_SLOT_CHOICE_PATTERN = re.compile(r"\b(?:slot|option|choice)\s*#?\s*(\d+)\b", flags=re.IGNORECASE)
_SLOT_ORDINALS = {"first", "1st", "second", "2nd", "third", "3rd", "fourth", "4th"}
_MENU_OVERRIDE_BLOCKLIST_STATES = {
    ChatState.GREETING,
    ChatState.COLLECTING_CUSTOMER_NAME,
    ChatState.COLLECTING_CITY,
}
_SLOT_PAGE_SIZE = 3


def _combined_user_text(msg: InboundMessage) -> str:
    pieces = [
        msg.text,
        msg.button_id,
        msg.button_title,
        msg.list_row_id,
        msg.list_row_title,
    ]
    return " ".join(part for part in pieces if part).strip()


def _selection_id_from_message(
    *,
    session: ChatSession,
    msg: InboundMessage,
    fallback_text: str | None,
) -> str | None:
    direct_selection = normalize_text(msg.button_id or msg.list_row_id).casefold()
    if direct_selection:
        return direct_selection
    if session.state != ChatState.INTENT_DETECTION:
        return None
    return resolve_menu_selection_id(menu_context=session.slots.menu_context, selection_text=fallback_text)


def _detected_intent_from_message(
    *,
    selection_id: str | None,
    fallback_text: str | None,
) -> Intent:
    mapped = intent_from_menu_selection(selection_id)
    if mapped:
        return mapped
    return parse_intent_from_text(fallback_text)


def _menu_context_update_from_selection(selection_id: str | None) -> str | None:
    context = menu_context_from_selection(selection_id)
    if context is None:
        return None
    return normalize_menu_context(context)


def _menu_selection_attempted(
    *,
    session: ChatSession,
    msg: InboundMessage,
    fallback_text: str | None,
) -> bool:
    if session.state != ChatState.INTENT_DETECTION:
        return False
    if normalize_text(msg.button_id or msg.list_row_id):
        return True
    candidate = normalize_text(fallback_text).casefold()
    return candidate in {"1", "2", "3"}


def _apply_global_intent_override(session: ChatSession, detected_intent: Intent) -> bool:
    if detected_intent in {Intent.UNKNOWN, Intent.ESCALATE}:
        return False
    if session.state in _MENU_OVERRIDE_BLOCKLIST_STATES:
        return False

    if session.intent == detected_intent:
        if detected_intent == Intent.NEW_BOOKING and session.state in {
            ChatState.COLLECTING_ISSUE_DESCRIPTION,
            ChatState.OFFERING_SLOT,
            ChatState.AFTER_HOURS_DISCLOSURE,
            ChatState.CONFIRMING_BOOKING,
            ChatState.CLOSING,
        }:
            return False
        if detected_intent == Intent.RESCHEDULE and session.state in {
            ChatState.COLLECTING_BOOKING_REF,
            ChatState.OFFERING_SLOT,
            ChatState.AFTER_HOURS_DISCLOSURE,
            ChatState.CONFIRMING_BOOKING,
            ChatState.CLOSING,
        }:
            return False
        if detected_intent == Intent.CANCEL and session.state in {
            ChatState.COLLECTING_BOOKING_REF,
            ChatState.CONFIRMING_BOOKING,
            ChatState.CLOSING,
        }:
            return False
        if detected_intent == Intent.PRICING and session.state in {ChatState.PRICING, ChatState.PRICING_FOLLOWUP}:
            return False

    session_service.clear_task_slots(session)
    session.slots.menu_context = PRIMARY_MENU_CONTEXT
    session.intent = detected_intent

    if detected_intent == Intent.NEW_BOOKING:
        session.state = ChatState.COLLECTING_ISSUE_DESCRIPTION
    elif detected_intent in {Intent.RESCHEDULE, Intent.CANCEL}:
        session.state = ChatState.COLLECTING_BOOKING_REF
    elif detected_intent == Intent.PRICING:
        session.state = ChatState.PRICING
    return True


def _parse_yes_no_from_message(msg: InboundMessage, fallback_text: str | None) -> str | None:
    button_like = normalize_text(msg.button_id or msg.list_row_id)
    if button_like.casefold() in {"yes", "no"}:
        return button_like.casefold()
    return parse_yes_no(fallback_text)


def _user_attempted_slot_selection(msg: InboundMessage, text_for_parsing: str | None) -> bool:
    if msg.list_row_id or msg.button_id:
        return True

    candidate = normalize_text(text_for_parsing).casefold()
    if not candidate:
        return False
    if candidate.isdigit():
        return True
    if _SLOT_CHOICE_PATTERN.search(candidate):
        return True
    if candidate in _SLOT_ORDINALS:
        return True
    return False


def _clear_selected_slot(session: ChatSession) -> None:
    session.slots.preferred_date = None
    session.slots.preferred_start_time = None
    session.slots.preferred_end_time = None
    session.slots.pricing_tier = None
    session.slots.confirmed = False


def _max_slot_start_index(total_slots: int) -> int:
    if total_slots <= 0:
        return 0
    return max(0, total_slots - _SLOT_PAGE_SIZE)


def _clamp_slot_offer_index(session: ChatSession) -> None:
    session.slot_offer_index = min(max(0, session.slot_offer_index), _max_slot_start_index(len(session.available_slots)))


def _visible_slot_window(session: ChatSession) -> list[SlotOption]:
    if not session.available_slots:
        return []
    _clamp_slot_offer_index(session)
    start = session.slot_offer_index
    end = start + _SLOT_PAGE_SIZE
    return session.available_slots[start:end]


def _advance_slot_page(session: ChatSession, *, direction: str) -> None:
    if direction == "next":
        session.slot_offer_index = min(
            session.slot_offer_index + _SLOT_PAGE_SIZE,
            _max_slot_start_index(len(session.available_slots)),
        )
        return
    if direction == "back":
        session.slot_offer_index = max(0, session.slot_offer_index - _SLOT_PAGE_SIZE)


async def _log_turn_safe(
    *,
    session: ChatSession,
    direction: str,
    actor: str,
    message_type: str,
    body: str | None,
    payload: dict[str, Any] | None = None,
    provider_message_id: str | None = None,
) -> None:
    if not session.conversation_id:
        return

    try:
        repos = get_repository_registry()
        await repos.turns.create_turn(
            conversation_id=session.conversation_id,
            direction=direction,
            actor=actor,
            message_type=message_type,
            body=body,
            payload=payload,
            provider_message_id=provider_message_id,
        )
    except Exception as exc:
        logger.warning(
            "Turn persistence failed | phone=%s | conversation_id=%s | direction=%s | error=%s",
            session.phone_number,
            session.conversation_id,
            direction,
            exc,
        )


async def _log_outbound_turns(session: ChatSession, outbound_messages: list[OutboundMessage]) -> None:
    for message in outbound_messages:
        await _log_turn_safe(
            session=session,
            direction="outbound",
            actor="bot",
            message_type=message.kind.value,
            body=message.body,
            payload=message.model_dump(mode="json"),
        )


async def _persist_session_and_mark_processed(
    *,
    session: ChatSession,
    msg: InboundMessage,
    end_status: str | None = None,
    end_outcome: str | None = None,
) -> ChatSession:
    if end_status:
        session.active = False
        await session_service.end_session(session, status=end_status, outcome=end_outcome)
    else:
        session = await session_service.save_session(session)
    await idempotency_service.mark_processed(msg.provider, msg.provider_message_id, msg.phone_number)
    return session


async def _finalize_turn(
    *,
    session: ChatSession,
    msg: InboundMessage,
    outbound_messages: list[OutboundMessage],
) -> tuple[ChatSession, list[OutboundMessage]]:
    await _log_outbound_turns(session, outbound_messages)
    terminal = _terminal_session_outcome(session)
    if terminal:
        session = await _persist_session_and_mark_processed(
            session=session,
            msg=msg,
            end_status=terminal[0],
            end_outcome=terminal[1],
        )
    else:
        session = await _persist_session_and_mark_processed(session=session, msg=msg)
    return session, outbound_messages


async def _escalate_now(
    *,
    session: ChatSession,
    msg: InboundMessage,
    reason: str,
    outbound: list[OutboundMessage],
    emergency: bool = False,
) -> tuple[ChatSession, list[OutboundMessage]]:
    session.is_emergency = session.is_emergency or emergency or "emergency" in reason.casefold()
    session.intent = Intent.ESCALATE
    session.state = ChatState.ESCALATING
    await escalation_service.log_escalation(
        phone_number=msg.phone_number,
        reason=reason,
        session=session,
    )
    return await _finalize_turn(session=session, msg=msg, outbound_messages=outbound)


def _deterministic_inputs_insufficient(
    *,
    session: ChatSession,
    text_for_parsing: str | None,
    detected_intent: Intent,
    parsed_yes_no: str | None,
    selected_slot: Any,
    slot_updates: dict[str, Any] | None = None,
) -> bool:
    if not text_for_parsing:
        return False

    if session.state == ChatState.INTENT_DETECTION:
        return detected_intent == Intent.UNKNOWN

    if session.state in _YES_NO_STATES:
        return parsed_yes_no is None

    if session.state == ChatState.OFFERING_SLOT:
        updates = slot_updates or {}
        if updates.get("requested_date") or updates.get("requested_time_of_day"):
            return False
        return selected_slot is None

    if session.state == ChatState.COLLECTING_BOOKING_REF:
        return not looks_like_booking_reference(text_for_parsing)

    if session.state == ChatState.COLLECTING_ISSUE_DESCRIPTION:
        return True

    return False


def _apply_slot_updates(session: ChatSession, slot_updates: dict[str, Any]) -> None:
    for field_name, value in slot_updates.items():
        if value is None:
            continue
        if hasattr(session.slots, field_name):
            setattr(session.slots, field_name, value)


def _terminal_session_outcome(session: ChatSession) -> tuple[str, str] | None:
    if session.state == ChatState.ENDED:
        return "ended", "completed"
    if session.state == ChatState.OUT_OF_AREA:
        return "ended", "out_of_area"
    if session.state == ChatState.ESCALATING:
        return "escalated", "emergency_escalated" if session.is_emergency else "escalated"
    return None


async def _load_slots_or_escalate(
    *,
    session: ChatSession,
    msg: InboundMessage,
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    try:
        session.available_slots = await availability_service.get_available_slots(
            requested_date=session.slots.requested_date,
            requested_time_of_day=session.slots.requested_time_of_day,
            standard_only=False,
        )
    except Exception as exc:
        logger.warning("Availability lookup failed | phone=%s | error=%s", msg.phone_number, exc)
        return await _escalate_now(
            session=session,
            msg=msg,
            reason="Availability lookup failed",
            outbound=[OutboundMessage(kind=OutboundMessageKind.TEXT, body=INFRASTRUCTURE_ESCALATION_TEXT)],
        )
    return None


async def _validate_booking_reference_or_reprompt(
    *,
    session: ChatSession,
    msg: InboundMessage,
    prior_state: ChatState,
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    if prior_state != ChatState.COLLECTING_BOOKING_REF:
        return None
    if session.intent not in {Intent.CANCEL, Intent.RESCHEDULE}:
        return None
    if not session.slots.booking_id:
        return None

    try:
        booking = await booking_service.lookup_booking_reference(session.slots.booking_id)
    except Exception:
        return await _escalate_now(
            session=session,
            msg=msg,
            reason="Booking reference lookup failed",
            outbound=[OutboundMessage(kind=OutboundMessageKind.TEXT, body=INFRASTRUCTURE_ESCALATION_TEXT)],
        )

    if booking:
        return None

    session.state = ChatState.COLLECTING_BOOKING_REF
    session.slots.booking_id = None
    _clear_selected_slot(session)
    return await _finalize_turn(
        session=session,
        msg=msg,
        outbound_messages=[build_invalid_booking_reference_prompt()],
    )


async def _handle_duplicate_replay(
    msg: InboundMessage,
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    if not await idempotency_service.is_processed(msg.provider, msg.provider_message_id):
        return None
    logger.info("Duplicate inbound ignored: %s/%s", msg.provider, msg.provider_message_id)
    existing = await session_service.get_existing_session(msg.phone_number)
    if existing is not None:
        return existing, []
    return (
        ChatSession(
            phone_number=msg.phone_number,
            state=ChatState.GREETING,
            slots=ChatSlots(),
            active=True,
        ),
        [],
    )


async def _load_or_restart_session(msg: InboundMessage) -> ChatSession:
    session = await session_service.get_or_create_session(msg.phone_number)
    if not session.active or session.state == ChatState.ENDED:
        session = await session_service.get_or_create_session(msg.phone_number)
    session.slots.menu_context = normalize_menu_context(session.slots.menu_context)
    return session


def _build_parsed_inputs(
    *,
    session: ChatSession,
    msg: InboundMessage,
    text_for_parsing: str | None,
) -> dict[str, Any]:
    slot_updates: dict[str, Any] = {}
    if session.state == ChatState.OFFERING_SLOT:
        requested_date = parse_requested_date(text_for_parsing)
        requested_time_of_day = parse_requested_time_of_day(text_for_parsing)
        if requested_date:
            slot_updates["requested_date"] = requested_date
        if requested_time_of_day:
            slot_updates["requested_time_of_day"] = requested_time_of_day

    visible_slots = _visible_slot_window(session)
    selection_id = _selection_id_from_message(
        session=session,
        msg=msg,
        fallback_text=text_for_parsing,
    )
    detected_intent = _detected_intent_from_message(
        selection_id=selection_id,
        fallback_text=text_for_parsing,
    )
    menu_context_update = _menu_context_update_from_selection(selection_id)

    return {
        "text": text_for_parsing,
        "detected_intent": detected_intent,
        "parsed_yes_no": _parse_yes_no_from_message(msg, text_for_parsing),
        "selected_slot": parse_slot_selection(
            msg.list_row_id or msg.button_id or text_for_parsing,
            visible_slots,
        ),
        "selection_id": selection_id,
        "menu_context_update": menu_context_update,
        "menu_selection_attempted": _menu_selection_attempted(
            session=session,
            msg=msg,
            fallback_text=text_for_parsing,
        ),
        "slot_choice_attempted": _user_attempted_slot_selection(msg, text_for_parsing),
        "slot_navigation_command": parse_slot_navigation_command(text_for_parsing),
        "slot_updates": slot_updates,
        "is_emergency": False,
    }


async def _handle_menu_paths(
    *,
    session: ChatSession,
    msg: InboundMessage,
    parsed_inputs: dict[str, Any],
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    if parsed_inputs["menu_context_update"] is not None:
        session_service.clear_task_slots(session)
        session.slots.menu_context = parsed_inputs["menu_context_update"]
        session.state = ChatState.INTENT_DETECTION
        return await _finalize_turn(
            session=session,
            msg=msg,
            outbound_messages=build_response(session),
        )

    if (
        session.state == ChatState.INTENT_DETECTION
        and parsed_inputs["menu_selection_attempted"]
        and parsed_inputs["menu_context_update"] is None
        and parsed_inputs["detected_intent"] == Intent.UNKNOWN
        and parsed_inputs["parsed_yes_no"] is None
    ):
        return await _finalize_turn(
            session=session,
            msg=msg,
            outbound_messages=[
                OutboundMessage(kind=OutboundMessageKind.TEXT, body=STALE_MENU_SELECTION_TEXT),
                *build_response(session),
            ],
        )

    if _apply_global_intent_override(session, parsed_inputs["detected_intent"]):
        preface_messages: list[OutboundMessage] = []
        if session.state == ChatState.PRICING:
            preface_messages = build_response(session)
            session.state = ChatState.PRICING_FOLLOWUP
        return await _finalize_turn(
            session=session,
            msg=msg,
            outbound_messages=[*preface_messages, *build_response(session)],
        )
    return None


async def _handle_pre_llm_validations(
    *,
    session: ChatSession,
    msg: InboundMessage,
    parsed_inputs: dict[str, Any],
    text_for_parsing: str | None,
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    if (
        session.state == ChatState.COLLECTING_BOOKING_REF
        and session.intent in {Intent.CANCEL, Intent.RESCHEDULE}
        and text_for_parsing
        and parsed_inputs["detected_intent"] in {Intent.UNKNOWN, session.intent}
        and not looks_like_booking_reference(text_for_parsing)
    ):
        session.slots.booking_id = None
        return await _finalize_turn(
            session=session,
            msg=msg,
            outbound_messages=[build_invalid_booking_reference_prompt()],
        )

    if session.state == ChatState.OFFERING_SLOT and not session.available_slots:
        escalated = await _load_slots_or_escalate(session=session, msg=msg)
        if escalated:
            return escalated

    if session.state == ChatState.OFFERING_SLOT and parsed_inputs.get("slot_navigation_command") in {"next", "back"}:
        _advance_slot_page(session, direction=str(parsed_inputs["slot_navigation_command"]))
        return await _finalize_turn(
            session=session,
            msg=msg,
            outbound_messages=build_response(session),
        )

    if session.state == ChatState.OFFERING_SLOT and parsed_inputs.get("parsed_yes_no") == "no":
        _advance_slot_page(session, direction="next")
        return await _finalize_turn(
            session=session,
            msg=msg,
            outbound_messages=build_response(session),
        )

    if (
        session.state == ChatState.OFFERING_SLOT
        and parsed_inputs["slot_choice_attempted"]
        and parsed_inputs["selected_slot"] is None
        and not (parsed_inputs.get("slot_updates") or {}).get("requested_date")
        and not (parsed_inputs.get("slot_updates") or {}).get("requested_time_of_day")
    ):
        escalated = await _load_slots_or_escalate(session=session, msg=msg)
        if escalated:
            return escalated
        session.state = ChatState.OFFERING_SLOT
        outbound = [build_stale_slot_prompt(), *build_response(session)]
        return await _finalize_turn(session=session, msg=msg, outbound_messages=outbound)

    return None


async def _run_closing_actions(
    *,
    session: ChatSession,
    msg: InboundMessage,
    preface_messages: list[OutboundMessage],
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    if session.state != ChatState.CLOSING:
        return None

    if session.intent == Intent.NEW_BOOKING:
        action_result = await booking_service.create_booking(session)
    elif session.intent == Intent.RESCHEDULE:
        action_result = await booking_service.reschedule_booking(session)
    elif session.intent == Intent.CANCEL:
        action_result = await booking_service.cancel_booking(session)
    else:
        action_result = await booking_service.create_booking(session)

    if action_result.success:
        session.state = ChatState.WRAP_UP
    elif action_result.invalid_reference:
        session.state = ChatState.COLLECTING_BOOKING_REF
        session.slots.booking_id = None
        _clear_selected_slot(session)
        preface_messages.append(build_invalid_booking_reference_prompt())
    elif action_result.escalate:
        session.state = ChatState.ESCALATING
        await escalation_service.log_escalation(
            phone_number=msg.phone_number,
            reason=action_result.message or "Booking action escalated",
            session=session,
        )
    elif action_result.conflict:
        session.state = ChatState.OFFERING_SLOT
        _clear_selected_slot(session)
        session.available_slots = []
        escalated = await _load_slots_or_escalate(session=session, msg=msg)
        if escalated:
            return escalated
        preface_messages.append(build_slot_conflict_prompt())

    return None


def _requested_filter_label(requested_date: str | None, requested_time_of_day: Any | None) -> str:
    parts: list[str] = []
    if requested_date:
        parts.append(requested_date)
    if requested_time_of_day:
        parts.append(str(requested_time_of_day.value if hasattr(requested_time_of_day, "value") else requested_time_of_day).casefold())
    return " and ".join(parts)


async def _apply_slot_preference_navigation(
    *,
    session: ChatSession,
    msg: InboundMessage,
) -> tuple[ChatSession, list[OutboundMessage]] | None:
    if session.state != ChatState.OFFERING_SLOT:
        return None

    requested_date = session.slots.requested_date
    requested_time_of_day = session.slots.requested_time_of_day
    if not requested_date and not requested_time_of_day:
        return None

    try:
        preferred_slots = await availability_service.get_available_slots(
            requested_date=requested_date,
            requested_time_of_day=requested_time_of_day,
            standard_only=False,
        )
    except Exception as exc:
        logger.warning("Preference-based availability lookup failed | phone=%s | error=%s", msg.phone_number, exc)
        return await _escalate_now(
            session=session,
            msg=msg,
            reason="Preference-based availability lookup failed",
            outbound=[OutboundMessage(kind=OutboundMessageKind.TEXT, body=INFRASTRUCTURE_ESCALATION_TEXT)],
        )

    preface_messages: list[OutboundMessage] = []
    if preferred_slots:
        session.available_slots = preferred_slots
        session.slot_offer_index = 0
    else:
        fallback_slots = await availability_service.get_available_slots(
            requested_date=None,
            requested_time_of_day=None,
            standard_only=False,
        )
        session.available_slots = fallback_slots
        session.slot_offer_index = 0
        label = _requested_filter_label(requested_date, requested_time_of_day)
        if label:
            preface_messages.append(
                OutboundMessage(
                    kind=OutboundMessageKind.TEXT,
                    body=f"I couldnt find appointments for {label}. Here are the closest available options.",
                )
            )

    session.slots.requested_date = None
    session.slots.requested_time_of_day = None
    _clamp_slot_offer_index(session)
    return await _finalize_turn(
        session=session,
        msg=msg,
        outbound_messages=[*preface_messages, *build_response(session)],
    )


async def process_inbound_message(msg: InboundMessage) -> tuple[ChatSession, list[OutboundMessage]]:
    """Process one inbound user message through deterministic orchestration."""
    duplicate_result = await _handle_duplicate_replay(msg)
    if duplicate_result is not None:
        return duplicate_result

    session = await _load_or_restart_session(msg)

    session.last_inbound_at = msg.timestamp
    session.customer_service_window_expires_at = add_hours(msg.timestamp, 24)
    logger.info(
        "Inbound message | phone=%s | state=%s | type=%s",
        msg.phone_number,
        session.state.value,
        msg.message_type.value,
    )

    combined_text = _combined_user_text(msg)
    await _log_turn_safe(
        session=session,
        direction="inbound",
        actor="user",
        message_type=msg.message_type.value,
        body=combined_text or msg.text,
        payload=msg.raw_payload,
        provider_message_id=msg.provider_message_id,
    )

    ignore_input_this_turn = False
    if session.state == ChatState.GREETING:
        session.state = ChatState.COLLECTING_CUSTOMER_NAME
        ignore_input_this_turn = True

    if contains_emergency_phrase(combined_text):
        return await _escalate_now(
            session=session,
            msg=msg,
            reason="Emergency phrase detected",
            emergency=True,
            outbound=[OutboundMessage(kind=OutboundMessageKind.TEXT, body=EMERGENCY_SAFETY_TEXT)],
        )

    if detect_human_handoff(combined_text):
        session.intent = Intent.ESCALATE
        session.state = ChatState.ESCALATING
        await escalation_service.log_escalation(
            phone_number=msg.phone_number,
            reason="Human handoff requested",
            session=session,
        )
        outbound = build_response(session)
        return await _finalize_turn(session=session, msg=msg, outbound_messages=outbound)

    text_for_parsing = None if ignore_input_this_turn else normalize_text(combined_text)

    parsed_inputs = _build_parsed_inputs(
        session=session,
        msg=msg,
        text_for_parsing=text_for_parsing,
    )

    menu_path = await _handle_menu_paths(
        session=session,
        msg=msg,
        parsed_inputs=parsed_inputs,
    )
    if menu_path:
        return menu_path

    pre_llm_result = await _handle_pre_llm_validations(
        session=session,
        msg=msg,
        parsed_inputs=parsed_inputs,
        text_for_parsing=text_for_parsing,
    )
    if pre_llm_result:
        return pre_llm_result

    if _deterministic_inputs_insufficient(
        session=session,
        text_for_parsing=text_for_parsing,
        detected_intent=parsed_inputs["detected_intent"],
        parsed_yes_no=parsed_inputs["parsed_yes_no"],
        selected_slot=parsed_inputs["selected_slot"],
        slot_updates=parsed_inputs.get("slot_updates"),
    ) and should_use_llm(session, msg):
        llm_result = await extractor.extract(
            current_state=session.state,
            current_intent=session.intent,
            current_slots=session.slots,
            latest_user_message=text_for_parsing,
        )
        parsed_inputs = apply_llm_result_to_inputs(
            session=session,
            llm_result=llm_result,
            parsed_inputs=parsed_inputs,
        )

    if parsed_inputs.get("is_emergency"):
        return await _escalate_now(
            session=session,
            msg=msg,
            reason="Emergency flagged by structured extraction",
            emergency=True,
            outbound=[OutboundMessage(kind=OutboundMessageKind.TEXT, body=EMERGENCY_SAFETY_TEXT)],
        )

    slot_updates = parsed_inputs.get("slot_updates") or {}
    if slot_updates:
        _apply_slot_updates(session, slot_updates)

    if session.state == ChatState.OFFERING_SLOT and parsed_inputs.get("selected_slot") is None:
        preferred_navigation = await _apply_slot_preference_navigation(session=session, msg=msg)
        if preferred_navigation:
            return preferred_navigation

    prior_state = session.state
    session = apply_user_input(
        session=session,
        text=parsed_inputs.get("text"),
        selected_slot=parsed_inputs.get("selected_slot"),
        parsed_yes_no=parsed_inputs.get("parsed_yes_no"),
        detected_intent=parsed_inputs.get("detected_intent"),
    )

    booking_validation = await _validate_booking_reference_or_reprompt(
        session=session,
        msg=msg,
        prior_state=prior_state,
    )
    if booking_validation:
        return booking_validation

    if session.state == ChatState.OFFERING_SLOT and not session.available_slots:
        escalated = await _load_slots_or_escalate(session=session, msg=msg)
        if escalated:
            return escalated

    preface_messages: list[OutboundMessage] = []
    if session.state == ChatState.PRICING:
        preface_messages = build_response(session)
        session.state = ChatState.PRICING_FOLLOWUP

    closing_result = await _run_closing_actions(
        session=session,
        msg=msg,
        preface_messages=preface_messages,
    )
    if closing_result:
        return closing_result

    if prior_state == ChatState.WRAP_UP and parsed_inputs.get("parsed_yes_no") == "yes":
        session = session_service.clear_task_slots(session)
        session.state = ChatState.INTENT_DETECTION

    outbound_messages = [*preface_messages, *build_response(session)]
    return await _finalize_turn(session=session, msg=msg, outbound_messages=outbound_messages)
