# Roadmap

## Completed
- Repository setup, lockfiles (`uv.lock`, `frontend/package-lock.json`), CI, CodeQL, Dependabot, `LICENSE`, `SECURITY.md`.
- Static AST analyzer (`ast.parse` only) and version status rule.
- Offline ingestion pipeline (`ingest/`) and read-only `data/graph.db` for `pydantic`, `pandas`, `numpy`, and `sqlalchemy`.
- Offline CLI reviewer (`python -m app.cli check`) and PR workflow (`.github/workflows/deprecation-check.yml`).
- Evaluation harness, 80-case golden set, 25 retrieval questions, and committed results in `evals/results/latest.json`.
- Read-only hybrid retrieval (`data/retrieval.db`: SQLite FTS5 BM25 + Gemini embeddings + NumPy cosine similarity + RRF).
- FastAPI API with Gemini structured output, verification, secret redaction, LRU cache, rate limiting, degraded mode, and security headers.
- React + TypeScript + Vite frontend (`Check code`, `Ask the docs`, `/evals`) with Vitest tests.
- Multi-stage Docker build, Render Blueprint (`render.yaml`), live smoke test (`scripts/smoke_test.py`), weekly check workflow.
- Live deployment at `https://deprecation-doctor.onrender.com` and `v1.0.0` release.

## Planned
- Automated LLM release-notes extraction during ingestion (with verbatim evidence check and hash caching).
- Automated Playwright end-to-end tests and axe accessibility checks in CI.
- Wider API coverage across the four libraries and additional Python libraries.
- Inline code formatting for backticked identifiers in excerpts and Ask responses (keeping text-only rendering).
- Broader retrieval eval set including paraphrased questions without exact symbol names.
- Raising wheel download limit handling for older large `pandas`/`numpy` binary wheels when no cp312 wheel exists.
