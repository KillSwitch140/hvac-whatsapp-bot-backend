"""Application configuration via environment variables."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_number: str = "whatsapp:+14155238886"
    twilio_skip_signature_verification: bool = False
    twilio_signature_validation_url: str = ""
    twilio_content_sid_menu_primary: str = ""
    twilio_content_sid_menu_other: str = ""
    twilio_content_sid_yes_no: str = ""

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_schema: str = Field(default="public")

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def app_base_url(self) -> str:
        return f"http://{self.app_host}:{self.app_port}"

    @property
    def is_twilio_configured(self) -> bool:
        return bool(self.twilio_account_sid.strip() and self.twilio_auth_token.strip() and self.twilio_whatsapp_number.strip())

    @property
    def is_openai_configured(self) -> bool:
        return bool(self.openai_api_key.strip() and self.openai_model.strip())

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def supabase_rest_url(self) -> str:
        if not self.supabase_url.strip():
            return ""
        return f"{self.supabase_url.rstrip('/')}/rest/v1"


settings = Settings()
