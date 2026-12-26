# Security Audit Log

Entries are appended after every roadmap phase, before every release, and after any dependency or input-handling change.

## Phase 0 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`, `pip-audit`
- **Skipped (not yet applicable):** `npm audit` (frontend not scaffolded yet), `trivy` (Docker not installed locally; runs in CI), `pytest backend/tests/security` (no security tests yet; planned in Phase 5)
- **Findings:** no findings from these checks (108 LOC scanned by bandit; 0 leaks in staged files; `pip-audit` reported no known vulnerabilities across resolved dependencies; local package `deprecation-doctor` skipped as not on PyPI).
- **Threat model notes:** CSP, HSTS, X-Content-Type-Options, Referrer-Policy, and disabled `/docs` `/openapi.json` `/redoc` in production are implemented and unit-tested. CI Actions pinned to commit SHAs with `permissions: contents: read`.
- **Severity / fix / test:** None required in Phase 0.

## Phase 1 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`
- **Skipped (not yet applicable):** `npm audit` (frontend pending), `trivy` (runs in CI), `pip-audit` (no dependency changes since Phase 0), `pytest backend/tests/security` (Phase 5)
- **Findings:** no findings from these checks (1018 LOC scanned by bandit; 0 issues).
- **Threat model notes:** T1 (`ast.parse` only, no exec/eval/import/subprocess) and T2 (length, AST node count, nesting depth, null-byte, `RecursionError`/`MemoryError`/`ValueError` guards) implemented and unit-tested.
- **Severity / fix / test:** None required. Also fixed CI `gitleaks-action` (`GITHUB_TOKEN`), `frontend/.gitkeep` for Docker build, and deferred CodeQL `javascript-typescript` until Phase 6.

## Phase 2 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`
- **Skipped (not yet applicable):** `npm audit` (Phase 6), `trivy` (runs in CI), `pip-audit` (no new dependencies), `pytest backend/tests/security` (Phase 5)
- **Findings:** no findings from these checks (2680 LOC scanned by bandit; 0 issues; 0 leaks in staged files).
- **Threat model notes:** T9 (parameterised queries, `?mode=ro` read-only SQLite), T10 (strict HTTPS allowlist with per-hop redirect validation), T11 (wheels only, PyPI SHA-256 verification, zip-slip/symlink/size guards, no install/import), T14 (verbatim evidence substring check; 50/50 Pydantic override quotes verified against fetched official migration guide).
- **Severity / fix / test:** None required.

## Phase 3 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`
- **Findings:** no findings from these checks (2680 LOC scanned by bandit; 0 issues; 0 leaks in staged files).
- **Threat model notes:** Golden set includes prompt-injection comment case (`pyd-20`); verified detection ignores comment instructions. CI now runs key-free detection evals (`--fail-on-miss`).

## Phase 4 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`
- **Findings:** no findings from these checks (3279 LOC scanned by bandit; 0 issues; 0 leaks in staged files).
- **Threat model notes:** T9 strengthened: replaced dynamic `IN (?,...)` placeholders with pure parameterised SQLite `json_each(?)` queries and read-only `?mode=ro` connection. FTS5 query sanitizer strips operators and quotes every token. Zero Qdrant dependencies or secrets.

## Phase 5 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`, `pytest backend/tests/security` (13 passed)
- **Findings:** no findings from these checks (4221 LOC scanned by bandit; 0 issues; 0 leaks in staged files).
- **Threat model review (T1-T15):** T1-T11, T14, T15 each have automated tests in `backend/tests/security/test_threat_model.py`. T12 covered by `uv.lock`, `dependabot.yml`, `pip-audit`, SHA-pinned Actions; T13 covered by `permissions: contents: read` in CI workflows.
- **Note on T6:** `extract_client_ip` trusts the rightmost `X-Forwarded-For` entry appended by Render's reverse proxy. Will verify live Render proxy behavior in Phase 8.

## Phase 6 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`, `npm audit --audit-level=high` (230 packages)
- **Findings:** no findings from these checks (4225 LOC scanned by bandit; 0 issues; `npm audit` found 0 vulnerabilities after upgrading `vitest` to `4.1.12` and replacing `jsdom` with `happy-dom` to resolve initial `parse5`/`tinypool`/`@vitest/mocker` advisories).
- **Threat model notes:** T4 (no `dangerouslySetInnerHTML`, React text rendering tested with `<script>` payload, `safeExternalUrl` enforces `https://` on citation links). Re-enabled CodeQL `javascript-typescript`.

## Phase 7 & 8 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`, `pip-audit`, `npm audit --audit-level=high`, live production attack probe (oversized 70 KB body -> 413, deeply nested code -> 400, invalid library -> 400, script tag -> text only, prompt injection -> ignored, fake `AIza...` key -> redacted, rapid repeated requests with spoofed `X-Forwarded-For` -> 429, `/docs` -> 404).
- **Skipped (not yet applicable):** live Render `LIVE_URL` smoke test (waiting for user's Render Blueprint step in `docs/PROGRESS.md`), local Docker/Trivy (runs cleanly in GitHub Actions CI).
- **Findings:** no findings from these checks (4247 LOC scanned by bandit; 0 issues; `npm audit` 0 vulnerabilities; live attack probe passed 8/8 checks). Qdrant reference audit confirmed zero Qdrant usage in code, env files, `render.yaml`, or workflows.

## Phase 9 Release Audit (2026-12-26)
- **Live deployment checks (`https://deprecation-doctor.onrender.com`):** `/health` 200 OK (commit `9cb5c16`), CSP/HSTS/`X-Content-Type-Options`/`Referrer-Policy` headers verified present, `/docs` returns 404, `/api/check` returns verified graph + LLM output (`degraded=False`), `/api/ask` returns grounded citation (`found=True`), syntax error returns generic structured 422 with line number only.
- **Scans:** `gitleaks` (full history) 0 leaks, `bandit` 0 issues, `pip-audit` no known vulnerabilities found, `npm audit --audit-level=high` 0 vulnerabilities, GitHub CI (incl. Docker + Trivy) green, CodeQL (Python + JS/TS) green.
- **Findings:** no findings from these checks.
