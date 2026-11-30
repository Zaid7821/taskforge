"""Application configuration loaded from the environment (see .env.example)."""

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Any OpenAI-compatible Chat Completions API works; these are convenience presets.
AI_PRESETS: dict[str, tuple[str, str]] = {
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
}

_GUID = re.compile(r"[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "aionos"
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

    # Microsoft Entra ID (the only sign-in method). Single-tenant: only accounts in this directory.
    entra_tenant_id: str = Field(default="", description="Directory (tenant) ID GUID. Required.")
    entra_client_id: str = Field(default="", description="Application (client) ID GUID. Required.")
    entra_client_secret: str = Field(default="", description="Client secret value. Required.")
    entra_authority_host: str = "https://login.microsoftonline.com"
    # Browser-facing origin of the web app; the OAuth redirect URI is built from it and must be
    # registered in Entra as <public_web_url>/api/v1/auth/entra/callback.
    public_web_url: str = "http://localhost:3000"
    # Sign in as any existing user without Microsoft (local testing / temporary demos with sample data).
    # Entra values may be left empty while this is on. In production it additionally requires
    # DEMO_ACCESS_CODE (>= 20 chars), which every dev sign-in must present. Remove both once Entra is set up.
    dev_login: bool = False
    demo_access_code: str = ""

    rate_limit_enabled: bool = True
    login_rate_limit: int = 20  # sign-in attempts per window per ip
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
        if self.dev_login and self.environment == "production" and len(self.demo_access_code.strip()) < 20:
            raise ValueError("DEV_LOGIN in production requires DEMO_ACCESS_CODE of at least 20 characters")
        missing = [
            name
            for name in ("entra_tenant_id", "entra_client_id", "entra_client_secret")
            if not getattr(self, name).strip()
        ]
        if missing and not self.dev_login:
            raise ValueError(f"{', '.join(m.upper() for m in missing)} must be set (see .env.example)")
        if self.entra_configured and not _GUID.fullmatch(self.entra_tenant_id.strip()):
            # "common"/"organizations" would let any Microsoft tenant in; this app is single-tenant.
            raise ValueError("ENTRA_TENANT_ID must be your directory (tenant) ID GUID")
        self.public_web_url = self.public_web_url.rstrip("/")
        # Hosts like Render/Heroku hand out postgres:// or postgresql:// URLs; use the psycopg 3 driver.
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                self.database_url = "postgresql+psycopg://" + self.database_url[len(prefix) :]
        if self.ai_provider != "disabled" and not self.ai_api_key:
            raise ValueError(f"AI_API_KEY is required when AI_PROVIDER={self.ai_provider}")
        return self

    @property
    def entra_configured(self) -> bool:
        return all(v.strip() for v in (self.entra_tenant_id, self.entra_client_id, self.entra_client_secret))

    @property
    def entra_redirect_uri(self) -> str:
        return f"{self.public_web_url}/api/v1/auth/entra/callback"

    @property
    def ai_endpoint(self) -> tuple[str, str]:
        """(base_url, model) with per-provider defaults; explicit settings win."""
        base, model = AI_PRESETS.get(self.ai_provider, AI_PRESETS["openai"])
        return (self.ai_base_url or base), (self.ai_model or model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
