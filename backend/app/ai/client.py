"""OpenAI-compatible Groq client factory."""

from __future__ import annotations

from openai import AsyncOpenAI

from app.config import settings

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def get_ai_client() -> AsyncOpenAI | None:
    """Return a configured async client, or None when no API key is configured."""
    api_key = settings.groq_api_key
    if api_key is None:
        return None
    value = api_key.get_secret_value().strip()
    if not value:
        return None
    return AsyncOpenAI(
        api_key=value,
        base_url=GROQ_BASE_URL,
        timeout=settings.ai_timeout_seconds,
        max_retries=0,
    )
