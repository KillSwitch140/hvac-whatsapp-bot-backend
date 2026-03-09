"""Tests for Twilio provider parsing behavior."""

from app.config import settings
from app.domain.enums import MessageType
from app.domain.models import ButtonOption
from app.providers.twilio_whatsapp import TwilioWhatsAppProvider


def test_parse_simple_twilio_payload_maps_to_inbound_message() -> None:
    provider = TwilioWhatsAppProvider()
    payload = {
        "From": "whatsapp:+14165550111",
        "MessageSid": "SM123456",
        "ProfileName": "Alex",
        "Body": "Need AC repair",
    }

    inbound = provider.parse_inbound_webhook(payload)

    assert inbound.provider == "twilio_whatsapp"
    assert inbound.provider_message_id == "SM123456"
    assert inbound.phone_number == "whatsapp:+14165550111"
    assert inbound.profile_name == "Alex"
    assert inbound.text == "Need AC repair"
    assert inbound.message_type == MessageType.TEXT


def test_parse_twilio_payload_without_content_defaults_to_unknown_type() -> None:
    provider = TwilioWhatsAppProvider()
    payload = {
        "From": "whatsapp:+14165550112",
        "MessageSid": "SM999999",
    }

    inbound = provider.parse_inbound_webhook(payload)

    assert inbound.phone_number == "whatsapp:+14165550112"
    assert inbound.message_type == MessageType.UNKNOWN


class _FakeTwilioMessages:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return type("TwilioMessage", (), {"sid": "SM_FAKE_CONTENT_1"})()


class _FakeTwilioClient:
    def __init__(self) -> None:
        self.messages = _FakeTwilioMessages()


def test_send_buttons_uses_content_sid_when_primary_menu_sid_configured() -> None:
    old_primary = settings.twilio_content_sid_menu_primary
    old_other = settings.twilio_content_sid_menu_other
    old_yes_no = settings.twilio_content_sid_yes_no
    settings.twilio_content_sid_menu_primary = "HX_PRIMARY_MENU"
    settings.twilio_content_sid_menu_other = ""
    settings.twilio_content_sid_yes_no = ""

    try:
        provider = TwilioWhatsAppProvider(
            account_sid="AC11111111111111111111111111111111",
            auth_token="token",
            whatsapp_number="whatsapp:+14155238886",
        )
        fake_client = _FakeTwilioClient()
        provider._client = fake_client  # type: ignore[assignment]

        result = provider.send_buttons(
            to="whatsapp:+14165550155",
            body="How can I help you today?",
            buttons=[
                ButtonOption(id="menu_book_new", title="Book new"),
                ButtonOption(id="menu_cancel", title="Cancel"),
                ButtonOption(id="menu_other", title="Other"),
            ],
            button_text="Choose an option",
        )
    finally:
        settings.twilio_content_sid_menu_primary = old_primary
        settings.twilio_content_sid_menu_other = old_other
        settings.twilio_content_sid_yes_no = old_yes_no

    assert result["status"] == "sent"
    assert result["template_name"] == "HX_PRIMARY_MENU"
    assert len(fake_client.messages.calls) == 1
    assert fake_client.messages.calls[0]["content_sid"] == "HX_PRIMARY_MENU"


def test_send_buttons_falls_back_to_text_without_content_sid() -> None:
    old_primary = settings.twilio_content_sid_menu_primary
    old_other = settings.twilio_content_sid_menu_other
    old_yes_no = settings.twilio_content_sid_yes_no
    settings.twilio_content_sid_menu_primary = ""
    settings.twilio_content_sid_menu_other = ""
    settings.twilio_content_sid_yes_no = ""

    try:
        provider = TwilioWhatsAppProvider(
            account_sid="",
            auth_token="",
            whatsapp_number="whatsapp:+14155238886",
        )
        result = provider.send_buttons(
            to="whatsapp:+14165550156",
            body="How can I help you today?",
            buttons=[
                ButtonOption(id="menu_book_new", title="Book new"),
                ButtonOption(id="menu_cancel", title="Cancel"),
                ButtonOption(id="menu_other", title="Other"),
            ],
            button_text="Choose an option",
        )
    finally:
        settings.twilio_content_sid_menu_primary = old_primary
        settings.twilio_content_sid_menu_other = old_other
        settings.twilio_content_sid_yes_no = old_yes_no

    assert result["status"] == "fallback"
    assert result["reason_code"] == "content_template_not_configured"
    assert "1. Book new" in result["body"]
