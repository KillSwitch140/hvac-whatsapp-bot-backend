"""Test doubles for repository-backed services."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
from uuid import uuid4

from app.repositories import RepositoryRegistry
from app.repositories.serializers import serialize_chat_session
from app.utils.dates import utc_now


class FakeSessionsRepo:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    async def get_by_phone_number(self, phone_number: str) -> dict[str, Any] | None:
        row = self.rows.get(phone_number)
        return deepcopy(row) if row else None

    async def upsert_session(self, session: Any) -> dict[str, Any]:
        row = serialize_chat_session(session)
        self.rows[session.phone_number] = deepcopy(row)
        return deepcopy(row)

    async def delete_by_phone_number(self, phone_number: str) -> None:
        self.rows.pop(phone_number, None)


class FakeConversationsRepo:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self._counter = 0

    async def create_conversation(
        self,
        phone_number: str,
        channel: str = "whatsapp",
        provider: str = "twilio",
    ) -> dict[str, Any]:
        self._counter += 1
        conversation_id = f"conv_{self._counter}"
        row = {
            "id": conversation_id,
            "channel": channel,
            "phone_number": phone_number,
            "provider": provider,
            "status": "active",
            "outcome": None,
            "started_at": utc_now().isoformat(),
            "ended_at": None,
        }
        self.rows[conversation_id] = deepcopy(row)
        return deepcopy(row)

    async def end_conversation(self, conversation_id: str, status: str, outcome: str | None = None) -> dict[str, Any]:
        row = self.rows.setdefault(conversation_id, {"id": conversation_id})
        row["status"] = status
        row["outcome"] = outcome
        row["ended_at"] = utc_now().isoformat()
        return deepcopy(row)

    async def get_by_id(self, conversation_id: str) -> dict[str, Any] | None:
        row = self.rows.get(conversation_id)
        return deepcopy(row) if row else None


class FakeTurnsRepo:
    def __init__(self) -> None:
        self.turns: list[dict[str, Any]] = []

    async def create_turn(
        self,
        *,
        conversation_id: str,
        direction: str,
        actor: str,
        message_type: str,
        body: str | None,
        payload: dict[str, Any] | None = None,
        provider_message_id: str | None = None,
    ) -> dict[str, Any]:
        row = {
            "id": f"turn_{len(self.turns) + 1}",
            "conversation_id": conversation_id,
            "direction": direction,
            "actor": actor,
            "message_type": message_type,
            "body": body,
            "payload": payload or {},
            "provider_message_id": provider_message_id,
        }
        self.turns.append(deepcopy(row))
        return deepcopy(row)


class FakeBookingsRepo:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.query_dates: list[str] = []

    async def get_booking_by_reference(self, booking_id: str) -> dict[str, Any] | None:
        row = self.rows.get(booking_id)
        return deepcopy(row) if row else None

    async def get_bookings_for_date(self, date: str) -> list[dict[str, Any]]:
        self.query_dates.append(date)
        return [deepcopy(row) for row in self.rows.values() if row.get("preferred_date") == date]

    async def create_booking(self, payload: dict[str, Any]) -> dict[str, Any]:
        booking_id = str(payload.get("booking_id") or f"bk_{uuid4().hex[:10]}")
        row = deepcopy(payload)
        row["booking_id"] = booking_id
        self.rows[booking_id] = row
        return deepcopy(row)

    async def update_booking(self, booking_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if booking_id not in self.rows:
            raise KeyError("booking not found")
        self.rows[booking_id].update(payload)
        return deepcopy(self.rows[booking_id])

    async def cancel_booking(self, booking_id: str) -> dict[str, Any]:
        return await self.update_booking(
            booking_id,
            {
                "status": "cancelled",
                "active": False,
            },
        )


class FakeEscalationsRepo:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def create_escalation(self, payload: dict[str, Any]) -> dict[str, Any]:
        row = {"id": f"esc_{len(self.rows) + 1}", **deepcopy(payload)}
        self.rows.append(row)
        return deepcopy(row)


class FakeCustomersRepo:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    async def upsert_customer(self, phone_number: str, customer_name: str | None, city: str | None) -> dict[str, Any]:
        row = {
            "phone_number": phone_number,
            "customer_name": customer_name,
            "city": city,
        }
        self.rows[phone_number] = deepcopy(row)
        return deepcopy(row)


class FakeIdempotencyRepo:
    def __init__(self) -> None:
        self.seen: dict[tuple[str, str], str] = {}

    async def is_processed(self, provider: str, provider_message_id: str) -> bool:
        return (provider, provider_message_id) in self.seen

    async def mark_processed(self, provider: str, provider_message_id: str, phone_number: str) -> dict[str, Any]:
        self.seen[(provider, provider_message_id)] = phone_number
        return {
            "provider": provider,
            "provider_message_id": provider_message_id,
            "phone_number": phone_number,
        }


def build_fake_repository_registry() -> RepositoryRegistry:
    return RepositoryRegistry(
        sessions=FakeSessionsRepo(),
        conversations=FakeConversationsRepo(),
        turns=FakeTurnsRepo(),
        bookings=FakeBookingsRepo(),
        escalations=FakeEscalationsRepo(),
        customers=FakeCustomersRepo(),
        idempotency=FakeIdempotencyRepo(),
    )
