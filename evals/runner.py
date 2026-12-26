"""Evaluation runner for Deprecation Doctor detection and retrieval metrics."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.analyzer.ast_analyzer import analyze_code
from app.graph.store import GraphStore

ROOT_DIR = Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT_DIR / "evals" / "golden.jsonl"
RESULTS_DIR = ROOT_DIR / "evals" / "results"
DEFAULT_GRAPH_DB = ROOT_DIR / "data" / "graph.db"

TARGETS: dict[str, float] = {
    "detection_precision": 0.95,
    "detection_recall": 0.85,
    "replacement_accuracy": 0.90,
    "citation_validity": 1.00,
    "clean_false_positive_rate": 0.05,
}


def _git_commit_short() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            cwd=ROOT_DIR,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def load_golden_cases(path: Path = GOLDEN_PATH) -> list[dict[str, Any]]:
    """Read golden JSONL evaluation cases."""
    cases: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        cases.append(json.loads(raw))
    return cases


def _norm_replacement(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().lower().replace("`", "")


def evaluate_detection(
    cases: Sequence[dict[str, Any]],
    graph_db: Path = DEFAULT_GRAPH_DB,
) -> dict[str, Any]:
    """Run the AST analyzer + GraphStore across all golden cases without any LLM."""
    tp = 0
    fp = 0
    fn = 0
    replacement_ok = 0
    replacement_total = 0
    citations_valid = 0
    citations_total = 0
    clean_total = 0
    clean_with_confirmed = 0
    failing_cases: list[dict[str, Any]] = []

    with GraphStore(graph_db) as store:
        known_urls = store.list_known_urls()
        for case in cases:
            case_id = str(case["id"])
            library = str(case["library"])
            version = str(case["version"])
            code = str(case["code"])
            expected_list: list[dict[str, Any]] = list(case.get("expected", []))

            analysis = analyze_code(code)
            if not analysis.ok:
                failing_cases.append(
                    {
                        "id": case_id,
                        "library": library,
                        "version": version,
                        "reason": f"Analyzer error: {analysis.error}",
                    }
                )
                fn += len(expected_list)
                continue

            findings, _notes = store.check_symbols(analysis.symbols, library, version)
            confirmed = [f for f in findings if f.status != "possible"]

            # Deduplicate confirmed findings by (symbol, status) for case-level precision/recall.
            predicted_map: dict[tuple[str, str], Any] = {}
            for f in confirmed:
                predicted_map.setdefault((f.symbol, f.status), f)
                for cit in f.citations:
                    citations_total += 1
                    if cit.url in known_urls and cit.quote.strip():
                        citations_valid += 1

            expected_map = {(str(e["symbol"]), str(e["status"])): e for e in expected_list}

            if not expected_list:
                clean_total += 1
                if predicted_map:
                    clean_with_confirmed += 1

            case_tp = 0
            case_fp = 0
            case_fn = 0
            for key, exp in expected_map.items():
                if key in predicted_map:
                    case_tp += 1
                    pred = predicted_map[key]
                    exp_rep = _norm_replacement(exp.get("replacement"))
                    if exp_rep:
                        replacement_total += 1
                        if _norm_replacement(pred.replacement) == exp_rep:
                            replacement_ok += 1
                else:
                    case_fn += 1

            for key in predicted_map:
                if key not in expected_map:
                    case_fp += 1

            tp += case_tp
            fp += case_fp
            fn += case_fn

            if case_fp > 0 or case_fn > 0:
                failing_cases.append(
                    {
                        "id": case_id,
                        "library": library,
                        "version": version,
                        "expected": sorted(f"{s} ({st})" for s, st in expected_map),
                        "predicted": sorted(f"{s} ({st})" for s, st in predicted_map),
                    }
                )

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    rep_acc = replacement_ok / replacement_total if replacement_total > 0 else 1.0
    cit_valid = citations_valid / citations_total if citations_total > 0 else 1.0
    clean_fp_rate = clean_with_confirmed / clean_total if clean_total > 0 else 0.0

    metrics = {
        "detection_precision": round(precision, 4),
        "detection_recall": round(recall, 4),
        "replacement_accuracy": round(rep_acc, 4),
        "citation_validity": round(cit_valid, 4),
        "clean_false_positive_rate": round(clean_fp_rate, 4),
    }

    checks = {
        "detection_precision": precision >= TARGETS["detection_precision"],
        "detection_recall": recall >= TARGETS["detection_recall"],
        "replacement_accuracy": rep_acc >= TARGETS["replacement_accuracy"],
        "citation_validity": cit_valid >= TARGETS["citation_validity"],
        "clean_false_positive_rate": clean_fp_rate <= TARGETS["clean_false_positive_rate"],
    }

    now = datetime.now(UTC)
    return {
        "date": now.date().isoformat(),
        "generated_at": now.isoformat(),
        "commit": _git_commit_short(),
        "total_cases": len(cases),
        "libraries": sorted({str(c["library"]) for c in cases}),
        "counts": {"tp": tp, "fp": fp, "fn": fn, "clean_total": clean_total},
        "metrics": metrics,
        "targets": TARGETS,
        "passed": all(checks.values()),
        "checks": checks,
        "failing_cases": failing_cases,
    }


def write_results(report: dict[str, Any], results_dir: Path = RESULTS_DIR) -> Path:
    """Write evals/results/latest.json and a dated copy preserving existing retrieval metrics."""
    results_dir.mkdir(parents=True, exist_ok=True)
    latest_path = results_dir / "latest.json"
    if latest_path.exists():
        existing = json.loads(latest_path.read_text(encoding="utf-8"))
        for extra_key in ("retrieval", "llm_comparison"):
            if extra_key in existing and extra_key not in report:
                report[extra_key] = existing[extra_key]
    payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    latest_path.write_text(payload, encoding="utf-8")
    dated_path = results_dir / f"{report['date']}.json"
    dated_path.write_text(payload, encoding="utf-8")
    return latest_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Deprecation Doctor detection evals.")
    parser.add_argument("--golden", type=Path, default=GOLDEN_PATH)
    parser.add_argument("--graph-db", type=Path, default=DEFAULT_GRAPH_DB)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--fail-on-miss", action="store_true")
    parser.add_argument("--write", action="store_true", default=True)
    parser.add_argument("--no-write", dest="write", action="store_false")
    args = parser.parse_args(argv)

    cases = load_golden_cases(args.golden)
    report = evaluate_detection(cases, args.graph_db)

    if args.write:
        out = write_results(report, args.results_dir)
        print(f"Wrote {out}")

    print(f"Cases: {report['total_cases']} ({', '.join(report['libraries'])})")
    for name, value in report["metrics"].items():
        target = TARGETS[name]
        ok = "PASS" if report["checks"][name] else "MISS"
        print(f"  {name}: {value:.4f} (target {target:.2f}) [{ok}]")
    if report["failing_cases"]:
        print(f"Failing cases ({len(report['failing_cases'])}):")
        for fc in report["failing_cases"]:
            print(f"  - {fc}")

    if args.fail_on_miss and not report["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
