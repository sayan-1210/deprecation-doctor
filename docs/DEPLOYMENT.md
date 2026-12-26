# Deployment

## Repository setup
- Default branch: `main`
- Repository variable: `LIVE_URL` (used by `.github/workflows/weekly.yml`)
- No Qdrant variables or secrets are used; retrieval runs locally from `data/retrieval.db`.

## Docker
`Dockerfile` uses three stages:
1. `node:22-slim` builds `frontend/` into `frontend/dist`.
2. `python:3.12-slim` installs locked runtime dependencies with `uv sync --frozen --no-dev --no-install-project`.
3. `python:3.12-slim` runs as non-root user `app` with one `uvicorn` worker listening on `0.0.0.0:${PORT:-8000}`.

`data/graph.db`, `data/retrieval.db`, `evals/`, and `frontend/dist` are copied into the runtime image.

## Render
`render.yaml` defines a single free-tier Docker web service with `/health` health checks and `autoDeployTrigger: checksPass`.
Required secret env var in the Render dashboard: `GEMINI_API_KEY`.
Non-secret defaults set in `render.yaml`: `LLM_MODEL`, `LLM_FALLBACK_MODEL`, `EMBEDDING_MODEL`, `DAILY_LLM_LIMIT`.

Rollback: Render dashboard -> previous deploy -> Rollback, or revert the commit on `main` and push.

## Smoke test
```bash
uv run python scripts/smoke_test.py "$LIVE_URL" --timeout 95
```
Checks `/health`, required security headers, `/docs` returning 404, `/api/libraries`, and `/api/check` detecting `pydantic.BaseModel.dict`.

## Workflows
- `.github/workflows/ci.yml`: backend lint/types/tests/evals/bandit/pip-audit, frontend lint/types/tests/build/npm-audit, gitleaks, Docker build and Trivy scan.
- `.github/workflows/codeql.yml`: CodeQL for Python and JavaScript/TypeScript.
- `.github/workflows/weekly.yml`: weekly and manual smoke test on `LIVE_URL`, `pip-audit`, `npm audit`, and `gitleaks`. Opens an issue on failure. GitHub may pause schedules in inactive repositories.
- `.github/workflows/deprecation-check.yml`: runs `python -m app.cli check` on changed Python files in pull requests with read-only permissions and no secrets.

## Repository security settings
- Dependabot alerts and weekly updates (`.github/dependabot.yml`)
- Secret scanning with push protection
- Private vulnerability reporting (referenced by `SECURITY.md`)
- MIT `LICENSE` (2026, Sayan Paul)
