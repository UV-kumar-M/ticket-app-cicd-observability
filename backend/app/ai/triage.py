"""Triage service: mask, prompt, validate, retry once, fall back."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)
from opentelemetry import trace
from pydantic import ValidationError

from app.ai import client as ai_client
from app.ai.pii import mask_pii
from app.ai.prompt import TRIAGE_PROMPT_VERSION, load_prompt
from app.config import settings
from app.observability import daily_metrics, estimate_groq_llm_cost
from app.schemas import TriageLLMOutput, TriageRequest, TriageResponse

logger = logging.getLogger(__name__)

FALLBACK_REPLY = (
    "Thanks for contacting support. A team member will review your request "
    "and follow up with you shortly."
)
_TRANSIENT_ERRORS = (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError)


def manual_fallback() -> TriageResponse:
    return TriageResponse(
        category="general",
        priority="medium",
        suggested_reply=FALLBACK_REPLY,
        source="manual triage",
    )


def _strip_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = _strip_fences(text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # best-effort: grab first JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise TypeError("Triage output must be a JSON object")
    return data


async def suggest_triage(payload: TriageRequest) -> TriageResponse:
    """Return an AI suggestion or a safe manual fallback."""
    client = ai_client.get_ai_client()
    if client is None:
        return manual_fallback()

    system_prompt = load_prompt(f"{TRIAGE_PROMPT_VERSION}.txt")
    user_content = (
        f"Title: {mask_pii(payload.title)}\n"
        f"Description: {mask_pii(payload.description)}"
    )
    deadline = time.monotonic() + settings.ai_timeout_seconds
    last_error: Exception | None = None

    for attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            started = time.perf_counter()
            with trace.get_tracer("ticket-app").start_as_current_span("llm.triage") as span:
                span.set_attribute("llm.provider", "groq")
                span.set_attribute("llm.model", settings.groq_model)
                response = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=settings.groq_model,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_content},
                        ],
                        response_format={"type": "json_object"},
                        temperature=0,
                    ),
                    timeout=remaining,
                )
                usage = getattr(response, "usage", None)
                prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
                completion_tokens = int(
                    getattr(usage, "completion_tokens", 0) or 0
                )
                total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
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
            content = (response.choices[0].message.content or "").strip()
            data = _extract_json(content)
            parsed = TriageLLMOutput.model_validate(data)
            return TriageResponse(
                category=parsed.category.value,
                priority=parsed.priority.value,
                suggested_reply=parsed.suggested_reply,
                source="ai",
            )
        except (ValidationError, ValueError, json.JSONDecodeError, *_TRANSIENT_ERRORS, RuntimeError) as exc:
            last_error = exc
            # retry only if we have budget for a second attempt
            if attempt == 0 and (deadline - time.monotonic()) > 0:
                continue
            break
        except Exception as exc:  # noqa: BLE001 - fall back safely
            last_error = exc
            break

    if last_error is not None:
        logger.info("AI triage fallback used: %s", type(last_error).__name__)
    return manual_fallback()
