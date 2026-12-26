"""Retrieval comparison runner: BM25 vs Dense vs Hybrid (RRF) hit@5."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from app.retrieval.embeddings import Embedder, GeminiEmbedder
from app.retrieval.store import RetrievalStore, RetrievedChunk

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_QUESTIONS = ROOT_DIR / "evals" / "ask_questions.jsonl"
DEFAULT_RETRIEVAL_DB = ROOT_DIR / "data" / "retrieval.db"
DEFAULT_LATEST_JSON = ROOT_DIR / "evals" / "results" / "latest.json"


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


def _is_hit(chunks: list[RetrievedChunk], expected_terms: list[str]) -> bool:
    combined = "\n".join(f"{c.heading}\n{c.text}" for c in chunks).lower()
    return all(term.lower() in combined for term in expected_terms)


def run_retrieval_eval(
    *,
    questions_path: Path = DEFAULT_QUESTIONS,
    retrieval_db: Path = DEFAULT_RETRIEVAL_DB,
    embedder: Embedder,
    top_k: int = 5,
) -> dict[str, Any]:
    """Measure hit@k for BM25 only, dense only, and hybrid RRF on ask_questions.jsonl."""
    questions = [
        json.loads(line)
        for line in questions_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    bm25_hits = 0
    dense_hits = 0
    hybrid_hits = 0
    failures: list[dict[str, Any]] = []

    with RetrievalStore(retrieval_db) as store:
        for item in questions:
            q_text = str(item["question"])
            library = str(item["library"])
            version = str(item["version"])
            expected = [str(t) for t in item["expected_terms"]]
            q_vec = embedder.embed_query(q_text)

            b_res = store.search_bm25(q_text, library, version, top_k=top_k)
            d_res = store.search_dense(q_vec, library, version, top_k=top_k)
            h_res = store.search_hybrid(q_text, q_vec, library, version, top_k=top_k)

            b_ok = _is_hit(b_res, expected)
            d_ok = _is_hit(d_res, expected)
            h_ok = _is_hit(h_res, expected)
            bm25_hits += int(b_ok)
            dense_hits += int(d_ok)
            hybrid_hits += int(h_ok)
            if not h_ok:
                failures.append(
                    {
                        "id": item["id"],
                        "question": q_text,
                        "expected_terms": expected,
                        "bm25_hit": b_ok,
                        "dense_hit": d_ok,
                    }
                )

    total = len(questions)
    return {
        "total_questions": total,
        "top_k": top_k,
        "target_hit_at_5": 0.80,
        "bm25_hit_at_5": round(bm25_hits / total, 4) if total else 0.0,
        "dense_hit_at_5": round(dense_hits / total, 4) if total else 0.0,
        "hybrid_hit_at_5": round(hybrid_hits / total, 4) if total else 0.0,
        "failures": failures,
    }


def main() -> int:
    _load_dotenv_if_present()
    parser = argparse.ArgumentParser(description="Compare BM25, dense, and hybrid retrieval.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--retrieval-db", type=Path, default=DEFAULT_RETRIEVAL_DB)
    parser.add_argument("--update-latest", action="store_true", default=True)
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "")
    model = os.getenv("EMBEDDING_MODEL", "gemini-embedding-2")
    embedder = GeminiEmbedder(api_key=api_key, model_name=model, dim=768)

    result = run_retrieval_eval(
        questions_path=args.questions,
        retrieval_db=args.retrieval_db,
        embedder=embedder,
    )
    print(json.dumps(result, indent=2))

    if args.update_latest and DEFAULT_LATEST_JSON.exists():
        latest = json.loads(DEFAULT_LATEST_JSON.read_text(encoding="utf-8"))
        latest["retrieval"] = result
        DEFAULT_LATEST_JSON.write_text(json.dumps(latest, indent=2) + "\n", encoding="utf-8")
        print(f"Updated {DEFAULT_LATEST_JSON} with retrieval metrics.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
