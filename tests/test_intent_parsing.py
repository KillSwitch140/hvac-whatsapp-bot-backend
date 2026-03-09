"""Tests for deterministic text parsing helpers."""

from datetime import date

from app.domain.enums import Intent
from app.orchestration.handlers import (
    detect_human_handoff,
    parse_intent_from_text,
    parse_requested_date,
    parse_requested_time_of_day,
    parse_slot_navigation_command,
    parse_yes_no,
)


def test_parse_intent_booking_phrase() -> None:
    assert parse_intent_from_text("I want to book an HVAC appointment") == Intent.NEW_BOOKING


def test_parse_intent_reschedule_phrase() -> None:
    assert parse_intent_from_text("Can you reschedule my appointment?") == Intent.RESCHEDULE


def test_parse_intent_cancel_phrase() -> None:
    assert parse_intent_from_text("Please cancel my booking") == Intent.CANCEL


def test_parse_intent_pricing_phrase() -> None:
    assert parse_intent_from_text("What is your service pricing?") == Intent.PRICING


def test_detect_human_handoff_phrase() -> None:
    assert detect_human_handoff("I want to talk to a real person") is True


def test_parse_yes_no_positive_variants() -> None:
    assert parse_yes_no("yes") == "yes"
    assert parse_yes_no("okay") == "yes"
    assert parse_yes_no("proceed") == "yes"
    assert parse_yes_no("confirm") == "yes"


def test_parse_yes_no_negative_variants() -> None:
    assert parse_yes_no("no") == "no"
    assert parse_yes_no("nope") == "no"
    assert parse_yes_no("cancel") == "no"
    assert parse_yes_no("stop") == "no"


def test_parse_requested_date_from_month_day_phrase() -> None:
    today = date.today()
    expected_year = today.year if (today.month, today.day) <= (3, 13) else today.year + 1
    assert parse_requested_date("anything on March 13th") == f"{expected_year}-03-13"


def test_parse_requested_time_of_day_evening_phrase() -> None:
    assert parse_requested_time_of_day("in the evening please").value == "EVENING"


def test_parse_slot_navigation_command_next() -> None:
    assert parse_slot_navigation_command("show me more options") == "next"


def test_parse_requested_time_of_day_from_explicit_4pm() -> None:
    assert parse_requested_time_of_day("earlier slot at 4pm").value == "EVENING"
