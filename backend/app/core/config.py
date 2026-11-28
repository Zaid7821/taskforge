"""Application configuration loaded from the environment (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Any OpenAI-compatible Chat Completions API works; these are convenience presets.
AI_PRESETS: dict[str, tuple[str, str]] = {
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "Orbit"
    secret_key: str = Field(default="", description="HMAC key for JWTs. Required.")
    database_url: str = "postgresql+psycopg://orbit:orbit@localhost:5432/orbit"
    redis_url: str | None = "redis://localhost:6379/0"

    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_seconds: int = 14 * 24 * 3600
    ws_ticket_ttl_seconds: int = 60
    cookie_secure: bool = True
    cookie_domain: str | None = None
    cors_origins: list[str] = ["http://localhost:3000"]
    expose_docs: bool = True

    upload_dir: str = "./var/uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    rate_limit_enabled: bool = True
    login_rate_limit: int = 10  # attempts per window per ip+email
    rate_limit_window_seconds: int = 60

    ai_provider: Literal["disabled", "openai", "groq"] = "disabled"
    # Leave base URL / model unset to use the provider's defaults (see AI_PRESETS).
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None
    ai_timeout_seconds: float = 60.0
    ai_rate_limit_per_minute: int = 20

    log_level: str = "INFO"
    log_json: bool = True

    @model_validator(mode="after")
    def _validate_secret(self) -> "Settings":
        if not self.secret_key:
            raise ValueError("SECRET_KEY must be set (see .env.example)")
        if self.environment == "production" and len(self.secret_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters in production")
        if self.ai_provider != "disabled" and not self.ai_api_key:
            raise ValueError(f"AI_API_KEY is required when AI_PROVIDER={self.ai_provider}")
        return self

    @property
    def ai_endpoint(self) -> tuple[str, str]:
        """(base_url, model) with per-provider defaults; explicit settings win."""
        base, model = AI_PRESETS.get(self.ai_provider, AI_PRESETS["openai"])
        return (self.ai_base_url or base), (self.ai_model or model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
