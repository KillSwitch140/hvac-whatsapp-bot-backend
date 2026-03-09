"""Supabase repository for high-level conversations."""

from __future__ import annotations

from typing import Any

from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError
from app.utils.dates import utc_now


class ConversationsRepo(SupabaseRepositoryBase):
    TABLE_NAME = "conversations"

    async def create_conversation(
        self,
        phone_number: str,
        channel: str = "whatsapp",
        provider: str = "twilio",
    ) -> dict[str, Any]:
        result = await self._post(
            self.TABLE_NAME,
            payload={
                "channel": channel,
                "phone_number": phone_number,
                "provider": provider,
                "status": "active",
                "started_at": utc_now().isoformat(),
            },
        )

        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Invalid create response for conversations.", table=self.TABLE_NAME, method="POST")

    async def end_conversation(self, conversation_id: str, status: str, outcome: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": status,
            "outcome": outcome,
            "ended_at": utc_now().isoformat(),
        }
        result = await self._patch(
            self.TABLE_NAME,
            payload=payload,
            params={"id": f"eq.{conversation_id}"},
        )

        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Conversation not found for end_conversation.", table=self.TABLE_NAME, method="PATCH")

    async def get_by_id(self, conversation_id: str) -> dict[str, Any] | None:
        rows = await self._get(
            self.TABLE_NAME,
            params={
                "select": "*",
                "id": f"eq.{conversation_id}",
                "limit": 1,
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        row = rows[0]
        return row if isinstance(row, dict) else None
