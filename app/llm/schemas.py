"""Schemas for structured LLM extraction output."""

from __future__ import annotations

from pydantic import BaseModel

from app.domain.enums import Intent, TimeOfDay
from app.domain.models import LLMTurnResult


class LLMExtractionSchema(BaseModel):
    """Structured extraction contract returned by the model."""

    intent: Intent | None = None
    customer_name: str | None = None
    city: str | None = None
    booking_id: str | None = None
    issue_description: str | None = None
    requested_date: str | None = None
    requested_time_of_day: TimeOfDay | None = None
    yes_no: str | None = None
    is_emergency: bool = False
    confidence: float = 0.0

    def to_turn_result(self) -> LLMTurnResult:
        return LLMTurnResult(
            intent=self.intent,
            customer_name=self.customer_name,
            city=self.city,
            booking_id=self.booking_id,
            issue_description=self.issue_description,
            requested_date=self.requested_date,
            requested_time_of_day=self.requested_time_of_day,
            yes_no=self.yes_no,
            is_emergency=self.is_emergency,
            confidence=self.confidence,
        )


def empty_turn_result() -> LLMTurnResult:
    """Return a safe empty extraction result."""
    return LLMTurnResult()
