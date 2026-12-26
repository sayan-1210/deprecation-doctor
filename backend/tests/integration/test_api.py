"""Integration tests for all API endpoints, degraded mode, and LLM verification."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from ingest.extractors.release_notes import DocChunk
from ingest.indexer import build_retrieval_db

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.graph.store import GraphStore, create_graph_schema
from app.llm.client import AskCitationOutput, FakeLLMClient
from app.main import create_app
from app.retrieval.embeddings import FakeEmbedder
from app.retrieval.store import RetrievalStore


def _make_test_env(
    tmp_path: Path,
    *,
    llm_client: Any = None,
    retrieval_store: Any = None,
    rate_limiter: RateLimiter | None = None,
) -> tuple[TestClient, GraphStore, RetrievalStore | None]:
    graph_path = tmp_path / "graph.db"
    conn = sqlite3.connect(str(graph_path))
    create_graph_schema(conn)
    conn.execute(
        "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "pyd:mig",
            "pydantic",
            "2.0",
            "https://pydantic.dev/docs/validation/latest/get-started/migration/",
            "Pydantic V2 Migration Guide",
            "2026-12-26T00:00:00Z",
            "sha",
        ),
    )
    conn.execute(
        "INSERT INTO symbols VALUES (?, ?, ?, ?)",
        ("pydantic:pydantic.BaseModel.dict", "pydantic", "pydantic.BaseModel.dict", "method"),
    )
    edge_sql = (
        "INSERT INTO edges "
        "(symbol_id, type, version, target_path, source_id, evidence, extractor, confidence) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
    )
    conn.execute(
        edge_sql,
        (
            "pydantic:pydantic.BaseModel.dict",
            "deprecated_in",
            "2.0",
            None,
            "pyd:mig",
            "`dict()` | `model_dump()`",
            "override",
            1.0,
        ),
    )
    conn.execute(
        edge_sql,
        (
            "pydantic:pydantic.BaseModel.dict",
            "replaced_by",
            None,
            "model_dump",
            "pyd:mig",
            "`dict()` | `model_dump()`",
            "override",
            1.0,
        ),
    )
    conn.commit()
    conn.close()

    evals_file = tmp_path / "latest.json"
    evals_file.write_text(json.dumps({"metrics": {"detection_precision": 1.0}}), encoding="utf-8")

    manifest = {
        "libraries": {
            "pydantic": {"versions": ["1.10.26", "2.10.6"], "latest": "2.10.6"},
        }
    }

    r_store = retrieval_store
    embedder = FakeEmbedder(dim=32)
    if r_store is None:
        r_path = tmp_path / "retrieval.db"
        build_retrieval_db(
            output_path=r_path,
            chunks=[
                DocChunk(
                    chunk_id="c1",
                    library="pydantic",
                    version="2.0",
                    url="https://pydantic.dev/docs/validation/latest/get-started/migration/",
                    title="Pydantic V2 Migration Guide",
                    heading="BaseModel changes",
                    symbol_paths=["pydantic.BaseModel.dict"],
                    text="In Pydantic V2, dict() is deprecated and replaced by model_dump().",
                )
            ],
            embedder=embedder,
            cache_dir=tmp_path / "ecache",
        )
        r_store = RetrievalStore(r_path)

    g_store = GraphStore(graph_path)
    cfg = Settings(
        env="production",
        git_commit="testsha",
        evals_results_path=evals_file,
        frontend_dist_dir=tmp_path / "no_dist",
    )
    app = create_app(
        cfg,
        graph_store=g_store,
        retrieval_store=r_store,
        embedder=embedder,
        llm_client=llm_client if llm_client is not None else FakeLLMClient(),
        rate_limiter=rate_limiter or RateLimiter(per_minute=20, per_day=100, daily_llm_limit=50),
        manifest=manifest,
    )
    return TestClient(app), g_store, r_store


def test_libraries_evals_and_check_happy_path(tmp_path: Path) -> None:
    good_fix = (
        "from pydantic import BaseModel\nclass U(BaseModel):\n    a: int\nU(a=1).model_dump()\n"
    )
    llm = FakeLLMClient(suggested_code=good_fix)
    client, _, _ = _make_test_env(tmp_path, llm_client=llm)

    libs = client.get("/api/libraries")
    assert libs.status_code == 200
    assert libs.json()["libraries"]["pydantic"]["latest"] == "2.10.6"

    evals = client.get("/api/evals")
    assert evals.status_code == 200
    assert evals.json()["metrics"]["detection_precision"] == 1.0

    resp = client.post(
        "/api/check",
        json={
            "code": (
                "from pydantic import BaseModel\nclass U(BaseModel):\n    a: int\nU(a=1).dict()\n"
            ),
            "library": "pydantic",
            "version": "2.10.6",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["degraded"] is False
    assert data["suggested_code"] == good_fix
    assert len(data["findings"]) == 1
    assert data["findings"][0]["symbol"] == "pydantic.BaseModel.dict"
    assert data["findings"][0]["status"] == "deprecated"

    # Cached response returns identically.
    resp2 = client.post(
        "/api/check",
        json={
            "code": (
                "from pydantic import BaseModel\nclass U(BaseModel):\n    a: int\nU(a=1).dict()\n"
            ),
            "library": "pydantic",
            "version": "2.10.6",
        },
    )
    assert resp2.status_code == 200
    assert resp2.json() == data


def test_degraded_mode_when_llm_fails(tmp_path: Path) -> None:
    client, _, _ = _make_test_env(tmp_path, llm_client=FakeLLMClient(should_raise=True))
    resp = client.post(
        "/api/check",
        json={
            "code": (
                "from pydantic import BaseModel\nclass U(BaseModel):\n    a: int\nU(a=1).dict()\n"
            ),
            "library": "pydantic",
            "version": "2.10.6",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["degraded"] is True
    assert len(data["findings"]) == 1
    assert data["findings"][0]["symbol"] == "pydantic.BaseModel.dict"
    assert any("temporarily unavailable" in n for n in data["notices"])


def test_bad_suggested_code_and_unknown_citation_dropped(tmp_path: Path) -> None:
    still_bad = "from pydantic import BaseModel\nclass U(BaseModel):\n    a: int\nU(a=1).dict()\n"
    llm = FakeLLMClient(
        suggested_code=still_bad,
        extra_citations=[
            AskCitationOutput(
                title="Evil Fake",
                url="https://evil.example.com/fake",
                quote="Made up quote",
            )
        ],
    )
    client, _, _ = _make_test_env(tmp_path, llm_client=llm)

    check = client.post(
        "/api/check",
        json={
            "code": still_bad,
            "library": "pydantic",
            "version": "2.10.6",
        },
    )
    assert check.status_code == 200
    assert check.json()["suggested_code"] is None
    assert any("omitted" in n for n in check.json()["notices"])

    ask = client.post(
        "/api/ask",
        json={
            "question": "What replaces BaseModel dict?",
            "library": "pydantic",
            "version": "2.10.6",
        },
    )
    assert ask.status_code == 200
    assert ask.json()["citations"] == []
    assert ask.json()["found"] is False


def test_error_codes_400_413_422_503(tmp_path: Path) -> None:
    client, _, _ = _make_test_env(tmp_path, llm_client=FakeLLMClient(should_raise=True))

    # 400 invalid library
    r_bad = client.post(
        "/api/check",
        json={"code": "x=1", "library": "nonexistent", "version": "2.10.6"},
    )
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "bad_input"

    # 400 invalid version
    r_ver = client.post(
        "/api/check",
        json={"code": "x=1", "library": "pydantic", "version": "9.9.9"},
    )
    assert r_ver.status_code == 400
    assert r_ver.json()["error"]["code"] == "invalid_version"

    # 413 oversized body (>64 KB)
    r_big = client.post(
        "/api/check",
        content=b'{"code":"' + b"a" * 70_000 + b'","library":"pydantic","version":"2.10.6"}',
        headers={"Content-Type": "application/json"},
    )
    assert r_big.status_code == 413

    # 422 syntax error with line
    r_syn = client.post(
        "/api/check",
        json={"code": "def broken(\n", "library": "pydantic", "version": "2.10.6"},
    )
    assert r_syn.status_code == 422
    assert r_syn.json()["error"]["line"] == 1

    # 503 on /api/ask when LLM fails
    r_ask = client.post(
        "/api/ask",
        json={
            "question": "What replaces BaseModel dict?",
            "library": "pydantic",
            "version": "2.10.6",
        },
    )
    assert r_ask.status_code == 503
