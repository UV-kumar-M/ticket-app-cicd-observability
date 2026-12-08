"""Unit tests for offline evaluation scoring (no network)."""

from __future__ import annotations

from eval.run_eval import score_results


def test_score_results_computes_metrics_and_thresholds() -> None:
    results = [
        {"valid": True, "category_match": True, "latency_seconds": 0.5, "prompt_tokens": 10, "completion_tokens": 5},
        {"valid": True, "category_match": True, "latency_seconds": 0.7, "prompt_tokens": 20, "completion_tokens": 8},
        {"valid": True, "category_match": False, "latency_seconds": 1.2, "prompt_tokens": 30, "completion_tokens": 10},
        {"valid": False, "category_match": False, "latency_seconds": 2.0, "prompt_tokens": 40, "completion_tokens": 12},
    ]
    summary = score_results(results)
    assert summary["total"] == 4
    assert summary["valid_count"] == 3
    assert summary["correct_count"] == 2
    assert summary["structured_output_validity"] == 0.75
    assert summary["category_accuracy"] == 0.5
    assert summary["prompt_tokens"] == 100
    assert summary["completion_tokens"] == 35
    assert summary["total_tokens"] == 135
    assert summary["mean_latency_seconds"] == 1.1
    assert summary["p95_latency_seconds"] == 2.0
    assert summary["passes_validity_threshold"] is False
    assert summary["passes_accuracy_threshold"] is False


def test_score_results_passes_thresholds_at_target() -> None:
    results = []
    # 19 valid+correct, 1 valid but wrong category => 100% validity, 95% accuracy
    for i in range(19):
        results.append({"valid": True, "category_match": True, "latency_seconds": 0.1, "prompt_tokens": 1, "completion_tokens": 1})
    results.append({"valid": True, "category_match": False, "latency_seconds": 0.2, "prompt_tokens": 1, "completion_tokens": 1})
    summary = score_results(results)
    assert summary["structured_output_validity"] == 1.0
    assert summary["category_accuracy"] == 0.95
    assert summary["passes_validity_threshold"] is True
    assert summary["passes_accuracy_threshold"] is True
