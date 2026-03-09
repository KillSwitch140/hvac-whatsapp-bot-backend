"""Tests for emergency detection and safety-first flow control."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.repositories import set_repository_registry
from tests.fakes import build_fake_repository_registry


def test_emergency_phrase_triggers_safety_message_and_ends_session() -> None:
    old_url = settings.supabase_url
    old_service_key = settings.supabase_service_role_key
    registry = build_fake_repository_registry()
    phone_number = "+14165550102"

    try:
        with TestClient(app) as client:
            settings.supabase_url = "https://example.supabase.co"
            settings.supabase_service_role_key = "service-role-key"
            set_repository_registry(registry)

            emergency_response = client.post(
                "/simulate",
                json={
                    "phone_number": phone_number,
                    "text": "I smell gas and think there is a gas leak.",
                },
            )

            followup_response = client.post(
                "/simulate",
                json={
                    "phone_number": phone_number,
                    "text": "Can I book an appointment?",
                },
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_service_key
        set_repository_registry(None)

    assert emergency_response.status_code == 200
    emergency_payload = emergency_response.json()

    assert emergency_payload["session"]["state"] == "ESCALATING"
    assert emergency_payload["session"]["active"] is False
    first_body = emergency_payload["outbound_messages"][0]["body"].lower()
    assert "leave the building immediately" in first_body
    assert "call emergency services" in first_body
    assert len(registry.escalations.rows) == 1

    assert followup_response.status_code == 200
    followup_payload = followup_response.json()

    assert followup_payload["session"]["state"] == "COLLECTING_CUSTOMER_NAME"
    followup_body = followup_payload["outbound_messages"][0]["body"].lower()
    assert "could i get your name" in followup_body
