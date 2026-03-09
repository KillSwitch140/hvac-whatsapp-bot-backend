"""Tests for scripted response builder safeguards."""

from app.domain.enums import ChatState, PricingTier
from app.domain.models import ChatSession, ChatSlots, SlotOption
from app.orchestration.response_builder import build_response


def test_offering_slot_message_is_capped_to_safe_length() -> None:
    session = ChatSession(
        phone_number="+14165558000",
        state=ChatState.OFFERING_SLOT,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        available_slots=[
            SlotOption(
                date=f"2026-03-{(index % 28) + 1:02d}",
                start_time="09:00",
                end_time="11:00",
                pricing_tier=PricingTier.STANDARD,
            )
            for index in range(40)
        ],
    )

    outbound = build_response(session)
    assert len(outbound) == 1
    assert len(outbound[0].body) < 1600
    option_lines = [line for line in outbound[0].body.splitlines() if line[:1].isdigit()]
    assert len(option_lines) == 3
    assert "Reply with the number of the slot you want." in outbound[0].body


def test_offering_slot_message_uses_readable_date_time_format() -> None:
    session = ChatSession(
        phone_number="+14165558001",
        state=ChatState.OFFERING_SLOT,
        slots=ChatSlots(customer_name="Alex", city="Toronto"),
        available_slots=[
            SlotOption(
                date="2026-03-10",
                start_time="08:00",
                end_time="10:00",
                pricing_tier=PricingTier.STANDARD,
            )
        ],
    )

    outbound = build_response(session)
    body = outbound[0].body
    assert "Mar 10" in body
    assert "8:00 AM to 10:00 AM" in body
    assert "(Standard)" in body
