"""Tests for Twilio inbound webhook signature verification."""

from __future__ import annotations

from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from app.api import whatsapp as whatsapp_api
from app.config import settings
from app.domain.enums import ChatState
from app.domain.models import ChatSession, ChatSlots
from app.main import app


def _set_supabase_config(enabled: bool) -> tuple[str, str]:
    old_url = settings.supabase_url
    old_key = settings.supabase_service_role_key
    if enabled:
        settings.supabase_url = "https://example.supabase.co"
        settings.supabase_service_role_key = "service-role-key"
    else:
        settings.supabase_url = ""
        settings.supabase_service_role_key = ""
    return old_url, old_key


def _set_twilio_config(enabled: bool) -> tuple[str, str, str]:
    old_sid = settings.twilio_account_sid
    old_token = settings.twilio_auth_token
    old_number = settings.twilio_whatsapp_number
    if enabled:
        settings.twilio_account_sid = "AC123456789"
        settings.twilio_auth_token = "auth-token-123"
        settings.twilio_whatsapp_number = "whatsapp:+14155238886"
    else:
        settings.twilio_account_sid = ""
        settings.twilio_auth_token = ""
        settings.twilio_whatsapp_number = ""
    return old_sid, old_token, old_number


def _set_twilio_signature_options(skip: bool, validation_url: str) -> tuple[bool, str]:
    old_skip = settings.twilio_skip_signature_verification
    old_url = settings.twilio_signature_validation_url
    settings.twilio_skip_signature_verification = skip
    settings.twilio_signature_validation_url = validation_url
    return old_skip, old_url


def test_valid_signature_accepted(monkeypatch) -> None:
    old_url, old_key = _set_supabase_config(True)
    old_sid, old_token, old_number = _set_twilio_config(True)
    old_skip, old_validation_url = _set_twilio_signature_options(False, "")

    async def _fake_process(_msg):
        return (
            ChatSession(
                phone_number="whatsapp:+14165550100",
                state=ChatState.COLLECTING_CUSTOMER_NAME,
                slots=ChatSlots(),
                active=True,
                conversation_id="conv_sig_1",
            ),
            [],
        )

    monkeypatch.setattr(whatsapp_api, "process_inbound_message", _fake_process)

    payload = {
        "From": "whatsapp:+14165550100",
        "Body": "hello",
        "MessageSid": "SM111",
    }
    url = "http://testserver/whatsapp/inbound"
    signature = RequestValidator(settings.twilio_auth_token).compute_signature(url, payload)

    try:
        with TestClient(app) as client:
            response = client.post(
                "/whatsapp/inbound",
                data=payload,
                headers={"X-Twilio-Signature": signature},
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_key
        settings.twilio_account_sid = old_sid
        settings.twilio_auth_token = old_token
        settings.twilio_whatsapp_number = old_number
        settings.twilio_skip_signature_verification = old_skip
        settings.twilio_signature_validation_url = old_validation_url

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"


def test_invalid_signature_rejected(monkeypatch) -> None:
    old_url, old_key = _set_supabase_config(True)
    old_sid, old_token, old_number = _set_twilio_config(True)
    old_skip, old_validation_url = _set_twilio_signature_options(False, "")

    async def _fake_process(_msg):
        return (
            ChatSession(
                phone_number="whatsapp:+14165550100",
                state=ChatState.COLLECTING_CUSTOMER_NAME,
                slots=ChatSlots(),
                active=True,
                conversation_id="conv_sig_2",
            ),
            [],
        )

    monkeypatch.setattr(whatsapp_api, "process_inbound_message", _fake_process)

    payload = {
        "From": "whatsapp:+14165550100",
        "Body": "hello",
        "MessageSid": "SM222",
    }

    try:
        with TestClient(app) as client:
            response = client.post(
                "/whatsapp/inbound",
                data=payload,
                headers={"X-Twilio-Signature": "invalid-signature"},
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_key
        settings.twilio_account_sid = old_sid
        settings.twilio_auth_token = old_token
        settings.twilio_whatsapp_number = old_number
        settings.twilio_skip_signature_verification = old_skip
        settings.twilio_signature_validation_url = old_validation_url

    assert response.status_code == 403
    assert "Invalid Twilio signature" in response.json()["detail"]


def test_signature_verification_skipped_when_twilio_not_configured(monkeypatch) -> None:
    old_url, old_key = _set_supabase_config(True)
    old_sid, old_token, old_number = _set_twilio_config(False)
    old_skip, old_validation_url = _set_twilio_signature_options(False, "")

    async def _fake_process(_msg):
        return (
            ChatSession(
                phone_number="whatsapp:+14165550100",
                state=ChatState.COLLECTING_CUSTOMER_NAME,
                slots=ChatSlots(),
                active=True,
                conversation_id="conv_sig_3",
            ),
            [],
        )

    monkeypatch.setattr(whatsapp_api, "process_inbound_message", _fake_process)
    payload = {
        "From": "whatsapp:+14165550100",
        "Body": "hello",
        "MessageSid": "SM333",
    }

    try:
        with TestClient(app) as client:
            response = client.post("/whatsapp/inbound", data=payload)
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_key
        settings.twilio_account_sid = old_sid
        settings.twilio_auth_token = old_token
        settings.twilio_whatsapp_number = old_number
        settings.twilio_skip_signature_verification = old_skip
        settings.twilio_signature_validation_url = old_validation_url

    assert response.status_code == 200
    assert response.json()["provider"] == "twilio_whatsapp"


def test_signature_can_be_disabled_for_local_debug(monkeypatch) -> None:
    old_url, old_key = _set_supabase_config(True)
    old_sid, old_token, old_number = _set_twilio_config(True)
    old_skip, old_validation_url = _set_twilio_signature_options(True, "")

    async def _fake_process(_msg):
        return (
            ChatSession(
                phone_number="whatsapp:+14165550100",
                state=ChatState.COLLECTING_CUSTOMER_NAME,
                slots=ChatSlots(),
                active=True,
                conversation_id="conv_sig_4",
            ),
            [],
        )

    monkeypatch.setattr(whatsapp_api, "process_inbound_message", _fake_process)

    payload = {
        "From": "whatsapp:+14165550100",
        "Body": "hello",
        "MessageSid": "SM444",
    }

    try:
        with TestClient(app) as client:
            response = client.post(
                "/whatsapp/inbound",
                data=payload,
                headers={"X-Twilio-Signature": "invalid-signature"},
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_key
        settings.twilio_account_sid = old_sid
        settings.twilio_auth_token = old_token
        settings.twilio_whatsapp_number = old_number
        settings.twilio_skip_signature_verification = old_skip
        settings.twilio_signature_validation_url = old_validation_url

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"


def test_signature_validation_url_override_used(monkeypatch) -> None:
    old_url, old_key = _set_supabase_config(True)
    old_sid, old_token, old_number = _set_twilio_config(True)
    override_url = "https://abc123.ngrok-free.app/whatsapp/inbound"
    old_skip, old_validation_url = _set_twilio_signature_options(False, override_url)

    async def _fake_process(_msg):
        return (
            ChatSession(
                phone_number="whatsapp:+14165550100",
                state=ChatState.COLLECTING_CUSTOMER_NAME,
                slots=ChatSlots(),
                active=True,
                conversation_id="conv_sig_5",
            ),
            [],
        )

    monkeypatch.setattr(whatsapp_api, "process_inbound_message", _fake_process)

    payload = {
        "From": "whatsapp:+14165550100",
        "Body": "hello",
        "MessageSid": "SM555",
    }
    signature = RequestValidator(settings.twilio_auth_token).compute_signature(override_url, payload)

    try:
        with TestClient(app) as client:
            response = client.post(
                "/whatsapp/inbound",
                data=payload,
                headers={"X-Twilio-Signature": signature},
            )
    finally:
        settings.supabase_url = old_url
        settings.supabase_service_role_key = old_key
        settings.twilio_account_sid = old_sid
        settings.twilio_auth_token = old_token
        settings.twilio_whatsapp_number = old_number
        settings.twilio_skip_signature_verification = old_skip
        settings.twilio_signature_validation_url = old_validation_url

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
