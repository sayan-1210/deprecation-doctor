# Deprecation Doctor

> Paste Python code. Find what's deprecated or removed in your library version, with sources.

[![CI](https://github.com/sayan-1210/deprecation-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/sayan-1210/deprecation-doctor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Live demo:** *Pending Render Blueprint setup* (see `docs/PROGRESS.md` → **Needs me**; free Render instances sleep after 15 minutes, so the first load can take about a minute).

![Deprecation Doctor mobile view showing verified diff](docs/screenshots/check-mobile-360.png)

## Why

Developers routinely copy snippets from older tutorials or LLM outputs that call deprecated or removed Python APIs. General-purpose LLMs can hallucinate deprecations or miss version boundaries. Deprecation Doctor separates facts from wording: a verified local symbol graph decides whether an API is removed, deprecated, legacy, or possibly affected — and the LLM only explains the graph's findings and drafts an updated snippet that is re-verified statically.

## Features

- **Check code:** Paste Python, select a library and target version, and get line-numbered findings (`removed`, `deprecated`, `legacy`, or dashed `possible` when the receiver type is unknown), replacements, short explanations, verbatim official quotes, source links, and an AST-verified line diff labeled *AI suggestion, review before use*.
- **Ask the docs:** Ask a question about one library version; answers are grounded strictly in retrieved official documentation chunks with verified HTTPS citations, or state clearly when not found.
- **Eval dashboard (`/evals`):** Serves the latest committed real results from `evals/results/latest.json`.
- **Offline CI reviewer CLI:** `python -m app.cli check <paths> --library pydantic --version 2.14.4` (and GitHub Action `.github/workflows/deprecation-check.yml`) — uses no LLM and no secrets.
- **Graceful degraded mode:** If retrieval or the Gemini API is unavailable or over quota, `/api/check` still returns verified symbol-graph findings with a clear notice.

## Supported libraries and versions

Populated from PyPI into [`data/manifest.json`](data/manifest.json) (generated 2026-12-26):

| Library | Versions | Latest | Graph symbols | Graph edges |
|---|---|---|---:|---:|
| `pydantic` | 1.10.27, 2.6.4 – 2.14.4 | `2.14.4` | 74 | 102 |
| `pandas` | 1.4.4, 1.5.3, 2.0.3 – 3.1.2 | `3.1.2` | 60 | 75 |
| `numpy` | 1.23.5, 1.25.2, 1.26.4, 2.0.2 – 2.5.5 | `2.5.5` | 45 | 72 |
| `sqlalchemy` | 1.4.54, 2.0.59, 2.1.10 | `2.1.10` | 82 | 88 |

## How it works

```mermaid
flowchart LR
    A["Python snippet"] --> B["AST analyzer (ast.parse only)"]
    B --> C["Read-only symbol graph (data/graph.db)"]
    C --> D["Hybrid SQLite retrieval (FTS5 BM25 + NumPy cosine + RRF)"]
    D --> E["Gemini LLM (explanations + suggested code)"]
    E --> F["Verifier (citation URL check + re-analyze diff)"]
    F --> G["Response"]
```

- **Facts come from data, wording comes from the LLM.** `data/graph.db` (188 KB) decides lifecycle status (`removed_in <= V` → `deprecated_in <= V` → `legacy_in <= V`).
- **Zero external vector database.** `data/retrieval.db` (1.79 MB, 278 chunks) stores SQLite FTS5 BM25 indexes alongside L2-normalized `float32` Gemini embeddings (`gemini-embedding-2`, 768 dims), queried with NumPy cosine similarity and fused with Reciprocal Rank Fusion (RRF), opened strictly read-only (`?mode=ro`) to fit comfortably inside Render's 512 MB RAM free tier.

## Evaluation

Latest results from [`evals/results/latest.json`](evals/results/latest.json) (date `2026-12-26`, 80 golden cases: 60 dev, 20 held-out, 20 per library; see honest analysis in [`docs/EVAL_NOTES.md`](docs/EVAL_NOTES.md)):

| Metric | Score | Target | Status |
|---|---:|---:|---|
| Detection precision (confirmed) | `0.9828` | `>= 0.95` | PASS |
| Detection recall | `1.0000` | `>= 0.85` | PASS |
| Replacement accuracy | `1.0000` | `>= 0.90` | PASS |
| Citation validity | `1.0000` | `1.00` | PASS |
| Clean snippets with confirmed finding | `0.0357` | `<= 0.05` | PASS |

### Retrieval comparison (25 questions, `hit@5`, target `>= 0.80`)

| Method | `hit@5` |
|---|---:|
| BM25 only (SQLite FTS5) | `1.0000` (25/25) |
| Dense only (`gemini-embedding-2` + NumPy) | `1.0000` (25/25) |
| Hybrid (RRF fusion) | `1.0000` (25/25) |

### Graph pipeline vs LLM alone (16-case stratified sample, 4 per library)

| Approach | Precision | Recall | Clean FP rate |
|---|---:|---:|---:|
| Graph pipeline (`ast.parse` + `data/graph.db`) | `1.0000` | `1.0000` | `0.0000` |
| LLM alone (`gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`) | `0.4615` | `0.6667` | `0.3750` |

## Quick start

Requires Python 3.12, `uv`, and Node.js LTS. (On Windows without `make`, use `python tasks.py <target>`.)

```bash
git clone https://github.com/sayan-1210/deprecation-doctor.git
cd deprecation-doctor
cp .env.example .env   # optionally set GEMINI_API_KEY (free tier, no billing)
python tasks.py setup
python tasks.py build
python tasks.py dev    # serves API on http://127.0.0.1:8000
```

To rebuild committed data artifacts offline (requires `GEMINI_API_KEY` for `ingest.indexer`):

```bash
uv run --group ingest python -m ingest
uv run --group ingest python -m ingest.indexer
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | *(empty)* | Free-tier Gemini API key for explanations, `/api/ask`, and offline indexing |
| `LLM_MODEL` | `gemini-3.1-flash-lite` | Primary Gemini model for explanations & Ask |
| `LLM_FALLBACK_MODEL` | `gemini-3.8-flash` | Fallback model on transient 429/5xx errors |
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding model (768 dims) matching `data/retrieval.db` |
| `DAILY_LLM_LIMIT` | `200` | Global 24-hour LLM request budget |
| `APP_ENV` | `development` | Set to `production` to disable `/docs`, `/redoc`, `/openapi.json` |
| `LIVE_URL` | *(empty)* | Deployed URL used by `.github/workflows/weekly.yml` |

## API

- `POST /api/check` — `{"code": str (1..20000), "library": str, "version": str}`
- `POST /api/ask` — `{"question": str (3..500), "library": str, "version": str}`
- `GET /api/libraries` — supported libraries and versions from `data/manifest.json`
- `GET /api/evals` — contents of `evals/results/latest.json`
- `GET /health` — `{"status": "ok", "commit": "..."}` (no external calls)

Limits: 64 KB body cap, 5 POST requests/min and 30/day per IP, same-origin only (no CORS).

## Use it in your pull requests

```bash
uv run python -m app.cli check src/ --library pydantic --version 2.14.4 --fail-on removed
```

`.github/workflows/deprecation-check.yml` runs automatically on Python PR changes with read-only permissions, emitting `::warning` annotations and a job summary without any LLM or secrets.

## Testing

```bash
python tasks.py lint      # ruff check, ruff format --check, mypy --strict, eslint, tsc --noEmit
python tasks.py test      # pytest (coverage gate 85%) + vitest
python tasks.py security  # bandit, pip-audit, npm audit --audit-level=high
uv run python -m evals.runner --fail-on-miss
```

## Security

- User code is untrusted text parsed strictly with `ast.parse` — never executed, imported, or passed to subprocesses.
- Read-only SQLite databases (`?mode=ro`) with parameterised queries (`json_each(?)` for lists).
- Secret redaction before LLM calls; strict CSP, HSTS, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- See [`SECURITY.md`](SECURITY.md), [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md), and [`docs/SECURITY_LOG.md`](docs/SECURITY_LOG.md).

## Privacy

- When checking code or asking questions, snippets (after regex secret redaction) are sent to Google's Gemini API, which may use free-tier input to improve its products. Do not paste secrets or private code.
- Server logs record only route, library, version, input length, HTTP status, elapsed time, and finding count — never snippet text or questions.

## Limitations

- Covers 4 libraries (`pydantic`, `pandas`, `numpy`, `sqlalchemy`) and their most common documented migrations, not every internal API.
- Static single-file analysis cannot resolve dynamic types, runtime monkey-patching, or cross-file imports; unknown receivers are labeled `possible`.
- `evals/golden.jsonl` case `np-18` checks `np.float(1)` at `numpy 1.23.5` with `expected: []`, while NumPy officially deprecated `np.float` in `1.20` (removed in `1.24`). We kept the golden set untouched and report the real `0.9828` precision.
- The 25 retrieval evaluation questions are direct migration lookups, so BM25, dense, and hybrid all tie at `1.0000`.
- Free-tier Gemini API latency and occasional 503/429 spikes apply; `/api/check` degrades gracefully to graph-only findings.
- GitHub may pause the scheduled `.github/workflows/weekly.yml` workflow in inactive repositories.

## Project structure

```
backend/app/    FastAPI API, AST analyzer, read-only graph & retrieval stores, LLM & verifier, CLI
backend/tests/  unit, integration, and T1-T15 security tests
ingest/         offline allowlisted fetcher, safe wheel extractor, Griffe diff, merger, indexer
evals/          golden set (80 cases), ask questions (25), runners, committed results
frontend/       React + TypeScript + Vite + plain CSS (no UI kit)
data/           committed read-only graph.db, retrieval.db, manifest.json, overrides.yaml
.github/        CI, CodeQL, Dependabot, weekly checks, PR deprecation reviewer
docs/           PRD, architecture, threat model, roadmap, eval notes, security log
```

## Data sources and attribution

See [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md).

## License

MIT © 2026 Sayan Paul — see [`LICENSE`](LICENSE).
