"""Supabase repository for conversation turns."""

from __future__ import annotations

from typing import Any

from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError


class TurnsRepo(SupabaseRepositoryBase):
    TABLE_NAME = "conversation_turns"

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
        turn_payload: dict[str, Any] = {
            "conversation_id": conversation_id,
            "direction": direction,
            "actor": actor,
            "message_type": message_type,
            "body": body,
            "payload": payload or {},
            "provider_message_id": provider_message_id,
        }
        result = await self._post(self.TABLE_NAME, payload=turn_payload)
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Invalid create response for conversation_turns.", table=self.TABLE_NAME, method="POST")
