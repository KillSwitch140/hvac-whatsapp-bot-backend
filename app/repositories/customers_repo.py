"""Supabase repository for customers."""

from __future__ import annotations

from typing import Any

from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError


class CustomersRepo(SupabaseRepositoryBase):
    TABLE_NAME = "customers"

    async def upsert_customer(self, phone_number: str, customer_name: str | None, city: str | None) -> dict[str, Any]:
        result = await self._post(
            self.TABLE_NAME,
            payload={
                "phone_number": phone_number,
                "customer_name": customer_name,
                "city": city,
            },
            params={"on_conflict": "phone_number"},
            prefer="resolution=merge-duplicates,return=representation",
        )
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Invalid upsert response for customers.", table=self.TABLE_NAME, method="POST")
