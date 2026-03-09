"""Shared Supabase REST repository helpers."""

from __future__ import annotations

from typing import Any, Mapping

import httpx

from app.config import settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


class SupabaseRepositoryError(RuntimeError):
    """Raised when a Supabase REST call fails."""

    def __init__(
        self,
        message: str,
        *,
        table: str | None = None,
        method: str | None = None,
        status_code: int | None = None,
        code: str | None = None,
        details: str | None = None,
        hint: str | None = None,
        response_text: str | None = None,
    ) -> None:
        super().__init__(message)
        self.table = table
        self.method = method
        self.status_code = status_code
        self.code = code
        self.details = details
        self.hint = hint
        self.response_text = response_text

    @property
    def is_conflict(self) -> bool:
        details_blob = f"{self.details or ''} {self.response_text or ''}".casefold()
        return bool(
            self.status_code == 409
            or self.code in {"23505"}
            or "duplicate key" in details_blob
            or "conflict" in details_blob
        )

    @classmethod
    def from_response(cls, *, table: str, method: str, response: httpx.Response) -> "SupabaseRepositoryError":
        code: str | None = None
        details: str | None = None
        hint: str | None = None
        message = f"Supabase {method.upper()} {table} failed with status {response.status_code}."

        payload: Any
        try:
            payload = response.json()
        except ValueError:
            payload = None

        if isinstance(payload, dict):
            code_value = payload.get("code")
            details_value = payload.get("details")
            hint_value = payload.get("hint")
            message_value = payload.get("message")

            code = str(code_value) if code_value is not None else None
            details = str(details_value) if details_value is not None else None
            hint = str(hint_value) if hint_value is not None else None
            if message_value:
                message = (
                    f"Supabase {method.upper()} {table} failed with status {response.status_code}: "
                    f"{message_value}"
                )

        return cls(
            message,
            table=table,
            method=method,
            status_code=response.status_code,
            code=code,
            details=details,
            hint=hint,
            response_text=response.text,
        )


class SupabaseRepositoryBase:
    """Reusable async helper for Supabase PostgREST calls."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    @property
    def _rest_url(self) -> str:
        if not settings.is_supabase_configured:
            raise SupabaseRepositoryError(
                "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."
            )
        return settings.supabase_rest_url

    def _table_url(self, table: str) -> str:
        return f"{self._rest_url}/{table}"

    def _build_headers(self, *, prefer: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Profile": settings.supabase_schema,
            "Content-Profile": settings.supabase_schema,
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    @staticmethod
    def _normalize_params(params: Mapping[str, Any] | None) -> dict[str, str] | None:
        if not params:
            return None

        normalized: dict[str, str] = {}
        for key, value in params.items():
            if value is None:
                continue
            if isinstance(value, bool):
                normalized[key] = "true" if value else "false"
            else:
                normalized[key] = str(value)
        return normalized or None

    async def _request(
        self,
        *,
        method: str,
        table: str,
        params: Mapping[str, Any] | None = None,
        payload: Any = None,
        prefer: str | None = None,
    ) -> Any:
        headers = self._build_headers(prefer=prefer)

        try:
            response = await self.client.request(
                method=method,
                url=self._table_url(table),
                headers=headers,
                params=self._normalize_params(params),
                json=payload,
            )
        except httpx.RequestError as exc:
            logger.warning(
                "Supabase request error | method=%s | table=%s | error=%s",
                method.upper(),
                table,
                exc,
            )
            raise SupabaseRepositoryError(
                f"Supabase {method.upper()} {table} request failed: {exc}",
                table=table,
                method=method,
            ) from exc

        if not response.is_success:
            logger.warning(
                "Supabase non-2xx response | method=%s | table=%s | status=%s",
                method.upper(),
                table,
                response.status_code,
            )
            raise SupabaseRepositoryError.from_response(table=table, method=method, response=response)

        if response.status_code == 204 or not response.content:
            return None

        try:
            return response.json()
        except ValueError:
            return response.text

    async def _get(self, table: str, *, params: Mapping[str, Any] | None = None) -> Any:
        return await self._request(method="GET", table=table, params=params)

    async def _post(
        self,
        table: str,
        *,
        payload: Any,
        params: Mapping[str, Any] | None = None,
        prefer: str | None = "return=representation",
    ) -> Any:
        return await self._request(
            method="POST",
            table=table,
            params=params,
            payload=payload,
            prefer=prefer,
        )

    async def _patch(
        self,
        table: str,
        *,
        payload: Any,
        params: Mapping[str, Any] | None = None,
        prefer: str | None = "return=representation",
    ) -> Any:
        return await self._request(
            method="PATCH",
            table=table,
            params=params,
            payload=payload,
            prefer=prefer,
        )

    async def _delete(
        self,
        table: str,
        *,
        params: Mapping[str, Any] | None = None,
        prefer: str | None = None,
    ) -> Any:
        return await self._request(
            method="DELETE",
            table=table,
            params=params,
            prefer=prefer,
        )
