"""Scripted outbound response construction by chat state."""

from __future__ import annotations

from datetime import datetime

from app.domain.enums import ChatState, Intent, OutboundMessageKind
from app.domain.models import ButtonOption, ChatSession, OutboundMessage
from app.domain.policies import AFTER_HOURS_SURCHARGE_RANGE, STANDARD_DIAGNOSTIC_RANGE
from app.orchestration.menu import (
    OTHER_MENU_BUTTONS,
    OTHER_MENU_CONTEXT,
    PRIMARY_MENU_BUTTONS,
    normalize_menu_context,
)
from app.utils.dates import parse_date_safe

INVALID_BOOKING_REFERENCE_TEXT = (
    "I couldnt find that booking reference. Please double-check it and send it again, like bk_abc123."
)
STALE_SLOT_TEXT = "That option is no longer available. Here are the latest appointment options."
SLOT_CONFLICT_TEXT = "Im sorry, that time was just taken. Here are the latest available appointments."
MAX_SLOT_OPTIONS_IN_TEXT = 3
MAX_SLOT_TEXT_BODY_LENGTH = 1400


def _yes_no_buttons() -> list[ButtonOption]:
    return [
        ButtonOption(id="yes", title="Yes"),
        ButtonOption(id="no", title="No"),
    ]


def _format_slot_summary(session: ChatSession) -> str:
    if not session.slots.preferred_date or not session.slots.preferred_start_time or not session.slots.preferred_end_time:
        return "your selected appointment"
    return (
        f"{session.slots.preferred_date} "
        f"{session.slots.preferred_start_time}\u2013{session.slots.preferred_end_time}"
    )


def build_invalid_booking_reference_prompt() -> OutboundMessage:
    return OutboundMessage(kind=OutboundMessageKind.TEXT, body=INVALID_BOOKING_REFERENCE_TEXT)


def build_stale_slot_prompt() -> OutboundMessage:
    return OutboundMessage(kind=OutboundMessageKind.TEXT, body=STALE_SLOT_TEXT)


def build_slot_conflict_prompt() -> OutboundMessage:
    return OutboundMessage(kind=OutboundMessageKind.TEXT, body=SLOT_CONFLICT_TEXT)


def _build_intent_menu(session: ChatSession) -> OutboundMessage:
    menu_context = normalize_menu_context(session.slots.menu_context)
    if menu_context == OTHER_MENU_CONTEXT:
        return OutboundMessage(
            kind=OutboundMessageKind.BUTTONS,
            body="Here are more options. You can also type agent any time.",
            button_text="Choose an option",
            buttons=OTHER_MENU_BUTTONS,
        )
    return OutboundMessage(
        kind=OutboundMessageKind.BUTTONS,
        body="How can I help you today?",
        button_text="Choose an option",
        buttons=PRIMARY_MENU_BUTTONS,
    )


def _format_date_for_display(raw_date: str) -> str:
    parsed = parse_date_safe(raw_date)
    if parsed is None:
        return raw_date
    return parsed.strftime("%a, %b %d").replace(" 0", " ")


def _format_time_for_display(raw_time: str) -> str:
    try:
        parsed = datetime.strptime(raw_time, "%H:%M")
    except ValueError:
        return raw_time
    return parsed.strftime("%I:%M %p").lstrip("0")


def _build_slot_offer_body(session: ChatSession) -> str:
    lines = ["Here are the next available appointments:", ""]
    option_count = 0
    if not session.available_slots:
        lines.extend(["", "Reply with the number of the slot you want."])
        return "\n".join(lines)

    max_start = max(0, len(session.available_slots) - MAX_SLOT_OPTIONS_IN_TEXT)
    start_index = min(max(0, session.slot_offer_index), max_start)
    end_index = start_index + MAX_SLOT_OPTIONS_IN_TEXT

    for index, slot in enumerate(session.available_slots[start_index:end_index], start=1):
        if option_count >= MAX_SLOT_OPTIONS_IN_TEXT:
            break

        line = (
            f"{index}. {_format_date_for_display(slot.date)} "
            f"{_format_time_for_display(slot.start_time)} to {_format_time_for_display(slot.end_time)} "
            f"({slot.pricing_tier.value.title()})"
        )
        prospective = "\n".join([*lines, line])
        if len(prospective) > MAX_SLOT_TEXT_BODY_LENGTH and option_count > 0:
            break

        lines.append(line)
        option_count += 1

    lines.extend(["", "Reply with the number of the slot you want. You can also type next or back."])
    return "\n".join(lines)


def build_response(session: ChatSession) -> list[OutboundMessage]:
    """Build scripted outbound messages for the current state."""
    state = session.state

    if state in (ChatState.GREETING, ChatState.COLLECTING_CUSTOMER_NAME):
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body=(
                    "Hi, thanks for contacting our HVAC team. I can help with bookings, "
                    "rescheduling, cancellations, pricing, and urgent issues. "
                    "Could I get your name please?"
                ),
            )
        ]

    if state == ChatState.COLLECTING_CITY:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="And what city are you located in?",
            )
        ]

    if state == ChatState.INTENT_DETECTION:
        return [_build_intent_menu(session)]

    if state == ChatState.COLLECTING_BOOKING_REF:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="Please send your booking reference number, like bk_abc123.",
            )
        ]

    if state == ChatState.COLLECTING_ISSUE_DESCRIPTION:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="Please briefly describe the HVAC issue.",
            )
        ]

    if state == ChatState.OFFERING_SLOT:
        if not session.available_slots:
            return [
                OutboundMessage(
                    kind=OutboundMessageKind.TEXT,
                    body="Sorry, I do not have any available appointments to show right now.",
                )
            ]

        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body=_build_slot_offer_body(session),
            )
        ]

    if state == ChatState.AFTER_HOURS_DISCLOSURE:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body=(
                    "This appointment is outside standard hours. "
                    f"An additional {AFTER_HOURS_SURCHARGE_RANGE} surcharge applies "
                    f"on top of the standard diagnostic fee. "
                    "Would you like to continue?"
                ),
            )
        ]

    if state == ChatState.CONFIRMING_BOOKING:
        if session.intent == Intent.CANCEL:
            body = (
                "Please confirm cancellation for booking reference "
                f"{session.slots.booking_id or 'your booking'}. Reply yes or no."
            )
        elif session.intent == Intent.RESCHEDULE:
            body = (
                "Please confirm rescheduling "
                f"{session.slots.booking_id or 'your booking'} to "
                f"{_format_slot_summary(session)}. Reply yes or no."
            )
        else:
            body = (
                "Please confirm your new booking for "
                f"{_format_slot_summary(session)}. Reply yes or no."
            )

        return [
            OutboundMessage(
                kind=OutboundMessageKind.BUTTONS,
                body=body,
                button_text="Please confirm",
                buttons=_yes_no_buttons(),
            )
        ]

    if state == ChatState.CLOSING:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="Thanks. Finalizing your request now.",
            )
        ]

    if state == ChatState.PRICING:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body=(
                    f"Our standard diagnostic fee is {STANDARD_DIAGNOSTIC_RANGE}. "
                    f"After-hours appointments carry an additional "
                    f"{AFTER_HOURS_SURCHARGE_RANGE} surcharge. "
                    "Would you like to schedule a service call?"
                ),
            )
        ]

    if state == ChatState.PRICING_FOLLOWUP:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.BUTTONS,
                body="Would you like to proceed with scheduling?",
                button_text="Choose yes or no",
                buttons=_yes_no_buttons(),
            )
        ]

    if state == ChatState.WRAP_UP:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="Is there anything else I can help you with today?",
            )
        ]

    if state == ChatState.ESCALATING:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="I'm escalating this conversation to a team member for follow-up.",
            )
        ]

    if state == ChatState.OUT_OF_AREA:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body=(
                    "Thanks for reaching out. We currently serve the Greater Toronto Area only, "
                    "so we're unable to book service for your location."
                ),
            )
        ]

    if state == ChatState.ENDED:
        return [
            OutboundMessage(
                kind=OutboundMessageKind.TEXT,
                body="Thank you for contacting us.",
            )
        ]

    return [
        OutboundMessage(
            kind=OutboundMessageKind.TEXT,
            body="Thanks for your message.",
        )
    ]
