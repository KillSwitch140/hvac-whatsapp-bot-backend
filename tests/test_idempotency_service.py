"""Tests for idempotency service repository wiring."""

import asyncio

from app.repositories import set_repository_registry
from app.services import idempotency_service
from tests.fakes import build_fake_repository_registry


def test_is_processed_reads_from_repo() -> None:
    registry = build_fake_repository_registry()
    asyncio.run(registry.idempotency.mark_processed("twilio", "msg_1", "+14165550999"))

    set_repository_registry(registry)
    try:
        processed = asyncio.run(idempotency_service.is_processed("twilio", "msg_1"))
        not_processed = asyncio.run(idempotency_service.is_processed("twilio", "msg_2"))
    finally:
        set_repository_registry(None)

    assert processed is True
    assert not_processed is False


def test_mark_processed_persists_message_key() -> None:
    registry = build_fake_repository_registry()

    set_repository_registry(registry)
    try:
        asyncio.run(idempotency_service.mark_processed("simulate", "abc123", "+14165550888"))
    finally:
        set_repository_registry(None)

    assert ("simulate", "abc123") in registry.idempotency.seen
