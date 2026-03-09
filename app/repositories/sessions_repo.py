"""Supabase repository for persisted chat sessions."""

from __future__ import annotations

from typing import Any

from app.domain.models import ChatSession
from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError
from app.repositories.serializers import serialize_chat_session


class SessionsRepo(SupabaseRepositoryBase):
    TABLE_NAME = "chat_sessions"

    async def get_by_phone_number(self, phone_number: str) -> dict[str, Any] | None:
        rows = await self._get(
            self.TABLE_NAME,
            params={
                "select": "*",
                "phone_number": f"eq.{phone_number}",
                "limit": 1,
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        row = rows[0]
        return row if isinstance(row, dict) else None

    async def upsert_session(self, session: ChatSession) -> dict[str, Any]:
        payload = serialize_chat_session(session)
        result = await self._post(
            self.TABLE_NAME,
            payload=payload,
            params={"on_conflict": "phone_number"},
            prefer="resolution=merge-duplicates,return=representation",
        )

        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result

        raise SupabaseRepositoryError("Invalid upsert response for chat_sessions.", table=self.TABLE_NAME, method="POST")

    async def delete_by_phone_number(self, phone_number: str) -> None:
        await self._delete(
            self.TABLE_NAME,
            params={
                "phone_number": f"eq.{phone_number}",
            },
        )
