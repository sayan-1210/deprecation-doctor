"""Unit tests for the evaluation harness."""

from __future__ import annotations

from pathlib import Path

from evals.runner import evaluate_detection, load_golden_cases, write_results


def test_pydantic_golden_eval_passes_targets(tmp_path: Path) -> None:
    cases = load_golden_cases()
    assert len(cases) >= 20
    report = evaluate_detection(cases)
    assert report["passed"] is True, report["failing_cases"]
    assert report["metrics"]["detection_precision"] >= 0.95
    assert report["metrics"]["detection_recall"] >= 0.85
    assert report["metrics"]["replacement_accuracy"] >= 0.90
    assert report["metrics"]["citation_validity"] == 1.0
    assert report["metrics"]["clean_false_positive_rate"] <= 0.05

    latest = write_results(report, tmp_path)
    assert latest.exists()
    assert (tmp_path / f"{report['date']}.json").exists()
