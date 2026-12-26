"""Compare the verified graph pipeline against an LLM-alone baseline (within free-tier quota)."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from evals.runner import evaluate_detection, load_golden_cases

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_LATEST_JSON = ROOT_DIR / "evals" / "results" / "latest.json"
CACHE_PATH = ROOT_DIR / "downloads" / "llm_alone_cache.json"


class _LLMBaselineFinding(BaseModel):
    symbol: str
    status: str


class _LLMBaselineOutput(BaseModel):
    findings: list[_LLMBaselineFinding] = Field(default_factory=list)


def _load_dotenv_if_present() -> None:
    env_file = ROOT_DIR / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _stratified_sample(cases: list[dict[str, Any]], per_library: int) -> list[dict[str, Any]]:
    by_lib: dict[str, list[dict[str, Any]]] = {}
    for c in cases:
        by_lib.setdefault(str(c["library"]), []).append(c)
    sample: list[dict[str, Any]] = []
    for lib in sorted(by_lib):
        items = by_lib[lib]
        issues = [i for i in items if i.get("expected")]
        clean = [i for i in items if not i.get("expected")]
        chosen = issues[: max(1, per_library - 2)] + clean[:2]
        sample.extend(chosen[:per_library])
    return sample


def main() -> int:
    _load_dotenv_if_present()
    parser = argparse.ArgumentParser(description="Compare graph pipeline vs LLM alone.")
    parser.add_argument("--per-library", type=int, default=4)
    parser.add_argument("--update-latest", action="store_true", default=True)
    args = parser.parse_args()

    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY", "")
    model = os.getenv("LLM_MODEL", "gemini-3.1-flash-lite")
    fallback = os.getenv("LLM_FALLBACK_MODEL", "gemini-3.8-flash")
    models = [model] + ([fallback] if fallback and fallback != model else [])
    client = genai.Client(api_key=api_key)

    cache: dict[str, Any] = {}
    if CACHE_PATH.exists():
        cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))

    all_cases = load_golden_cases()
    sample = _stratified_sample(all_cases, args.per_library)
    graph_report = evaluate_detection(sample)

    tp = fp = fn = clean_total = clean_fp = 0
    for case in sample:
        cid = str(case["id"])
        expected_map = {(str(e["symbol"]), str(e["status"])) for e in case.get("expected", [])}
        if cid in cache:
            predicted_items = cache[cid]
        else:
            prompt = (
                f"List deprecated, removed, or legacy APIs in {case['library']} "
                f"{case['version']} used in this snippet. Use canonical dotted names "
                f"(e.g. pydantic.BaseModel.dict, pandas.DataFrame.append, numpy.float, "
                f"sqlalchemy.Engine.execute). Status must be removed, deprecated, or legacy.\n"
                f"<code>\n{case['code']}\n</code>"
            )
            raw_text = ""
            last_err: Exception | None = None
            for m in models:
                for attempt in range(3):
                    try:
                        resp = client.models.generate_content(
                            model=m,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                temperature=0.0,
                                response_mime_type="application/json",
                                response_schema=_LLMBaselineOutput,
                                http_options=types.HttpOptions(timeout=25000),
                            ),
                        )
                        raw_text = str(resp.text or "{}")
                        break
                    except Exception as exc:
                        last_err = exc
                        time.sleep(2.0 * (attempt + 1))
                if raw_text:
                    break
            if not raw_text:
                raise RuntimeError(f"LLM baseline failed for {cid}: {last_err}")
            parsed = _LLMBaselineOutput.model_validate_json(raw_text)
            predicted_items = [
                {"symbol": f.symbol, "status": f.status.lower()} for f in parsed.findings
            ]
            cache[cid] = predicted_items
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")
            time.sleep(0.5)

        pred_set = {(str(p["symbol"]), str(p["status"])) for p in predicted_items}
        if not expected_map:
            clean_total += 1
            if pred_set:
                clean_fp += 1
        tp += len(expected_map & pred_set)
        fp += len(pred_set - expected_map)
        fn += len(expected_map - pred_set)

    llm_precision = tp / (tp + fp) if (tp + fp) else 1.0
    llm_recall = tp / (tp + fn) if (tp + fn) else 1.0
    llm_clean_fp = clean_fp / clean_total if clean_total else 0.0

    comparison = {
        "model": model,
        "sample_size": len(sample),
        "graph_pipeline": {
            "precision": graph_report["metrics"]["detection_precision"],
            "recall": graph_report["metrics"]["detection_recall"],
            "clean_false_positive_rate": graph_report["metrics"]["clean_false_positive_rate"],
        },
        "llm_alone": {
            "precision": round(llm_precision, 4),
            "recall": round(llm_recall, 4),
            "clean_false_positive_rate": round(llm_clean_fp, 4),
            "counts": {"tp": tp, "fp": fp, "fn": fn, "clean_total": clean_total},
        },
    }
    print(json.dumps(comparison, indent=2))
    if args.update_latest and DEFAULT_LATEST_JSON.exists():
        latest = json.loads(DEFAULT_LATEST_JSON.read_text(encoding="utf-8"))
        latest["llm_comparison"] = comparison
        DEFAULT_LATEST_JSON.write_text(json.dumps(latest, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
