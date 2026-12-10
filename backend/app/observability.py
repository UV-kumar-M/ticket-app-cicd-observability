"""Structured logging, OpenTelemetry tracing, and in-process daily metrics."""

from __future__ import annotations

import json
import logging
import math
import os
import threading
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

MODEL_PRICING_PER_MILLION = {
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
}
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


def estimate_groq_llm_cost(
    prompt_tokens: int,
    completion_tokens: int,
    model: str = DEFAULT_GROQ_MODEL,
) -> float:
    """Estimate Groq cost from model-specific input/output rates."""
    input_rate, output_rate = MODEL_PRICING_PER_MILLION.get(
        model,
        MODEL_PRICING_PER_MILLION[DEFAULT_GROQ_MODEL],
    )
    return (
        max(0, prompt_tokens) / 1_000_000 * input_rate
        + max(0, completion_tokens) / 1_000_000 * output_rate
    )


class JsonFormatter(logging.Formatter):
    """Render log records as JSON and attach the active trace context."""

    def format(self, record: logging.LogRecord) -> str:
        span = trace.get_current_span()
        span_context = span.get_span_context()
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": f"{span_context.trace_id:032x}" if span_context.is_valid else None,
            "span_id": f"{span_context.span_id:016x}" if span_context.is_valid else None,
        }
        for key in (
            "http_method",
            "http_path",
            "http_status",
            "http_latency_ms",
        ):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_structured_logging() -> None:
    """Configure the root logger once for JSON output."""
    root = logging.getLogger()
    if getattr(root, "_ticket_json_configured", False):
        return

    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    root._ticket_json_configured = True


_tracer_provider: TracerProvider | None = None


def configure_tracing(app: Any, engine: Any) -> trace.Tracer:
    """Configure OTLP tracing when an endpoint is set and instrument app dependencies."""
    global _tracer_provider

    if _tracer_provider is None:
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
        if endpoint:
            provider = TracerProvider(
                resource=Resource.create({"service.name": "ticket-api"})
            )
            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
            )
            trace.set_tracer_provider(provider)
            _tracer_provider = provider

    FastAPIInstrumentor.instrument_app(app)
    SQLAlchemyInstrumentor().instrument(
        engine=engine,
        enable_commenter=False,
    )
    return trace.get_tracer("ticket-app")


class DailyMetricsTracker:
    """Thread-safe in-memory request and LLM metrics grouped by UTC day."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._days: dict[str, dict[str, Any]] = {}

    @staticmethod
    def day(now: datetime | None = None) -> str:
        return (now or datetime.now(UTC)).strftime("%Y-%m-%d")

    def _day_data(self, day: str) -> dict[str, Any]:
        if day not in self._days:
            self._days[day] = {
                "total_requests": 0,
                "error_count": 0,
                "latencies_ms": [],
                "llm_calls": 0,
                "llm_prompt_tokens": 0,
                "llm_completion_tokens": 0,
                "llm_total_tokens": 0,
                "llm_estimated_cost_usd": 0.0,
            }
        return self._days[day]

    def record_request(self, latency_ms: float, is_error: bool) -> None:
        day = self.day()
        with self._lock:
            data = self._day_data(day)
            data["total_requests"] += 1
            if is_error:
                data["error_count"] += 1
            data["latencies_ms"].append(max(0.0, latency_ms))

    def record_llm(
        self,
        *,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        model: str = DEFAULT_GROQ_MODEL,
    ) -> float:
        prompt = max(0, prompt_tokens)
        completion = max(0, completion_tokens)
        total = max(0, total_tokens)
        cost = estimate_groq_llm_cost(prompt, completion, model)
        day = self.day()
        with self._lock:
            data = self._day_data(day)
            data["llm_calls"] += 1
            data["llm_prompt_tokens"] += prompt
            data["llm_completion_tokens"] += completion
            data["llm_total_tokens"] += total
            data["llm_estimated_cost_usd"] += cost
        return cost

    @staticmethod
    def _p95(values: list[float]) -> float:
        if not values:
            return 0.0
        ordered = sorted(values)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return ordered[index]

    def summary(self) -> dict[str, Any]:
        day = self.day()
        with self._lock:
            data = self._day_data(day)
            latencies = list(data["latencies_ms"])
            avg_latency = (
                sum(latencies) / len(latencies) if latencies else 0.0
            )
            return {
                "date": day,
                "total_requests": data["total_requests"],
                "error_count": data["error_count"],
                "avg_latency_ms": round(avg_latency, 3),
                "p95_latency_ms": round(self._p95(latencies), 3),
                "llm_calls": data["llm_calls"],
                "llm_prompt_tokens": data["llm_prompt_tokens"],
                "llm_completion_tokens": data["llm_completion_tokens"],
                "llm_total_tokens": data["llm_total_tokens"],
                "llm_estimated_cost_usd": round(
                    data["llm_estimated_cost_usd"], 8
                ),
            }

    def reset(self) -> None:
        with self._lock:
            self._days.clear()


daily_metrics = DailyMetricsTracker()
