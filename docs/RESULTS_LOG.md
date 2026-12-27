# Results log

Every number in `README.md` comes from a command recorded here with its date and output summary.

## Fresh-clone verification (2026-12-27)

Cloned `https://github.com/sayan-1210/deprecation-doctor.git` into `%TEMP%\dd-fresh-verify` (`git clone --depth 1`, commit `c85019f`).

### Setup
- `python -m uv sync --frozen --group dev --group ingest` — exit 0, 72 packages installed (Python 3.12.1).
- `cd frontend && npm ci --legacy-peer-deps` — exit 0, 230 packages audited, `0 vulnerabilities`.

### Lint and type checks (`python tasks.py lint`)
- `uv run ruff check backend ingest evals tasks.py` — `All checks passed!`
- `uv run ruff format --check backend ingest evals tasks.py` — `54 files already formatted`
- `uv run mypy --strict backend/app` — `Success: no issues found in 26 source files`
- `npm run lint` (`eslint src`) — exit 0
- `npm run typecheck` (`tsc --noEmit`) — exit 0

### Tests (`python tasks.py test`)
- `uv run pytest --cov=app --cov-report=term-missing` — `50 passed, 1 warning in 7.22s`, **89.29%** total backend line coverage (gate: 85%).
  - `backend/app/analyzer/ast_analyzer.py`: 96%
  - `backend/app/graph/status.py`: 100%
  - `backend/app/graph/store.py`: 96%
  - `backend/app/retrieval/store.py`: 90%
  - `backend/app/llm/verifier.py`: 94%
  - `backend/app/main.py`: 86% (before `frontend/dist` was built; 90% when `frontend/dist` exists)
  - `backend/app/cli.py`: 83%
  - `backend/app/core/redact.py`: 100%
  - `backend/app/core/rate_limit.py`: 87%
  - `backend/app/core/cache.py`: 93%
  - `backend/app/llm/client.py`: 64% (Gemini network wrapper lines not hit by offline tests)
  - `backend/app/retrieval/embeddings.py`: 57% (Gemini network wrapper lines not hit by offline tests)
  - Third-party warning: `StarletteDeprecationWarning` from `fastapi/testclient.py:1`.
- `npm run test` (`vitest run`) — `1 passed (1)`, `5 passed (5)` in `3.40s`.

### Subsequent test run after adding `backend/tests/unit/test_core.py` (2026-12-27)
- `pytest --cov=app --cov-report=term-missing` — `54 passed, 1 warning in 5.84s`, **89.96%** total backend line coverage (`cache.py`: 96%, `rate_limit.py`: 98%, `redact.py`: 100%).

### Build (`python tasks.py build`)
- `npm run build` (`tsc --noEmit && vite build`) — exit 0, 33 modules:
  - `dist/index.html`: `0.42 kB` (gzip `0.28 kB`)
  - `dist/assets/index-Co2TCkI4.css`: `5.94 kB` (gzip `1.77 kB`)
  - `dist/assets/index-DxRgsOwz.js`: `239.07 kB` (gzip `74.18 kB`)

### Detection evaluation (`uv run python -m evals.runner --fail-on-miss --no-write`)
- Exit 0 on 80 cases (`numpy`, `pandas`, `pydantic`, `sqlalchemy`):
  - `detection_precision`: `0.9828` (target `0.95`) — PASS
  - `detection_recall`: `1.0000` (target `0.85`) — PASS
  - `replacement_accuracy`: `1.0000` (target `0.90`) — PASS
  - `citation_validity`: `1.0000` (target `1.00`) — PASS
  - `clean_false_positive_rate`: `0.0357` (target `0.05`) — PASS
  - Failing case (1): `np-18` (`numpy 1.23.5`, expected `[]`, predicted `['numpy.float (deprecated)']`).

### Retrieval evaluation and LLM-alone baseline (`evals/results/latest.json`, 2026-12-26)
- `python -m evals.retrieval_eval` (25 questions, `top_k=5`, `data/retrieval.db` with 278 chunks):
  - `bm25_hit_at_5`: `1.0000` (25/25)
  - `dense_hit_at_5`: `1.0000` (25/25)
  - `hybrid_hit_at_5`: `1.0000` (25/25)
- `python -m evals.compare_llm_alone --per-library 4` (16-case stratified sample, 4 per library; model `gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`):
  - Graph pipeline: precision `1.0000`, recall `1.0000`, clean FP rate `0.0000`
  - LLM alone: precision `0.4615`, recall `0.6667`, clean FP rate `0.3750` (6 TP, 7 FP, 3 FN across 8 clean and 8 issue snippets)

## Local latency and memory micro-benchmark (2026-12-27)
Command: Python `time.perf_counter` + `tracemalloc` opening `data/graph.db` and `data/retrieval.db`, 50 warm `analyze_code` + `GraphStore.check_symbols` iterations on a Pydantic snippet, 20 `RetrievalStore.search_hybrid` iterations with a 768-dim `FakeEmbedder` vector:
- `db_open_ms`: `9.35 ms`
- `graph_check_p50_ms`: `5.61 ms`, `p95`: `8.841 ms` (3 findings)
- `hybrid_search_p50_ms`: `5.092 ms`, `p95`: `34.454 ms`
- `traced_mem_after_open_kb`: `2.7 KB`
- `traced_peak_kb`: `326.5 KB` (Python allocations for open + slice + search; excludes interpreter/NumPy baseline RSS)
- `data/graph.db`: `192,512 bytes` (188 KB)
- `data/retrieval.db`: `1,830,912 bytes` (1.79 MB)

## Live deployment verification (`https://deprecation-doctor.onrender.com`, 2026-12-27)
- `GET /health` (cold start): HTTP `200`, `33797.3 ms`, `{"status": "ok", "commit": "9cb5c1635430acfb858263751259907b4640af37"}`
- `POST /api/check` (warm, `pydantic 2.14.4`, `User.dict()`): HTTP `200`, `1402.1 ms`, `degraded: false`, returned `pydantic.BaseModel.dict` (`deprecated`) + verified `model_dump()` suggestion.
- `POST /api/ask` (warm, `pandas 3.1.2`, `DataFrame.append`): HTTP `200`, `1545.7 ms`, `found: true`, 1 verified citation (`https://pandas.pydata.org/docs/whatsnew/v2.0.0.html`).

Note: Render is serving commit `9cb5c16` because `autoDeployTrigger: checksPass` runs after CI finishes; the code matches the deployed behaviour verified above (`0bb46e5` and `c85019f` only touched docs, dead symbols, and an empty commit).

## Security scans (2026-12-27)
- `gitleaks detect --source=. --no-banner --redact`: `10 commits scanned`, `no leaks found`.
- `pip-audit`: `No known vulnerabilities found` (`deprecation-doctor` skipped as local package).
- `npm audit --audit-level=high` (in `frontend/`): `found 0 vulnerabilities` (230 packages).
- `bandit -r backend/app ingest -c pyproject.toml` (4,238 LOC): `No issues identified`.
- GitHub Actions CI run `52145508442` (`c85019f`): `Docker build and Trivy scan` (`exit-code: 1`, `ignore-unfixed: true`, `HIGH,CRITICAL`), `Backend lint, types, tests`, `Frontend lint, types, tests, build`, and `Secret scan (gitleaks)` all `success`.
- GitHub CodeQL run `52145508403` (`c85019f`): `Analyze (python)` and `Analyze (javascript-typescript)` both `success`.
