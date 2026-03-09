"""Pydantic domain models for chatbot state and message contracts."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.enums import ChatState, Intent, MessageType, OutboundMessageKind, PricingTier, TimeOfDay


class ButtonOption(BaseModel):
    id: str
    title: str


class ListRow(BaseModel):
    id: str
    title: str
    description: str | None = None


class ListSection(BaseModel):
    title: str
    rows: list[ListRow]


class InboundMessage(BaseModel):
    provider: str
    provider_message_id: str
    phone_number: str
    profile_name: str | None = None
    timestamp: datetime
    message_type: MessageType
    text: str | None = None
    button_id: str | None = None
    button_title: str | None = None
    list_row_id: str | None = None
    list_row_title: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class SlotOption(BaseModel):
    date: str
    start_time: str
    end_time: str
    pricing_tier: PricingTier

    def label(self) -> str:
        return f"{self.date} {self.start_time}\u2013{self.end_time} ({self.pricing_tier.value.lower()})"


class ChatSlots(BaseModel):
    customer_name: str | None = None
    city: str | None = None
    menu_context: str = "primary"
    booking_id: str | None = None
    issue_description: str | None = None
    requested_date: str | None = None
    requested_time_of_day: TimeOfDay | None = None
    preferred_date: str | None = None
    preferred_start_time: str | None = None
    preferred_end_time: str | None = None
    pricing_tier: PricingTier | None = None
    confirmed: bool = False
    after_hours_accepted: bool | None = None
    more_help: bool | None = None


class ChatSession(BaseModel):
    phone_number: str
    state: ChatState
    intent: Intent | None = None
    slots: ChatSlots
    available_slots: list[SlotOption] = Field(default_factory=list)
    slot_offer_index: int = 0
    is_emergency: bool = False
    last_inbound_at: datetime | None = None
    customer_service_window_expires_at: datetime | None = None
    active: bool = True
    conversation_id: str | None = None


class LLMTurnResult(BaseModel):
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


class OutboundMessage(BaseModel):
    kind: OutboundMessageKind
    body: str
    buttons: list[ButtonOption] = Field(default_factory=list)
    button_text: str | None = None
    sections: list[ListSection] = Field(default_factory=list)
    template_name: str | None = None
    template_variables: dict[str, Any] = Field(default_factory=dict)


class BookingActionResult(BaseModel):
    success: bool = False
    conflict: bool = False
    invalid_reference: bool = False
    escalate: bool = False
    message: str = ""


class SimulationRequest(BaseModel):
    phone_number: str
    message_type: MessageType = MessageType.TEXT
    text: str | None = None
    button_id: str | None = None
    list_row_id: str | None = None


class SimulationResponse(BaseModel):
    session: ChatSession
    outbound_messages: list[OutboundMessage]
