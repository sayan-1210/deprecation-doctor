# Cleanup notes

Summary of items removed, tightened, or kept intentionally during quality reviews.

## Removed dead code
- `KNOWN_CONSTRUCTORS` in `backend/app/analyzer/factories.py` — unused mapping never imported anywhere.
- `SeverityFilter` type alias and unused `Literal` import in `backend/app/graph/store.py` — unused.

## Removed references to local-only files
- Removed references to local-only working files from `docs/DEPLOYMENT.md`, `docs/ROADMAP.md`, and `docs/SECURITY_LOG.md`.

## Documentation tightened
- Rewrote `README.md`, `docs/DATA_PIPELINE.md`, `docs/TEST_PLAN.md`, `docs/DEPLOYMENT.md`, and `docs/ROADMAP.md` in plain, concise language, clearly separating implemented behaviour from planned work (e.g., automated LLM release-notes extraction and Playwright/axe tests).
- Added `docs/RESULTS_LOG.md` (measured command outputs only), `docs/PR_REVIEW.md`, `docs/security/audit-final.md`, `docs/learn/`, and `docs/INTERVIEW_KIT.md`.

## Added tests for previously untested core logic
- `backend/tests/unit/test_core.py`: LRU cache eviction, per-minute / per-day rate limiting, global daily LLM budget expiration and zero-limit rejection, rightmost-`X-Forwarded-For` edge cases, and redaction coverage for PEM private keys, Google/OpenAI/GitHub/AWS keys, Bearer tokens, and DB connection strings.

## Kept intentionally
- Empty/short `__init__.py` files across `backend/`, `ingest/`, and `evals/` — required for Python package imports.
- `docs/PRD.md`, `docs/UI_SPEC.md`, `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/THREAT_MODEL.md`, `docs/EVALS.md`, `docs/EVAL_NOTES.md`, `docs/SECURITY_LOG.md` — concise technical references used by contributors and auditors.
- `.agents` entry in `.dockerignore` — ensures local agent tooling folders are never copied into Docker builds.
