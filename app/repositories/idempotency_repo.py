"""Supabase repository for processed inbound idempotency keys."""

from __future__ import annotations

from typing import Any

from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError


class IdempotencyRepo(SupabaseRepositoryBase):
    TABLE_NAME = "processed_messages"

    async def is_processed(self, provider: str, provider_message_id: str) -> bool:
        rows = await self._get(
            self.TABLE_NAME,
            params={
                "select": "provider,provider_message_id",
                "provider": f"eq.{provider}",
                "provider_message_id": f"eq.{provider_message_id}",
                "limit": 1,
            },
        )
        return bool(isinstance(rows, list) and rows)

    async def mark_processed(self, provider: str, provider_message_id: str, phone_number: str) -> dict[str, Any]:
        result = await self._post(
            self.TABLE_NAME,
            payload={
                "provider": provider,
                "provider_message_id": provider_message_id,
                "phone_number": phone_number,
            },
            params={"on_conflict": "provider,provider_message_id"},
            prefer="resolution=merge-duplicates,return=representation",
        )
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError(
            "Invalid upsert response for processed_messages.",
            table=self.TABLE_NAME,
            method="POST",
        )
