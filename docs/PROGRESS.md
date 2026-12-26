# Progress

## Current phase
8 (code complete — waiting on user's **RENDER STEP** below to run live smoke test and tag v1.0.0)

## Tasks
- [x] Phase 0
- [x] Phase 1
- [x] Phase 2
- [x] Phase 3
- [x] Phase 4
- [x] Phase 5
- [x] Phase 6
- [x] Phase 7
- [ ] Phase 8 (workflows, Dockerfile, `render.yaml`, `scripts/smoke_test.py` complete; awaiting Render Blueprint deploy + `LIVE_URL`)
- [ ] Phase 9 (README, `docs/LAUNCH_POST.md` ready; awaiting `LIVE_URL`, manual weekly workflow run, and `v1.0.0` release tag)

## Needs me
**RENDER STEP** (only you can create the Render Blueprint and enter your key):
1. Open the Render dashboard → **New** → **Blueprint** → select `sayan-1210/deprecation-doctor`.
2. Render reads `render.yaml` (free plan, Docker runtime, no Qdrant vars). When prompted, enter `GEMINI_API_KEY`.
3. Once deployed, copy the live `https://...onrender.com` URL:
   - Set it in `.env` as `LIVE_URL=https://...`
   - Set GitHub repo variable `LIVE_URL`:
     `gh variable set LIVE_URL --body "https://..." -R sayan-1210/deprecation-doctor`
4. Reply: `Render is set up. Continue.` (I will run `scripts/smoke_test.py`, trigger the weekly workflow manually once, fill the live URL into `README.md` / `docs/LAUNCH_POST.md`, tag `v1.0.0`, and finalize `docs/LAUNCH_REPORT.md`.)

## Environment check
- `git`: 2.42.0.windows.2 (`user.name=sayan-1210`, `user.email=sayanpaul.8924@gmail.com`)
- `gh`: Plugin wrapper (`gh.cmd`) fails with missing `Get-FileHash`; system `C:\Program Files\GitHub CLI\gh.exe` v2.38.0 is installed and authenticated as `sayan-1210` (scopes: `gist, read:org, repo, workflow`)
- `python`: 3.12.1 (`sqlite3` 3.43.1 with FTS5 OK)
- `uv`: not installed yet (will install)
- `node`: v20.12.1, `npm`: 10.3.0
- `make`: not installed (providing `tasks.py` alongside `Makefile`)
- `docker`: not installed locally (Docker build & Trivy will run in CI)
- `gitleaks`: not installed locally (will try to install or run in CI)
- `.env` keys present: `GEMINI_API_KEY` (set), `LLM_MODEL` (set), `LLM_FALLBACK_MODEL` (set), `EMBEDDING_MODEL` (set), `DAILY_LLM_LIMIT` (set), `LIVE_URL` (empty); `QDRANT_URL` and `QDRANT_API_KEY` being removed per override.

## Log
- 2026-12-26: Read all spec docs, checked tools and `.env` variable names, applied Qdrant-to-SQLite override to docs and config.
- 2026-12-26: Phase 0 complete. `uv` 0.14.0 installed, `gitleaks` 8.30.1 installed, 72 Python packages locked in `uv.lock`. Quality gate: `ruff check` OK, `ruff format --check` OK (15 files), `mypy --strict backend/app` OK (9 files), `pytest` 3 passed / 97.06% coverage. Security audit: `gitleaks` staged scan 0 leaks, `bandit` 0 findings, `pip-audit` no findings. Repo created at `https://github.com/sayan-1210/deprecation-doctor`.
- 2026-12-26: Phase 1 complete. Implemented static AST analyzer (`backend/app/analyzer/`) and version status rule (`backend/app/graph/status.py`). Quality gate: `ruff check` OK, `ruff format --check` OK (22 files), `mypy --strict backend/app` OK (14 files), `pytest` 23 passed / 95.29% total coverage (`ast_analyzer.py` 94%, `status.py` 100%). Security audit: `bandit` 0 findings (1018 LOC). Also fixed CI gitleaks `GITHUB_TOKEN`, added `frontend/.gitkeep` for Docker, and scoped CodeQL to Python until Phase 6.
- 2026-12-26: Phase 2 complete. Built read-only `GraphStore`, `python -m app.cli check`, and offline `ingest/` pipeline (allowlist, safe wheel downloader, AST source markers, Griffe static diff, HTML-to-Markdown doc fetcher, verbatim quote verifier, atomic merge). Ingested Pydantic: 74 symbols, 102 edges (50 verified override edges, 0 rejected, 730 raw static wheel facts). All Pydantic seed cases detected by CLI. Quality gate: `ruff` OK, `mypy --strict` OK (16 files), `pytest` 30 passed / 93.87% coverage (`store.py` 94%). Security audit: `bandit` 0 issues (2680 LOC).
- 2026-12-26: Phase 3 complete. Added 20 verified Pydantic golden cases (15 dev, 5 held_out) in `evals/golden.jsonl` and `evals/runner.py`. Real Pydantic eval scores: precision 1.0000, recall 1.0000, replacement 1.0000, citation validity 1.0000, clean FP rate 0.0000 (saved to `evals/results/latest.json`). Added key-free eval gate to CI. Quality gate: `ruff` OK, `mypy --strict` OK, `pytest` 31 passed / 94.44% coverage. Security audit: `bandit` 0 issues.
- 2026-12-26: Phase 4 complete. Replaced Qdrant with read-only SQLite FTS5 BM25 + L2-normalized `float32` Gemini embeddings (`gemini-embedding-2`, 768 dims) + NumPy cosine similarity + RRF fusion in `data/retrieval.db` (33 Pydantic chunks, 268.0 KB). Fixed `gemini-embedding-2` batch API quirk (wrap each string in `types.Content`). Real Pydantic retrieval eval (7 questions): BM25 hit@5 0.8571, dense hit@5 1.0000, hybrid hit@5 1.0000. Quality gate: `ruff` OK, `mypy --strict` OK (18 files), `pytest` 33 passed / 90.81% coverage (`retrieval/store.py` 90%). Security audit: `bandit` 0 issues (3279 LOC).
- 2026-12-26: Phase 5 complete. Built FastAPI endpoints (`/api/check`, `/api/ask`, `/api/libraries`, `/api/evals`, `/health`), secret redaction, LRU cache, rate limiter (5/min, 30/day, global daily LLM cap), rightmost-XFF IP extraction, metadata-only logging, `GeminiLLMClient` with fallback & retries, `FakeLLMClient`, and post-LLM citation/code verifier. Integration and T1-T15 security suites pass. Quality gate: `ruff` OK, `mypy --strict` OK (26 files), `pytest` 50 passed / 89.41% coverage (`ast_analyzer.py` 96%, `graph/store.py` 95%, `retrieval/store.py` 90%, `llm/verifier.py` 94%). Security audit: `bandit` 0 issues (4221 LOC), `pytest backend/tests/security` 13 passed.
- 2026-12-26: Phase 6 complete. Built React + TypeScript + Vite frontend strictly following `docs/UI_SPEC.md` (plain CSS, light/dark, 760px max width, Check code + Ask the docs + `/evals`, LCS line diff with Copy button, `aria-live`, `Ctrl/Cmd+Enter`, 360px responsive, zero `dangerouslySetInnerHTML`). Upgraded `vitest` to `4.1.12` and switched `jsdom` to `happy-dom` (`npm audit`: 0 vulnerabilities). Quality gate: `ruff`/`mypy`/`eslint`/`tsc` OK, `pytest` 50 passed / 89.44% coverage, `vitest` 5 passed, `vite build` 239 kB JS + 5.9 kB CSS. Security audit: `bandit` 0 issues (4225 LOC), `npm audit` 0 findings. Re-enabled CodeQL `javascript-typescript`.
- 2026-12-26: Phase 7 complete. Ingested all 4 libraries (`pydantic`: 74 symbols/102 edges, `pandas`: 60/75, `numpy`: 45/72, `sqlalchemy`: 82/88; 132 verified override edges, 0 rejected). Built `data/retrieval.db` (278 chunks, 1.79 MB, SQLite FTS5 BM25 + `gemini-embedding-2` 768d float32 + NumPy cosine + RRF). Real 80-case golden eval: precision 0.9828, recall 1.0000, replacement 1.0000, citation validity 1.0000, clean FP rate 0.0357 (1 documented golden-set mismatch `np-18` in `docs/EVAL_NOTES.md`). Real 25-question retrieval eval: BM25 1.0000, dense 1.0000, hybrid 1.0000. Real 16-case Graph vs LLM-alone comparison: Graph 1.0000/1.0000/0.0000 vs LLM-alone 0.4615/0.6667/0.3750. Browser agent verified 1280px & 360px live UI flows (Check code, Ask the docs, `/evals`, zero console errors, zero horizontal overflow; saved `docs/screenshots/check-mobile-360.png`).
- 2026-12-26: Phase 8 code complete. Added `.github/workflows/weekly.yml` (no Qdrant), `.github/workflows/deprecation-check.yml`, `scripts/smoke_test.py`, updated `README.md`, `START_HERE.md`, and `docs/LAUNCH_POST.md`. Verified live attack probe 8/8 blocked, `bandit` 0 issues (4247 LOC), `ruff`/`mypy`/`eslint`/`tsc`/`pytest` (50 passed, 89.56%)/`vitest` (5 passed) all green. Waiting on user's **RENDER STEP** to run live smoke test and release `v1.0.0`.
