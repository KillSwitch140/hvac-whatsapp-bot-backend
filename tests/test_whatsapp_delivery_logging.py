"""Tests for delivery outcome persistence on WhatsApp inbound route."""

from fastapi.testclient import TestClient

from app.api import whatsapp as whatsapp_api
from app.config import settings
from app.domain.enums import ChatState, OutboundMessageKind
from app.domain.models import ChatSession, ChatSlots, OutboundMessage
from app.main import app
from tests.fakes import build_fake_repository_registry


def test_whatsapp_inbound_logs_delivery_reason_codes_in_turn_payload(monkeypatch) -> None:
    old_supabase_url = settings.supabase_url
    old_supabase_key = settings.supabase_service_role_key
    old_sid = settings.twilio_account_sid
    old_token = settings.twilio_auth_token
    old_skip = settings.twilio_skip_signature_verification

    settings.supabase_url = "https://example.supabase.co"
    settings.supabase_service_role_key = "service-role-key"
    settings.twilio_account_sid = ""
    settings.twilio_auth_token = ""
    settings.twilio_skip_signature_verification = False

    registry = build_fake_repository_registry()

    async def _fake_process(_inbound):
        return (
            ChatSession(
                phone_number="whatsapp:+14165559001",
                state=ChatState.INTENT_DETECTION,
                slots=ChatSlots(),
                active=True,
                conversation_id="conv_delivery_1",
            ),
            [OutboundMessage(kind=OutboundMessageKind.TEXT, body="Hello from bot")],
        )

    def _fake_send(*args, **kwargs):
        return [
            {
                "delivery_status": "fallback",
                "reason_code": "content_template_not_configured",
                "provider": "twilio_whatsapp",
                "provider_message_id": "SM_DELIVERY_1",
                "original_kind": "TEXT",
                "final_kind": "TEXT",
                "policy_adjusted": False,
            }
        ]

    monkeypatch.setattr(whatsapp_api, "process_inbound_message", _fake_process)
    monkeypatch.setattr(whatsapp_api, "get_repository_registry", lambda: registry)
    monkeypatch.setattr(whatsapp_api._messaging_service, "send_outbound_messages", _fake_send)

    try:
        with TestClient(app) as client:
            response = client.post(
                "/whatsapp/inbound",
                data={
                    "From": "whatsapp:+14165559001",
                    "MessageSid": "SM_IN_1",
                    "Body": "hi",
                },
            )
    finally:
        settings.supabase_url = old_supabase_url
        settings.supabase_service_role_key = old_supabase_key
        settings.twilio_account_sid = old_sid
        settings.twilio_auth_token = old_token
        settings.twilio_skip_signature_verification = old_skip

    assert response.status_code == 200
    delivery_turns = [
        turn
        for turn in registry.turns.turns
        if turn["actor"] == "system" and turn["message_type"] == "DELIVERY"
    ]
    assert len(delivery_turns) == 1
    assert delivery_turns[0]["payload"]["delivery"]["reason_code"] == "content_template_not_configured"
