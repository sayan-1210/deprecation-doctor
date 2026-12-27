# Deprecation Doctor

[![CI](https://github.com/sayan-1210/deprecation-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/sayan-1210/deprecation-doctor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Live demo: https://deprecation-doctor.onrender.com (Render free tier; cold start measured at 33.8 s on 2026-12-27).

## What it does

Deprecation Doctor checks pasted Python code against a chosen library version (`pydantic`, `pandas`, `numpy`, or `sqlalchemy`). It reports deprecated, removed, legacy, and possible API usages with line numbers, replacements, verbatim quotes, and links to official documentation.

It also includes:
- **Ask the docs:** answers questions about one library version strictly from retrieved official documentation excerpts, dropping any unverified citation URL.
- **Eval dashboard (`/evals`):** renders `evals/results/latest.json`.
- **Offline CLI and PR reviewer:** `python -m app.cli check <paths> --library <lib> --version <ver>` runs with no LLM and no API keys, and `.github/workflows/deprecation-check.yml` runs it on changed Python files in pull requests.

## Why it exists

Older tutorials and LLM outputs still produce removed or deprecated Python calls (`BaseModel.dict()`, `DataFrame.append()`, `np.float`, `Engine.execute()`). Asking an LLM directly to find deprecations yields false positives on clean code and invented rules. Separating detection (deterministic AST analysis plus a verified symbol graph) from wording (LLM explanations and draft diffs verified before returning) keeps findings traceable to official sources.

## Screenshot

Captured from the live deployment (`https://deprecation-doctor.onrender.com`, 1280×800):

![Deprecation Doctor checking a Pydantic snippet](docs/img/check-code-desktop.png)

Mobile (360px) view: [`docs/img/check-code-mobile.png`](docs/img/check-code-mobile.png).

## How it works

```mermaid
flowchart LR
    A["Python snippet"] --> B["AST analyzer (ast.parse only)"]
    B --> C["Read-only symbol graph (data/graph.db)"]
    C --> D["Hybrid search (data/retrieval.db)"]
    D --> E["Gemini LLM (explanations + draft diff)"]
    E --> F["Verifier (citation URLs + re-analyze)"]
    F --> G["JSON response"]
```

- **Analyzer (`backend/app/analyzer/`):** parses text with `ast.parse` only, tracks import aliases, attribute chains, simple annotations, factory return types, and `BaseModel` subclasses. Unknown receivers are marked `possible`, never `confirmed`.
- **Symbol graph (`data/graph.db`, 188 KB, read-only):** 261 symbols and 337 edges across four libraries (`pydantic`: 74/102, `pandas`: 60/75, `numpy`: 45/72, `sqlalchemy`: 82/88), built from official doc overrides, wheel AST markers, and Griffe static diffs.
- **Hybrid retrieval (`data/retrieval.db`, 1.79 MB, read-only):** 278 official documentation chunks indexed with SQLite FTS5 BM25 and L2-normalized 768-dim `gemini-embedding-2` vectors, queried with NumPy cosine similarity and reciprocal rank fusion (RRF, `k=60`).
- **LLM and verifier (`backend/app/llm/`):** one Gemini call (`gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`) with secret redaction and structured JSON output. Unknown citation URLs are dropped, and `suggested_code` is omitted if it fails `ast.parse` or still contains confirmed `removed`/`deprecated` APIs. On LLM failure or quota exhaustion, `/api/check` degrades to graph-only findings with a notice.

## Results

All figures below are measured outputs logged in [`docs/RESULTS_LOG.md`](docs/RESULTS_LOG.md).

### Detection (80 golden cases: 60 dev, 20 held-out, 20 per library)

| Metric | Score | Target |
|---|---:|---:|
| Detection precision (confirmed) | 0.9828 | >= 0.95 |
| Detection recall | 1.0000 | >= 0.85 |
| Replacement accuracy | 1.0000 | >= 0.90 |
| Citation validity | 1.0000 | 1.00 |
| Clean snippets with confirmed finding | 0.0357 | <= 0.05 |

### Retrieval (`hit@5`, 25 questions, `data/retrieval.db`)

| Method | `hit@5` | Target |
|---|---:|---:|
| BM25 only (SQLite FTS5) | 1.0000 (25/25) | >= 0.80 |
| Dense only (`gemini-embedding-2` + NumPy) | 1.0000 (25/25) | >= 0.80 |
| Hybrid (RRF fusion) | 1.0000 (25/25) | >= 0.80 |

### Graph pipeline vs LLM alone (16-case stratified sample, 4 per library)

| Approach | Precision | Recall | Clean FP rate |
|---|---:|---:|---:|
| Graph pipeline (`ast.parse` + `data/graph.db`) | 1.0000 | 1.0000 | 0.0000 |
| LLM alone (`gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`) | 0.4615 | 0.6667 | 0.3750 |

### Latency and footprint

| Measurement | Observed value |
|---|---:|
| Open `graph.db` + `retrieval.db` (local) | 9.35 ms |
| Graph check `p50` / `p95` (50 warm runs, local) | 5.61 ms / 8.84 ms |
| Hybrid search `p50` / `p95` (20 runs, 768-dim fake query, local) | 5.09 ms / 34.45 ms |
| Traced Python peak memory (open + slice + search, local) | 326.5 KB |
| Live `GET /health` (Render cold start) | 33,797.3 ms |
| Live `POST /api/check` (warm, with Gemini) | 1,402.1 ms |
| Live `POST /api/ask` (warm, with Gemini) | 1,545.7 ms |

## Limitations and known failure cases

1. **Golden-set mismatch (`np-18`):** `evals/golden.jsonl` checks `np.float(1)` at `numpy 1.23.5` with `expected: []`, while NumPy officially deprecated `np.float` in `1.20` and removed it in `1.24`. The graph reports `numpy.float (deprecated)` and the golden set was left unchanged; precision is reported as `0.9828`.
2. **Direct retrieval questions saturate all three methods:** the 25 questions in `evals/ask_questions.jsonl` use direct migration wording, so BM25, dense, and hybrid all score `1.0000` and do not yet distinguish where hybrid beats BM25.
3. **Single-file static analysis:** cross-file imports, runtime monkey-patching, and dynamic `getattr` calls are not resolved. Unknown receivers are reported as `possible`.
4. **Skipped older large binary wheels during ingest:** `pandas==1.4.4` and `numpy==1.23.5` wheels exceeded the 15 MB download limit in `ingest/allowlist.py` because no `cp312` wheel existed for those older releases; their graph entries come from verified release-note overrides and newer wheels.
5. **Free-tier Gemini latency and 429/503 spikes:** during baseline evaluation and indexing, `gemini-3.1-flash-lite` returned transient 503/504 errors (falling back to `gemini-3.8-flash`), and `gemini-embedding-2` enforced a 30,000 tokens/minute free-tier cap.
6. **Literal backticks in UI text:** markdown backticks inside quoted documentation excerpts and Ask responses render as literal characters because everything is rendered as plain text (no HTML injection).
7. **Render free-tier cold start and ephemeral state:** idle instances sleep after 15 minutes (measured cold start 33.8 s), and the in-memory rate limiter and LRU cache reset on restart.

## Quickstart

Verified from a fresh clone on Python 3.12.1 and Node.js 20.12.1 (see [`docs/RESULTS_LOG.md`](docs/RESULTS_LOG.md)). Requires Python 3.12, `uv`, and Node.js LTS. On Windows without `make`, use `python tasks.py <target>`.

```bash
git clone https://github.com/sayan-1210/deprecation-doctor.git
cd deprecation-doctor
cp .env.example .env            # optional: add GEMINI_API_KEY for LLM and /api/ask
python -m uv sync --frozen --group dev --group ingest
cd frontend && npm ci --legacy-peer-deps && cd ..
python tasks.py lint
python tasks.py test
python tasks.py build
python tasks.py dev             # serves app and API on http://127.0.0.1:8000
```

Offline CLI reviewer (no API key required):

```bash
uv run python -m app.cli check path/to/code --library pydantic --version 2.14.4 --fail-on removed
```

## API examples

Captured directly from `https://deprecation-doctor.onrender.com` on 2026-12-27:

### `GET /health`
```json
{"status": "ok", "commit": "9cb5c1635430acfb858263751259907b4640af37"}
```

### `POST /api/check`
Request:
```json
{
  "code": "from pydantic import BaseModel\nclass User(BaseModel):\n    name: str\nUser(name=\"a\").dict()\n",
  "library": "pydantic",
  "version": "2.14.4"
}
```
Response (`200 OK`, `1402.1 ms`):
```json
{
  "findings": [
    {
      "line": 4,
      "symbol": "pydantic.BaseModel.dict",
      "status": "deprecated",
      "since": "2.0",
      "replacement": "model_dump",
      "explanation": "The 'dict()' method has been renamed to 'model_dump()' in Pydantic V2 to follow the new naming convention for model methods.",
      "citations": [
        {
          "title": "Pydantic V2 Migration Guide",
          "url": "https://pydantic.dev/docs/validation/latest/get-started/migration/",
          "quote": "`dict()` | `model_dump()`"
        }
      ]
    }
  ],
  "suggested_code": "from pydantic import BaseModel\nclass User(BaseModel):\n    name: str\nUser(name=\"a\").model_dump()",
  "degraded": false,
  "notices": []
}
```

### `POST /api/ask`
Request:
```json
{
  "question": "What replaces DataFrame.append in pandas 2.0?",
  "library": "pandas",
  "version": "3.1.2"
}
```
Response (`200 OK`, `1545.7 ms`):
```json
{
  "answer": "In pandas 2.0, the `DataFrame.append` method was removed. You should use `pandas.concat()` instead.",
  "citations": [
    {
      "title": "Pandas 2.0.0 What's New",
      "url": "https://pandas.pydata.org/docs/whatsnew/v2.0.0.html",
      "quote": "Removed deprecated `Series.append()`, `DataFrame.append()`, use `concat()` instead (GH 35407)"
    }
  ],
  "found": true
}
```

Other routes: `GET /api/libraries`, `GET /api/evals`. Limits: 64 KB max body, 5 POST/min and 30 POST/day per IP, global `DAILY_LLM_LIMIT` (default 200), same-origin only.

## Security summary

- Untrusted code is parsed only with `ast.parse`; downloaded wheels are verified by PyPI SHA-256, extracted with traversal/symlink/size guards, and never installed or imported.
- Read-only SQLite connections (`?mode=ro`) with parameterised queries (`?` and `json_each(?)`).
- Secret redaction runs before snippets or questions go to Gemini; free-tier Gemini input may be used by Google to improve its products, so do not submit secrets or private code.
- Request logs record route, library, version, input length, status, elapsed time, and finding count only.
- CSP, HSTS, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer` are set on responses; `/docs`, `/redoc`, and `/openapi.json` are disabled when `APP_ENV=production`.
- Latest scans (2026-12-27): `gitleaks` (0 leaks), `bandit` (0 issues across 4,238 LOC), `pip-audit` (no known vulnerabilities found), `npm audit --audit-level=high` (0 vulnerabilities), CI Docker build + Trivy (passed), CodeQL Python and JS/TS (passed). Full details: [`docs/security/audit-final.md`](docs/security/audit-final.md) and [`SECURITY.md`](SECURITY.md).

## Testing summary

- **Backend (`pytest`):** 54 passed (89.96% coverage; gate 85%) after adding `backend/tests/unit/test_core.py`; 50 passed (89.29%) on the fresh clone prior to that commit.
- **Frontend (`vitest`):** 5 passed (`eslint` and `tsc --noEmit` clean; `vite build` succeeds).
- **Evaluations:** `evals.runner --fail-on-miss` passes in CI with no API keys.
- **Not yet automated:** Playwright end-to-end tests and axe accessibility checks in CI (currently planned; see [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md)).

## Project structure

```
backend/app/    FastAPI server, AST analyzer, graph & retrieval stores, LLM client, verifier, CLI
backend/tests/  Unit, integration, and security tests (T1-T15)
ingest/         Offline allowlisted fetcher, wheel extractor, Griffe diff, merger, indexer
evals/          Golden set (80 cases), retrieval questions (25), runners, results
frontend/       React + TypeScript + Vite + plain CSS
data/           Read-only graph.db, retrieval.db, manifest.json, overrides.yaml, review_queue.json
scripts/        Deployment smoke test
.github/        CI, CodeQL, Dependabot, weekly checks, PR deprecation check
docs/           Technical docs, RESULTS_LOG.md, PR_REVIEW.md, security/, img/, learn/
```

## How this was built

This project was built with AI coding agents (Google Antigravity) under the author's direction. The author is reviewing the core modules and rewriting selected ones; see docs/learn/.

## Licence

MIT — see [`LICENSE`](LICENSE).
