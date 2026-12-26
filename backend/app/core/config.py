"""Application configuration read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    env: str = "development"
    git_commit: str = "dev"
    gemini_api_key: str = ""
    llm_model: str = "gemini-3.1-flash-lite"
    llm_fallback_model: str = "gemini-3.8-flash"
    embedding_model: str = "gemini-embedding-2"
    daily_llm_limit: int = 200
    data_dir: Path = ROOT_DIR / "data"
    evals_results_path: Path = ROOT_DIR / "evals" / "results" / "latest.json"
    frontend_dist_dir: Path = ROOT_DIR / "frontend" / "dist"
    max_body_bytes: int = 65_536

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def graph_db_path(self) -> Path:
        return self.data_dir / "graph.db"

    @property
    def retrieval_db_path(self) -> Path:
        return self.data_dir / "retrieval.db"

    @property
    def manifest_path(self) -> Path:
        return self.data_dir / "manifest.json"


def _parse_int(raw: str | None, default: int) -> int:
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(0, value)


def load_settings() -> Settings:
    """Build immutable settings from the current process environment."""
    return Settings(
        env=os.getenv("APP_ENV", "development"),
        git_commit=os.getenv("RENDER_GIT_COMMIT", os.getenv("GIT_COMMIT", "dev")),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", "gemini-3.1-flash-lite"),
        llm_fallback_model=os.getenv("LLM_FALLBACK_MODEL", "gemini-3.8-flash"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-2"),
        daily_llm_limit=_parse_int(os.getenv("DAILY_LLM_LIMIT"), 200),
        data_dir=Path(os.getenv("DATA_DIR", str(ROOT_DIR / "data"))),
        evals_results_path=Path(
            os.getenv("EVALS_RESULTS_PATH", str(ROOT_DIR / "evals" / "results" / "latest.json"))
        ),
        frontend_dist_dir=Path(os.getenv("FRONTEND_DIST_DIR", str(ROOT_DIR / "frontend" / "dist"))),
    )
