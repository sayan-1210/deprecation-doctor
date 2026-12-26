"""Unit tests for the health endpoint, configuration, and security headers."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings, load_settings
from app.main import CSP_HEADER, create_app


def test_health_returns_ok_and_headers() -> None:
    cfg = Settings(env="production", git_commit="abc1234")
    client = TestClient(create_app(cfg))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "commit": "abc1234"}
    assert response.headers["Content-Security-Policy"] == CSP_HEADER
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "max-age=" in response.headers["Strict-Transport-Security"]


def test_docs_disabled_in_production() -> None:
    cfg = Settings(env="production")
    client = TestClient(create_app(cfg))

    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_load_settings_handles_invalid_limit(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DAILY_LLM_LIMIT", "not-a-number")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "deadbeef")

    cfg = load_settings()

    assert cfg.is_production is True
    assert cfg.daily_llm_limit == 200
    assert cfg.git_commit == "deadbeef"
    assert cfg.graph_db_path.name == "graph.db"
    assert cfg.retrieval_db_path.name == "retrieval.db"
    assert cfg.manifest_path.name == "manifest.json"
