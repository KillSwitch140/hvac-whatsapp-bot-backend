"""Lightweight serializers between Pydantic models and DB payloads."""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping

from app.domain.enums import ChatState
from app.domain.models import ChatSession


def enum_to_value(value: Any) -> Any:
    """Convert enum values to plain strings for JSON payloads."""
    if isinstance(value, Enum):
        return value.value
    return value


def serialize_chat_session(session: ChatSession) -> dict[str, Any]:
    """Serialize ChatSession into a row payload for `chat_sessions`."""
    session_json = session.model_dump(mode="json")
    return {
        "phone_number": session.phone_number,
        "state": session.state.value,
        "intent": session.intent.value if session.intent else None,
        "slots": session_json.get("slots") or {},
        "available_slots": session_json.get("available_slots") or [],
        "slot_offer_index": session.slot_offer_index,
        "is_emergency": session.is_emergency,
        "last_inbound_at": session_json.get("last_inbound_at"),
        "customer_service_window_expires_at": session_json.get("customer_service_window_expires_at"),
        "active": session.active,
        "conversation_id": session.conversation_id,
    }


def hydrate_chat_session(row: Mapping[str, Any]) -> ChatSession:
    """Hydrate ChatSession from a `chat_sessions` DB row."""
    slots_payload = row.get("slots") or {}
    if not isinstance(slots_payload, Mapping):
        slots_payload = {}

    available_slots_payload = row.get("available_slots") or []
    if not isinstance(available_slots_payload, list):
        available_slots_payload = []

    payload = {
        "phone_number": row.get("phone_number", ""),
        "state": row.get("state", ChatState.GREETING.value),
        "intent": row.get("intent"),
        "slots": dict(slots_payload),
        "available_slots": available_slots_payload,
        "slot_offer_index": int(row.get("slot_offer_index") or 0),
        "is_emergency": bool(row.get("is_emergency", False)),
        "last_inbound_at": row.get("last_inbound_at"),
        "customer_service_window_expires_at": row.get("customer_service_window_expires_at"),
        "active": bool(row.get("active", True)),
        "conversation_id": row.get("conversation_id"),
    }
    return ChatSession.model_validate(payload)
