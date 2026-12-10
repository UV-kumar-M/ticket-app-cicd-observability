"""Offline unit tests for health, metrics, structured logs, and LLM spans."""

from __future__ import annotations

import asyncio
import json
import logging
import os

os.environ.setdefault(
    "SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long"
)

import pytest
from fastapi.testclient import TestClient

from app.ai import chat, triage
from app.database import get_db
from app.main import app
from app.observability import (
    JsonFormatter,
    daily_metrics,
    estimate_groq_llm_cost,
)
from app.schemas import ChatMessage, ChatRequest, TriageRequest


@pytest.fixture(autouse=True)
def reset_metrics() -> None:
    daily_metrics.reset()


def test_metrics_summary_tracks_requests_and_llm_usage() -> None:
    daily_metrics.record_request(20.0, is_error=False)
    daily_metrics.record_request(40.0, is_error=True)
    daily_metrics.record_llm(
        prompt_tokens=100,
        completion_tokens=50,
        total_tokens=150,
        model="openai/gpt-oss-120b",
    )

    with TestClient(app) as client:
        response = client.get("/metrics/summary")

    assert response.status_code == 200
    summary = response.json()
    assert summary["total_requests"] == 2
    assert summary["error_count"] == 1
    assert summary["avg_latency_ms"] == 30.0
    assert summary["p95_latency_ms"] == 40.0
    assert summary["llm_calls"] == 1
    assert summary["llm_prompt_tokens"] == 100
    assert summary["llm_completion_tokens"] == 50
    assert summary["llm_total_tokens"] == 150
    assert summary["llm_estimated_cost_usd"] == pytest.approx(0.0000685)
    assert estimate_groq_llm_cost(
        100,
        50,
        model="openai/gpt-oss-120b",
    ) == pytest.approx(0.0000685)
    assert estimate_groq_llm_cost(
        100,
        50,
        model="openai/gpt-oss-20b",
    ) == pytest.approx(0.000035)


def test_health_returns_503_when_database_execute_fails() -> None:
    class BrokenDatabase:
        def execute(self, _statement) -> None:
            raise RuntimeError("database unavailable")

    def broken_get_db():
        yield BrokenDatabase()

    app.dependency_overrides[get_db] = broken_get_db
    try:
        with TestClient(app) as client:
            response = client.get("/health")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503


def test_structured_log_is_json_with_required_fields() -> None:
    record = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="test message",
        args=(),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert payload["message"] == "test message"
    assert "timestamp" in payload
    assert "trace_id" in payload
    assert "span_id" in payload


def test_chat_stream_requests_usage_and_records_metrics(monkeypatch) -> None:
    class FakeSpan:
        def __init__(self) -> None:
            self.attributes: dict[str, object] = {}

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback) -> None:
            return None

        def set_attribute(self, key: str, value: object) -> None:
            self.attributes[key] = value

    class FakeTracer:
        def __init__(self) -> None:
            self.span = FakeSpan()

        def start_as_current_span(self, _name: str):
            return self.span

    class FakeUsage:
        prompt_tokens = 40
        completion_tokens = 20
        total_tokens = 60

    class FakeChunk:
        def __init__(self) -> None:
            self.choices = []
            self.usage = FakeUsage()

    class FakeCompletions:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        async def create(self, **kwargs):
            self.calls.append(kwargs)

            async def _chunks():
                yield FakeChunk()

            return _chunks()

    class FakeChat:
        def __init__(self) -> None:
            self.completions = FakeCompletions()

    class FakeClient:
        def __init__(self) -> None:
            self.chat = FakeChat()

    fake_client = FakeClient()
    fake_tracer = FakeTracer()
    monkeypatch.setattr(chat.ai_client, "get_ai_client", lambda: fake_client)
    monkeypatch.setattr(chat.settings, "groq_model", "openai/gpt-oss-120b")
    monkeypatch.setattr(chat.trace, "get_tracer", lambda _name: fake_tracer)

    async def collect_chunks():
        return [
            item
            async for item in chat.stream_chat(
                ChatRequest(
                    messages=[
                        ChatMessage(role="user", content="Printer is offline")
                    ]
                )
            )
        ]

    asyncio.run(collect_chunks())

    call = fake_client.chat.completions.calls[0]
    assert call["stream"] is True
    assert call["stream_options"] == {"include_usage": True}
    assert fake_tracer.span.attributes["llm.prompt_tokens"] == 40
    assert fake_tracer.span.attributes["llm.completion_tokens"] == 20
    assert fake_tracer.span.attributes["llm.total_tokens"] == 60
    assert fake_tracer.span.attributes["llm.estimated_cost_usd"] == pytest.approx(
        estimate_groq_llm_cost(
            40,
            20,
            model="openai/gpt-oss-120b",
        )
    )
    summary = daily_metrics.summary()
    assert summary["llm_calls"] == 1
    assert summary["llm_prompt_tokens"] == 40
    assert summary["llm_completion_tokens"] == 20
    assert summary["llm_total_tokens"] == 60


def test_triage_llm_span_records_attributes(monkeypatch) -> None:
    class FakeSpan:
        def __init__(self) -> None:
            self.attributes: dict[str, object] = {}
            self.name = "llm.triage"

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback) -> None:
            return None

        def set_attribute(self, key: str, value: object) -> None:
            self.attributes[key] = value

    class FakeTracer:
        def __init__(self) -> None:
            self.span = FakeSpan()

        def start_as_current_span(self, name: str):
            self.span.name = name
            return self.span

    class FakeUsage:
        prompt_tokens = 20
        completion_tokens = 10
        total_tokens = 30

    class FakeMessage:
        content = (
            '{"category":"it","priority":"medium",'
            '"suggested_reply":"Please review this request."}'
        )

    class FakeChoice:
        message = FakeMessage()

    class FakeResponse:
        def __init__(self) -> None:
            self.choices = [FakeChoice()]
            self.usage = FakeUsage()

    class FakeCompletions:
        async def create(self, **_kwargs):
            return FakeResponse()

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

    fake_tracer = FakeTracer()
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: FakeClient())
    monkeypatch.setattr(triage.settings, "groq_model", "openai/gpt-oss-120b")
    monkeypatch.setattr(
        triage.trace,
        "get_tracer",
        lambda _name: fake_tracer,
    )

    result = asyncio.run(
        triage.suggest_triage(
            TriageRequest(title="Printer issue", description="Printer is offline")
        )
    )

    assert result.source == "ai"
    assert fake_tracer.span.name == "llm.triage"
    assert fake_tracer.span.attributes["llm.provider"] == "groq"
    assert fake_tracer.span.attributes["llm.model"]
    assert fake_tracer.span.attributes["llm.prompt_tokens"] == 20
    assert fake_tracer.span.attributes["llm.completion_tokens"] == 10
    assert fake_tracer.span.attributes["llm.total_tokens"] == 30
    assert "llm.latency_ms" in fake_tracer.span.attributes
    assert fake_tracer.span.attributes[
        "llm.estimated_cost_usd"
    ] == pytest.approx(
        estimate_groq_llm_cost(
            20,
            10,
            model="openai/gpt-oss-120b",
        )
    )
