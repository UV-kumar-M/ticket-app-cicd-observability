"""Streaming support chat service."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)
from opentelemetry import trace

from app.ai import client as ai_client
from app.ai.pii import mask_pii
from app.ai.prompt import SUPPORT_CHAT_PROMPT_VERSION, load_prompt
from app.config import settings
from app.observability import daily_metrics, estimate_groq_llm_cost
from app.schemas import ChatRequest

logger = logging.getLogger(__name__)

FALLBACK_MESSAGE = (
    "I'm sorry, but the support assistant is temporarily unavailable. "
    "Please try again shortly or create a ticket so a team member can help."
)
INTERRUPTION_NOTICE = (
    "\n\n[The assistant was interrupted. Please try again or create a ticket.]"
)
_TRANSIENT_ERRORS = (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError)


async def stream_chat(payload: ChatRequest) -> AsyncIterator[str]:
    """Yield assistant text chunks; never raise after streaming starts."""
    client = ai_client.get_ai_client()
    if client is None:
        yield FALLBACK_MESSAGE
        return

    messages = [{"role": "system", "content": load_prompt(f"{SUPPORT_CHAT_PROMPT_VERSION}.txt")}]
    for message in payload.messages:
        messages.append({"role": message.role, "content": mask_pii(message.content)})

    emitted = False
    try:
        started = time.perf_counter()
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        with trace.get_tracer("ticket-app").start_as_current_span("llm.chat") as span:
            span.set_attribute("llm.provider", "groq")
            span.set_attribute("llm.model", settings.groq_model)
            stream = await client.chat.completions.create(
                model=settings.groq_model,
                messages=messages,
                stream=True,
                stream_options={"include_usage": True},
                timeout=settings.ai_timeout_seconds,
            )
            async for chunk in stream:
                usage = getattr(chunk, "usage", None)
                if usage is not None:
                    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
                    completion_tokens = int(
                        getattr(usage, "completion_tokens", 0) or 0
                    )
                    total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
                choices = getattr(chunk, "choices", None) or []
                if not choices:
                    continue
                delta = getattr(choices[0], "delta", None)
                content = (
                    getattr(delta, "content", None) if delta is not None else None
                )
                if content:
                    emitted = True
                    yield content
            if total_tokens == 0:
                total_tokens = prompt_tokens + completion_tokens
            latency_ms = (time.perf_counter() - started) * 1000
            estimated_cost = estimate_groq_llm_cost(
                prompt_tokens,
                completion_tokens,
                model=settings.groq_model,
            )
            span.set_attribute("llm.latency_ms", latency_ms)
            span.set_attribute("llm.prompt_tokens", prompt_tokens)
            span.set_attribute("llm.completion_tokens", completion_tokens)
            span.set_attribute("llm.total_tokens", total_tokens)
            span.set_attribute("llm.estimated_cost_usd", estimated_cost)
            daily_metrics.record_llm(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                model=settings.groq_model,
            )
        if not emitted:
            # Empty completion - provide a readable fallback.
            yield FALLBACK_MESSAGE
    except (*_TRANSIENT_ERRORS, Exception) as exc:  # noqa: BLE001
        logger.info("AI chat fallback used: %s", type(exc).__name__)
        if emitted:
            yield INTERRUPTION_NOTICE
        else:
            yield FALLBACK_MESSAGE
