# Deprecation Doctor

Static checker that flags deprecated, removed, and legacy Python APIs for a selected library version, with links and quotes from official documentation.

Live demo: https://deprecation-doctor.onrender.com (Render free tier; cold start takes about 30 to 60 seconds).

![Deprecation Doctor mobile view](docs/screenshots/check-mobile-360.png)

## What it does now

- **Check code:** Parses pasted Python with `ast.parse` (never executed), resolves symbols and basic scope types, checks them against a read-only SQLite symbol graph (`data/graph.db`), and returns line-numbered findings (`removed`, `deprecated`, `legacy`, or `possible` when the receiver type is unknown) with replacements, official doc quotes, and source links. When `GEMINI_API_KEY` is configured and within quota, one Gemini call adds short explanations and a suggested updated snippet shown as a line diff. The suggestion is re-parsed and re-checked against the graph before it is returned.
- **Degraded mode:** If retrieval or the LLM fails or hits quota, `/api/check` still returns graph findings with a notice.
- **Ask the docs:** Answers questions about one library version using chunks retrieved from `data/retrieval.db` (SQLite FTS5 BM25 + L2-normalized Gemini embeddings + NumPy cosine similarity + reciprocal rank fusion). Drops any citation whose URL was not in the retrieved chunks.
- **Eval dashboard (`/evals`):** Displays `evals/results/latest.json`.
- **CLI and PR check:** `python -m app.cli check <paths> --library <lib> --version <ver>` checks local files using only `data/graph.db` (no LLM, no keys). `.github/workflows/deprecation-check.yml` runs it on changed Python files in pull requests.

## Planned / not yet implemented

- Automated LLM release-notes extraction step inside `ingest/` (the substring verifier helper exists; facts currently come from wheel AST markers, Griffe static diffs, and `data/overrides.yaml`).
- Automated Playwright end-to-end and axe accessibility tests in CI (UI tests currently use Vitest and Testing Library).
- Expanding library coverage and symbol depth beyond the current four libraries and documented migrations.
- Formatted inline code rendering for backticks in documentation excerpts and Ask responses (currently rendered as plain text).

## Supported libraries and versions

Generated from PyPI into [`data/manifest.json`](data/manifest.json) on 2026-12-26:

| Library | Versions | Latest | Symbols | Edges |
|---|---|---|---:|---:|
| `pydantic` | 1.10.27, 2.6.4 – 2.14.4 | `2.14.4` | 74 | 102 |
| `pandas` | 1.4.4, 1.5.3, 2.0.3 – 3.1.2 | `3.1.2` | 60 | 75 |
| `numpy` | 1.23.5, 1.25.2, 1.26.4, 2.0.2 – 2.5.5 | `2.5.5` | 45 | 72 |
| `sqlalchemy` | 1.4.54, 2.0.59, 2.1.10 | `2.1.10` | 82 | 88 |

## Architecture

```mermaid
flowchart LR
    A["Python snippet"] --> B["AST analyzer (ast.parse)"]
    B --> C["Symbol graph (data/graph.db)"]
    C --> D["Hybrid search (data/retrieval.db)"]
    D --> E["Gemini LLM (explanations and draft diff)"]
    E --> F["Verifier (citation URLs + re-analyze)"]
    F --> G["JSON response"]
```

- `data/graph.db` (188 KB, read-only) decides status (`removed_in <= V`, then `deprecated_in <= V`, then `legacy_in <= V`).
- `data/retrieval.db` (1.79 MB, read-only) holds 278 official doc chunks with an FTS5 BM25 index and 768-dim `float32` `gemini-embedding-2` vectors queried with NumPy cosine similarity and RRF fusion.

## Evaluation results

From [`evals/results/latest.json`](evals/results/latest.json) (2026-12-26; details in [`docs/EVAL_NOTES.md`](docs/EVAL_NOTES.md)):

Detection (80 golden cases: 60 dev, 20 held-out, 20 per library):

| Metric | Score | Target |
|---|---:|---:|
| Detection precision (confirmed) | 0.9828 | >= 0.95 |
| Detection recall | 1.0000 | >= 0.85 |
| Replacement accuracy | 1.0000 | >= 0.90 |
| Citation validity | 1.0000 | 1.00 |
| Clean snippets with confirmed finding | 0.0357 | <= 0.05 |

Retrieval (`hit@5` on 25 direct migration questions, target >= 0.80):

| Method | `hit@5` |
|---|---:|
| BM25 only (SQLite FTS5) | 1.0000 (25/25) |
| Dense only (`gemini-embedding-2` + NumPy) | 1.0000 (25/25) |
| Hybrid (RRF fusion) | 1.0000 (25/25) |

Graph pipeline vs LLM alone (16-case stratified sample, 4 per library):

| Approach | Precision | Recall | Clean FP rate |
|---|---:|---:|---:|
| Graph pipeline | 1.0000 | 1.0000 | 0.0000 |
| LLM alone (`gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`) | 0.4615 | 0.6667 | 0.3750 |

## Local setup

Requires Python 3.12, `uv`, and Node.js LTS. On Windows without `make`, use `python tasks.py <target>`.

```bash
git clone https://github.com/sayan-1210/deprecation-doctor.git
cd deprecation-doctor
cp .env.example .env
python tasks.py setup
python tasks.py build
python tasks.py dev
```

Rebuild data artifacts offline (embedding step requires `GEMINI_API_KEY`):

```bash
uv run --group ingest python -m ingest
uv run --group ingest python -m ingest.indexer
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | empty | Gemini API key for explanations, `/api/ask`, and indexing |
| `LLM_MODEL` | `gemini-3.1-flash-lite` | Primary Gemini model |
| `LLM_FALLBACK_MODEL` | `gemini-3.8-flash` | Fallback model on transient errors |
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding model matching `data/retrieval.db` |
| `DAILY_LLM_LIMIT` | `200` | Global 24-hour LLM request cap |
| `APP_ENV` | `development` | Set to `production` to disable `/docs`, `/redoc`, and `/openapi.json` |
| `LIVE_URL` | empty | Deployed URL for `.github/workflows/weekly.yml` |

## API

- `POST /api/check` — `{"code": str (1..20000), "library": str, "version": str}`
- `POST /api/ask` — `{"question": str (3..500), "library": str, "version": str}`
- `GET /api/libraries` — libraries and versions from `data/manifest.json`
- `GET /api/evals` — contents of `evals/results/latest.json`
- `GET /health` — `{"status": "ok", "commit": "..."}`

Limits: 64 KB max body, 5 POST requests/min and 30/day per IP, no CORS (same-origin only).

## CLI usage

```bash
uv run python -m app.cli check src/ --library pydantic --version 2.14.4 --fail-on removed
```

`.github/workflows/deprecation-check.yml` runs this on changed Python files in pull requests using read-only permissions and no secrets.

## Checks

```bash
python tasks.py lint      # ruff check, ruff format --check, mypy --strict, eslint, tsc --noEmit
python tasks.py test      # pytest (coverage threshold 85%) + vitest
python tasks.py security  # bandit, pip-audit, npm audit --audit-level=high
uv run python -m evals.runner --fail-on-miss
```

## Security and privacy

- User code is parsed only with `ast.parse`; never executed, imported, or passed to subprocesses.
- `data/graph.db` and `data/retrieval.db` are opened read-only (`?mode=ro`) with parameterised queries.
- Common secret patterns are redacted before snippets or questions are sent to the Gemini API. Free-tier Gemini requests may be used by Google to improve its products; do not submit private code or secrets.
- Request logs record route, library, version, input length, status, elapsed time, and finding count — not code or questions.
- See [`SECURITY.md`](SECURITY.md), [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md), and [`docs/SECURITY_LOG.md`](docs/SECURITY_LOG.md).

## Known limitations

- Covers documented migrations in four libraries (`pydantic`, `pandas`, `numpy`, `sqlalchemy`), not every API.
- Single-file static analysis cannot resolve runtime dynamic types or cross-file imports; unknown receivers are marked `possible`.
- Golden-set case `np-18` expects `[]` for `np.float(1)` at `numpy 1.23.5`, whereas NumPy deprecated `np.float` in `1.20` (removed in `1.24`). The golden set was left unchanged and the resulting `0.9828` precision is reported as-is.
- The 25 retrieval questions are direct migration lookups, so BM25, dense, and hybrid tie at `1.0000`.
- Free-tier Gemini API requests can hit 429/503 responses; `/api/check` falls back to graph-only findings when that happens.
- `pandas==1.4.4` and `numpy==1.23.5` binary wheels exceeded the 15 MB download limit during ingest; their entries rely on verified official release notes and newer wheels.
- GitHub may pause scheduled runs of `.github/workflows/weekly.yml` in inactive repositories.

## Repository layout

```
backend/app/    FastAPI server, AST analyzer, graph & retrieval stores, LLM client, CLI
backend/tests/  Unit, integration, and security tests
ingest/         Offline allowlisted fetcher, wheel extractor, Griffe diff, merger, indexer
evals/          Golden set (80 cases), retrieval questions (25), runners, results
frontend/       React + TypeScript + Vite + plain CSS
data/           Read-only graph.db, retrieval.db, manifest.json, overrides.yaml
scripts/        Deployment smoke test
.github/        CI, CodeQL, Dependabot, weekly checks, PR deprecation check
docs/           Technical documentation
```

## Data sources

See [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md).

## License

MIT — see [`LICENSE`](LICENSE).
