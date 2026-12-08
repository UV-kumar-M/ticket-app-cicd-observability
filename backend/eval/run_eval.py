"""Offline evaluation for AI triage."""

from __future__ import annotations

import asyncio
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any

from app.ai import client as ai_client
from app.ai.prompt import TRIAGE_PROMPT_VERSION
from app.ai.triage import suggest_triage
from app.schemas import TriageRequest

VALID_CATEGORIES = {"it", "access", "billing", "hr", "facilities"}
VALID_PRIORITIES = {"low", "medium", "high", "critical"}


def score_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute evaluation metrics from per-ticket results."""
    total = len(results)
    valid = sum(1 for r in results if r.get("valid"))
    correct = sum(1 for r in results if r.get("category_match"))
    latencies = [float(r["latency_seconds"]) for r in results if "latency_seconds" in r]
    prompt_tokens = sum(int(r.get("prompt_tokens") or 0) for r in results)
    completion_tokens = sum(int(r.get("completion_tokens") or 0) for r in results)
    p95 = 0.0
    if latencies:
        ordered = sorted(latencies)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        p95 = ordered[index]
    validity_rate = (valid / total) if total else 0.0
    accuracy = (correct / total) if total else 0.0
    return {
        "total": total,
        "structured_output_validity": validity_rate,
        "category_accuracy": accuracy,
        "valid_count": valid,
        "correct_count": correct,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "mean_latency_seconds": (statistics.mean(latencies) if latencies else 0.0),
        "p95_latency_seconds": p95,
        "passes_validity_threshold": validity_rate >= 0.95,
        "passes_accuracy_threshold": accuracy >= 0.80,
    }


class _MeteringCompletions:
    def __init__(self, completions: Any, meter: dict[str, int]) -> None:
        self._completions = completions
        self._meter = meter

    async def create(self, **kwargs: Any) -> Any:
        response = await self._completions.create(**kwargs)
        usage = getattr(response, "usage", None)
        self._meter["prompt_tokens"] = self._meter.get("prompt_tokens", 0) + (
            getattr(usage, "prompt_tokens", 0) or 0
        )
        self._meter["completion_tokens"] = self._meter.get("completion_tokens", 0) + (
            getattr(usage, "completion_tokens", 0) or 0
        )
        return response


class _MeteringChat:
    def __init__(self, chat: Any, meter: dict[str, int]) -> None:
        self.completions = _MeteringCompletions(chat.completions, meter)


class _MeteringClient:
    def __init__(self, client: Any, meter: dict[str, int]) -> None:
        self.chat = _MeteringChat(client.chat, meter)


async def evaluate_ticket(ticket: dict[str, Any], meter: dict[str, int]) -> dict[str, Any]:
    payload = TriageRequest(title=ticket["title"], description=ticket["description"])
    meter["prompt_tokens"] = 0
    meter["completion_tokens"] = 0
    started = time.perf_counter()
    try:
        response = await suggest_triage(payload)
        latency = time.perf_counter() - started
        return {
            "id": ticket["id"],
            "expected_category": ticket["expected_category"],
            "latency_seconds": round(latency, 4),
            "prompt_tokens": meter["prompt_tokens"],
            "completion_tokens": meter["completion_tokens"],
            "valid": (
                response.category.value in VALID_CATEGORIES
                and response.priority.value in VALID_PRIORITIES
                and bool(response.suggested_reply.strip())
            ),
            "category_match": response.category.value == ticket["expected_category"],
            "predicted_category": response.category.value,
            "predicted_priority": response.priority.value,
        }
    except Exception as exc:  # noqa: BLE001
        latency = time.perf_counter() - started
        return {
            "id": ticket.get("id"),
            "expected_category": ticket.get("expected_category"),
            "latency_seconds": round(latency, 4),
            "prompt_tokens": meter["prompt_tokens"],
            "completion_tokens": meter["completion_tokens"],
            "valid": False,
            "category_match": False,
            "error": type(exc).__name__,
        }


async def run_eval(input_path: Path, output_path: Path | None = None) -> dict[str, Any]:
    client = ai_client.get_ai_client()
    if client is None:
        raise SystemExit("GROQ_API_KEY is not configured; cannot run a scored evaluation.")

    tickets = json.loads(input_path.read_text(encoding="utf-8"))
    model = ai_client.settings.groq_model
    original_get_ai_client = ai_client.get_ai_client
    results: list[dict[str, Any]] = []
    for ticket in tickets:
        meter: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0}
        ai_client.get_ai_client = lambda meter=meter, client=client: _MeteringClient(client, meter)
        try:
            results.append(await evaluate_ticket(ticket, meter))
        finally:
            ai_client.get_ai_client = original_get_ai_client

    report = {
        "prompt_version": TRIAGE_PROMPT_VERSION,
        "model": model,
        "results": results,
        "summary": score_results(results),
    }
    if output_path is not None:
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run offline AI triage evaluation.")
    parser.add_argument("--input", default="eval/synthetic_tickets.json")
    parser.add_argument("--output", default=None)
    args = parser.parse_args(argv)

    try:
        report = asyncio.run(run_eval(Path(args.input), Path(args.output) if args.output else None))
    except SystemExit as exc:
        print(str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"Evaluation failed: {type(exc).__name__}: {exc}")
        return 1

    print(json.dumps(report, indent=2))
    summary = report["summary"]
    ok = (
        summary["total"] == 20
        and summary["passes_validity_threshold"]
        and summary["passes_accuracy_threshold"]
        and not any(r.get("error") for r in report["results"])
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
