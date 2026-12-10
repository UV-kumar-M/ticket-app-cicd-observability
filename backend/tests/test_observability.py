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

from app.ai import triage
from app.database import get_db
from app.main import app
from app.observability import JsonFormatter, daily_metrics
from app.schemas import TriageRequest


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
    assert summary["llm_estimated_cost_usd"] == pytest.approx(0.0000985)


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
    assert "llm.estimated_cost_usd" in fake_tracer.span.attributes
