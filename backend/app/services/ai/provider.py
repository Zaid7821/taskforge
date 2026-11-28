"""LLM provider abstraction. Only an OpenAI-compatible HTTP provider ships; tests inject a fake."""

import json
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from app.core.logging import log


class LLMProvider(Protocol):
    name: str
    model: str

    def complete_json(self, system: str, user: str) -> dict: ...

    def complete_text(self, system: str, user: str) -> str: ...


class OpenAICompatibleProvider:
    """Chat Completions API (OpenAI, Azure OpenAI-compatible gateways, vLLM, Ollama's /v1, etc.)."""

    name = "openai-compatible"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = httpx.Client(timeout=timeout, headers={"Authorization": f"Bearer {api_key}"})

    def _chat(self, system: str, user: str, json_mode: bool) -> str:
        body: dict = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.post(f"{self.base_url}/chat/completions", json=body)
        except httpx.HTTPError as exc:
            log.warning("llm_transport_error", error=str(exc))
            raise ServiceUnavailable(
                "The AI provider could not be reached. Try again shortly.", code="ai_unavailable"
            ) from exc
        if resp.status_code >= 400:
            log.warning("llm_http_error", status=resp.status_code, body=resp.text[:500])
            raise ServiceUnavailable("The AI provider returned an error. Try again shortly.", code="ai_unavailable")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise ServiceUnavailable(
                "The AI provider returned an unexpected response.", code="ai_bad_response"
            ) from exc

    def complete_json(self, system: str, user: str) -> dict:
        text = self._chat(system, user, json_mode=True)
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ServiceUnavailable(
                "The AI response was not valid JSON. Try rephrasing.", code="ai_bad_response"
            ) from exc
        if not isinstance(value, dict):
            raise ServiceUnavailable("The AI response had an unexpected shape.", code="ai_bad_response")
        return value

    def complete_text(self, system: str, user: str) -> str:
        return self._chat(system, user, json_mode=False).strip()


_override: LLMProvider | None = None
_cached: LLMProvider | None = None


def set_provider_override(provider: LLMProvider | None) -> None:
    """Used by tests (and could back a per-org provider setting later)."""
    global _override
    _override = provider


def get_provider() -> LLMProvider | None:
    global _cached
    if _override is not None:
        return _override
    settings = get_settings()
    if settings.ai_provider == "disabled" or not settings.ai_api_key:
        return None
    if _cached is None:
        base_url, model = settings.ai_endpoint
        _cached = OpenAICompatibleProvider(base_url, settings.ai_api_key, model, settings.ai_timeout_seconds)
        _cached.name = settings.ai_provider
    return _cached


def require_provider() -> LLMProvider:
    provider = get_provider()
    if provider is None:
        raise ServiceUnavailable(
            "AI generation is not configured. Set AI_PROVIDER (groq or openai) and AI_API_KEY to enable it.",
            code="ai_not_configured",
        )
    return provider
