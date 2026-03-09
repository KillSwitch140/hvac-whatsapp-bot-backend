"""Supabase repository for escalations."""

from __future__ import annotations

from typing import Any

from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError


class EscalationsRepo(SupabaseRepositoryBase):
    TABLE_NAME = "escalations"

    async def create_escalation(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = await self._post(self.TABLE_NAME, payload=payload)
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Invalid create response for escalations.", table=self.TABLE_NAME, method="POST")
