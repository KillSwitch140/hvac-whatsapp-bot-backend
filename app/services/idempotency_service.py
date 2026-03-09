"""Idempotency service backed by persistent processed message records."""

from app.repositories import get_repository_registry


async def is_processed(provider: str, provider_message_id: str) -> bool:
    """Return True if this provider message has already been processed."""
    repos = get_repository_registry()
    return await repos.idempotency.is_processed(provider=provider, provider_message_id=provider_message_id)


async def mark_processed(provider: str, provider_message_id: str, phone_number: str) -> None:
    """Mark a provider message id as processed."""
    repos = get_repository_registry()
    await repos.idempotency.mark_processed(
        provider=provider,
        provider_message_id=provider_message_id,
        phone_number=phone_number,
    )
