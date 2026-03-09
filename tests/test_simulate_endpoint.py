"""Tests for the simulation endpoint."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.repositories import set_repository_registry
from tests.fakes import build_fake_repository_registry


def test_simulate_endpoint_requires_supabase_configuration() -> None:
    old_url = settings.supabase_url
    old_service_key = settings.supabase_service_role_key
    settings.supabase_url = ""
    settings.supabase_service_role_key = ""

    try:
        with TestClient(app) as client:
            response = client.post(
                "/simulate",
                json={
                    "phone_number": "+14165550101",
                    "text": "hello",
                },
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_service_key
        set_repository_registry(None)

    assert response.status_code == 503
    assert "Supabase is not configured" in response.json()["detail"]


def test_simulate_endpoint_returns_outbound_messages() -> None:
    old_url = settings.supabase_url
    old_service_key = settings.supabase_service_role_key
    registry = build_fake_repository_registry()

    try:
        with TestClient(app) as client:
            settings.supabase_url = "https://example.supabase.co"
            settings.supabase_service_role_key = "service-role-key"
            set_repository_registry(registry)

            response = client.post(
                "/simulate",
                json={
                    "phone_number": "+14165550101",
                    "text": "hello",
                },
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_service_key
        set_repository_registry(None)

    assert response.status_code == 200
    payload = response.json()
    assert "outbound_messages" in payload
    assert len(payload["outbound_messages"]) > 0
    assert "Could I get your name" in payload["outbound_messages"][0]["body"]
    assert len(registry.turns.turns) >= 2
