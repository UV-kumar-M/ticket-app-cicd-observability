"""Knowledge-base relevance + latency evaluation.

Usage (from backend/):
  uv run python -m eval.kb_eval

Requires GEMINI_API_KEY and a built index (or will build one from DB).
Writes backend/eval/kb_eval_report.md.
"""

from __future__ import annotations

import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path

# Ensure app import works when run as module from backend/
from app.config import settings
from app.database import SessionLocal
from app.kb.store import get_kb_store
from app.models import User
from app.schemas import UserRole

QUERIES_PATH = Path(__file__).resolve().parent / "kb_queries.json"
REPORT_PATH = Path(__file__).resolve().parent / "kb_eval_report.md"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return ordered[int(k)]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def main() -> int:
    key = settings.gemini_api_key
    if key is None or not key.get_secret_value().strip():
        print("GEMINI_API_KEY is required for real-embedding evaluation.")
        return 2

    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    store = get_kb_store()
    db = SessionLocal()
    try:
        # ensure index exists
        store.ensure_indexed(db)
        # use an agent caller for navigability computation
        agent = db.query(User).filter(User.role == UserRole.AGENT.value).first()
        if agent is None:
            # fallback: synthetic caller-like object not needed; use first user
            agent = db.query(User).first()
        if agent is None:
            print("No users in DB. Run seed first.")
            return 2

        # warmup
        for q in queries[:3]:
            store.search(db, query=q["query"], exclude_ticket_id=None, caller=agent)

        per_query = []
        relevant = 0
        for q in queries:
            start = time.perf_counter()
            resp = store.search(db, query=q["query"], exclude_ticket_id=None, caller=agent)
            elapsed = (time.perf_counter() - start) * 1000
            titles = [item.title for item in resp.items]
            is_relevant = q["expected_title"] in titles
            if is_relevant:
                relevant += 1
            per_query.append({
                "id": q["id"],
                "topic": q["topic"],
                "query": q["query"],
                "expected_title": q["expected_title"],
                "top_titles": titles,
                "top_scores": [item.similarity for item in resp.items],
                "relevant": is_relevant,
                "latency_ms": round(elapsed, 2),
            })
            print(f"{q['id']} relevant={is_relevant} latency_ms={elapsed:.1f} top={titles[:1]}")

        # latency benchmark: 30 warm requests round-robin
        latencies: list[float] = []
        for i in range(30):
            q = queries[i % len(queries)]
            start = time.perf_counter()
            store.search(db, query=q["query"], exclude_ticket_id=None, caller=agent)
            latencies.append((time.perf_counter() - start) * 1000)

        p50 = percentile(latencies, 50)
        p95 = percentile(latencies, 95)
        collection_size = None
        try:
            collection_size = store._get_collection().count()
        except Exception:  # noqa: BLE001
            collection_size = "unknown"

        passed = relevant >= 7 and p95 < 1500
        report = f"""# KB Eval Report

- Run (UTC): {datetime.now(UTC).isoformat()}
- Model: {settings.gemini_embedding_model}
- Dimensions: {settings.gemini_embedding_dimensions}
- Collection size: {collection_size}
- Relevant: {relevant}/10 (threshold >= 7)
- Latency samples: {len(latencies)} warm requests
- p50: {p50:.2f} ms
- p95: {p95:.2f} ms (threshold < 1500 ms)
- Result: {"PASS" if passed else "FAIL"}

## Per-query results

| ID | Topic | Relevant | Top-1 title | Top-1 score | Latency ms |
|---|---|---:|---|---:|---:|
"""
        for r in per_query:
            top1 = (r["top_titles"][0] if r["top_titles"] else "")
            score1 = (r["top_scores"][0] if r["top_scores"] else "")
            report += f"| {r['id']} | {r['topic']} | {'yes' if r['relevant'] else 'no'} | {top1.replace('|','/')} | {score1} | {r['latency_ms']} |\n"

        report += "\n## Query details\n\n"
        for r in per_query:
            report += f"### {r['id']} - {r['topic']}\n"
            report += f"- Query: {r['query']}\n"
            report += f"- Expected: {r['expected_title']}\n"
            report += f"- Relevant: {'yes' if r['relevant'] else 'no'}\n"
            report += f"- Top titles: {', '.join(r['top_titles']) if r['top_titles'] else '(none)'}\n\n"

        REPORT_PATH.write_text(report, encoding="utf-8")
        print(f"Report written: {REPORT_PATH}")
        print(f"Relevant {relevant}/10, p50={p50:.1f}ms p95={p95:.1f}ms => {'PASS' if passed else 'FAIL'}")
        return 0 if passed else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
