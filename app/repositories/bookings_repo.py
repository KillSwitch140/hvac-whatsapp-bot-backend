"""Supabase repository for booking persistence."""

from __future__ import annotations

from typing import Any

from app.repositories.base import SupabaseRepositoryBase, SupabaseRepositoryError
from app.utils.dates import utc_now


class BookingsRepo(SupabaseRepositoryBase):
    TABLE_NAME = "bookings"

    async def get_booking_by_reference(self, booking_id: str) -> dict[str, Any] | None:
        rows = await self._get(
            self.TABLE_NAME,
            params={
                "select": "*",
                "booking_id": f"eq.{booking_id}",
                "limit": 1,
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        row = rows[0]
        return row if isinstance(row, dict) else None

    async def get_bookings_for_date(self, date: str) -> list[dict[str, Any]]:
        rows = await self._get(
            self.TABLE_NAME,
            params={
                "select": "*",
                "preferred_date": f"eq.{date}",
                "order": "preferred_start_time.asc",
            },
        )
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict)]

    async def create_booking(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = await self._post(self.TABLE_NAME, payload=payload)
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Invalid create response for bookings.", table=self.TABLE_NAME, method="POST")

    async def update_booking(self, booking_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        result = await self._patch(
            self.TABLE_NAME,
            payload=payload,
            params={"booking_id": f"eq.{booking_id}"},
        )
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseRepositoryError("Booking not found for update.", table=self.TABLE_NAME, method="PATCH")

    async def cancel_booking(self, booking_id: str) -> dict[str, Any]:
        return await self.update_booking(
            booking_id=booking_id,
            payload={
                "status": "cancelled",
                "cancelled_at": utc_now().isoformat(),
                "active": False,
            },
        )
