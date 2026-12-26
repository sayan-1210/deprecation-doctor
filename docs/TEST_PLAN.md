# Test plan

Default tests run without network access or API keys.

## Implemented
- **Unit (`backend/tests/unit/`):**
  - AST analyzer: aliases, from-imports, attribute chains, factory/type inference, decorators, kwargs, nested `Config`, shadowing, `list.append` exclusion, user class exclusion, syntax errors, complexity and null-byte guards.
  - Status rule: exact, before, and after version boundaries for `removed`, `deprecated`, `legacy`, and upcoming notes.
  - Read-only `GraphStore` and CLI reviewer (`--format github`, `--fail-on removed`, clean output).
  - Ingestion: allowlist and redirect blocking, safe wheel extraction (zip-slip/absolute paths), AST source marker extraction, verbatim evidence substring check, HTML-to-Markdown conversion, chunking.
  - Retrieval: vector pack/unpack, FTS5 query sanitization, library/version filtering, BM25, dense, hybrid RRF with symbol boost, dimension mismatch error.
  - Evaluation harness: golden set loading, metric calculation, output writing.
  - Health endpoint, security headers, production docs disabling, config parsing.
- **Integration (`backend/tests/integration/test_api.py`):** All endpoints with injected fakes (`FakeLLMClient`, `FakeEmbedder`), caching, degraded mode when LLM fails, bad suggested code omission, unknown citation dropping, and HTTP 400/413/422/503 responses.
- **Security (`backend/tests/security/test_threat_model.py`):** Tests covering T1–T11, T14, and T15 from `docs/THREAT_MODEL.md`.
- **Frontend (`frontend/src/App.test.tsx`):** Vitest + Testing Library covering Check code, findings and diff, empty state, Ask the docs, `/evals`, and plain-text rendering of `<script>` tags.
- **Smoke (`scripts/smoke_test.py`):** Checks `/health`, security headers, `/docs` returning 404, `/api/libraries`, and `/api/check` against `LIVE_URL`.
- **CI (`.github/workflows/ci.yml`):** Backend lint (`ruff`), `mypy --strict`, `pytest` with coverage threshold (85%), key-free detection eval gate, `bandit`, `pip-audit`; frontend `eslint`, `tsc --noEmit`, `vitest`, `vite build`, `npm audit --audit-level=high`; `gitleaks`; Docker build and Trivy scan (fail on fixable HIGH/CRITICAL). Also CodeQL (`python`, `javascript-typescript`) and Dependabot (weekly).

## Planned
- Automated Playwright end-to-end tests in CI (keyboard-only navigation, 360px layout, Ask tab, Copy button).
- Automated axe accessibility checks in CI.
- Marked `@pytest.mark.live` integration test suite.
