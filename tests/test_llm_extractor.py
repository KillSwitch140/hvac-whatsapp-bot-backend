"""Tests for OpenAI extractor fallback behavior."""

import asyncio

from app.domain.enums import ChatState
from app.domain.models import ChatSlots
from app.llm.extractor import OpenAIExtractor


def test_extractor_returns_empty_when_not_configured() -> None:
    extractor = OpenAIExtractor(api_key="", model="gpt-4o-mini")

    result = asyncio.run(
        extractor.extract(
            current_state=ChatState.INTENT_DETECTION,
            current_intent=None,
            current_slots=ChatSlots(),
            latest_user_message="I need AC service",
        )
    )

    assert result.intent is None
    assert result.customer_name is None
    assert result.city is None
    assert result.booking_id is None
    assert result.issue_description is None
    assert result.requested_date is None
    assert result.requested_time_of_day is None
    assert result.yes_no is None
    assert result.is_emergency is False
