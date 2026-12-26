# Deprecation Doctor: agent guide

Web app: a developer pastes a Python snippet and picks a library version. The app lists deprecated and removed APIs, shows the replacement, and cites the official source.

## Core principle
**Facts come from data, wording comes from the LLM.** Whether something is deprecated or removed is decided by the symbol graph. The LLM only explains and drafts the fixed code. If the graph has no evidence, say "no known issue found", never "this code is safe".

## Stack (do not change without a DECISIONS.md entry)
- Backend: Python 3.12, FastAPI, Pydantic v2, uv for dependencies
- Frontend: React + TypeScript + Vite, plain CSS, no UI kit
- Vector & keyword store: SQLite `data/retrieval.db` (FTS5 BM25 + Gemini embeddings as float32 BLOBs, NumPy cosine similarity, RRF fusion), committed and read-only at runtime
- Graph: SQLite file `data/graph.db`, committed to the repo
- LLM and embeddings: Gemini API free tier, `google-genai` SDK
- Hosting: one Docker web service on Render free (API serves the built frontend)
- CI: GitHub Actions

## Layout
```
backend/app/{main.py,api/,core/,analyzer/,graph/,retrieval/,llm/}
backend/tests/{unit,integration,security}/
ingest/        offline pipeline
evals/         golden set and runner
frontend/src/  React app
data/          graph.db, retrieval.db, manifest.json
.github/       workflows, dependabot.yml
docs/
```

## Commands (create them in a Makefile)
`make setup | dev | test | lint | security | ingest | evals | build`
If `make` is unavailable (Windows), provide `tasks.py` with the same targets.

## Conventions
- Type hints everywhere; `mypy --strict` on backend/app
- `ruff` for lint and format; `eslint` and `tsc --noEmit` for frontend
- Functions short and single-purpose; no dead code
- External services sit behind interfaces with in-memory fakes, so tests need no keys and no network
- Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `sec:`)
- Lock dependency versions (`uv.lock`, `package-lock.json`)

## Memory between sessions
docs/PROGRESS.md is the source of truth. Update it after every task. A new session must be able to continue from it alone.
