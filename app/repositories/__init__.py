"""Repository registry and Supabase repository exports."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.repositories.base import SupabaseRepositoryError
from app.repositories.bookings_repo import BookingsRepo
from app.repositories.conversations_repo import ConversationsRepo
from app.repositories.customers_repo import CustomersRepo
from app.repositories.escalations_repo import EscalationsRepo
from app.repositories.idempotency_repo import IdempotencyRepo
from app.repositories.sessions_repo import SessionsRepo
from app.repositories.turns_repo import TurnsRepo


@dataclass(slots=True)
class RepositoryRegistry:
    sessions: SessionsRepo
    conversations: ConversationsRepo
    turns: TurnsRepo
    bookings: BookingsRepo
    escalations: EscalationsRepo
    customers: CustomersRepo
    idempotency: IdempotencyRepo


_registry: RepositoryRegistry | None = None


def initialize_repositories(client: httpx.AsyncClient) -> RepositoryRegistry:
    """Initialize and store repositories backed by a shared async client."""
    global _registry
    _registry = RepositoryRegistry(
        sessions=SessionsRepo(client),
        conversations=ConversationsRepo(client),
        turns=TurnsRepo(client),
        bookings=BookingsRepo(client),
        escalations=EscalationsRepo(client),
        customers=CustomersRepo(client),
        idempotency=IdempotencyRepo(client),
    )
    return _registry


def set_repository_registry(registry: RepositoryRegistry | None) -> None:
    """Set repository registry explicitly (mainly for startup/shutdown/tests)."""
    global _registry
    _registry = registry


def get_repository_registry() -> RepositoryRegistry:
    """Return initialized repositories or raise a readable runtime error."""
    if _registry is None:
        raise RuntimeError(
            "Supabase repositories are not initialized. "
            "Ensure SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are configured and app startup completed."
        )
    return _registry


__all__ = [
    "BookingsRepo",
    "ConversationsRepo",
    "CustomersRepo",
    "EscalationsRepo",
    "IdempotencyRepo",
    "RepositoryRegistry",
    "SessionsRepo",
    "SupabaseRepositoryError",
    "TurnsRepo",
    "get_repository_registry",
    "initialize_repositories",
    "set_repository_registry",
]
