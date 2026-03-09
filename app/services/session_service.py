"""Persistent session management backed by Supabase repositories."""

from __future__ import annotations

from app.domain.enums import ChatState
from app.domain.models import ChatSession, ChatSlots
from app.repositories import get_repository_registry
from app.repositories.serializers import hydrate_chat_session


def _new_session(phone_number: str, conversation_id: str) -> ChatSession:
    return ChatSession(
        phone_number=phone_number,
        state=ChatState.GREETING,
        slots=ChatSlots(),
        active=True,
        conversation_id=conversation_id,
    )


async def get_or_create_session(phone_number: str) -> ChatSession:
    """Return active session if present, otherwise start a new conversation/session."""
    repos = get_repository_registry()
    existing_row = await repos.sessions.get_by_phone_number(phone_number)
    if existing_row:
        existing_session = hydrate_chat_session(existing_row)
        if existing_session.active and existing_session.state not in {ChatState.ENDED}:
            return existing_session
        conversation = await repos.conversations.create_conversation(phone_number=phone_number)
        fresh_session = _new_session(
            phone_number=phone_number,
            conversation_id=str(conversation.get("id", "")),
        )
        upserted = await repos.sessions.upsert_session(fresh_session)
        return hydrate_chat_session(upserted)

    conversation = await repos.conversations.create_conversation(phone_number=phone_number)
    session = _new_session(
        phone_number=phone_number,
        conversation_id=str(conversation.get("id", "")),
    )
    upserted = await repos.sessions.upsert_session(session)
    return hydrate_chat_session(upserted)


async def get_existing_session(phone_number: str) -> ChatSession | None:
    """Return existing session snapshot without creating any new records."""
    repos = get_repository_registry()
    existing_row = await repos.sessions.get_by_phone_number(phone_number)
    if not existing_row:
        return None
    return hydrate_chat_session(existing_row)


async def save_session(session: ChatSession) -> ChatSession:
    """Persist the latest session snapshot and return hydrated model."""
    repos = get_repository_registry()
    upserted = await repos.sessions.upsert_session(session)
    return hydrate_chat_session(upserted)


def clear_task_slots(session: ChatSession) -> ChatSession:
    """Clear task-level fields while preserving identity fields."""
    customer_name = session.slots.customer_name
    city = session.slots.city

    session.slots = ChatSlots(
        customer_name=customer_name,
        city=city,
    )
    session.intent = None
    session.available_slots = []
    session.slot_offer_index = 0
    return session


async def end_session(session: ChatSession, status: str = "ended", outcome: str | None = None) -> None:
    """End conversation + deactivate the session row."""
    repos = get_repository_registry()
    session.active = False
    if session.conversation_id:
        await repos.conversations.end_conversation(
            conversation_id=session.conversation_id,
            status=status,
            outcome=outcome,
        )
    await repos.sessions.upsert_session(session)
