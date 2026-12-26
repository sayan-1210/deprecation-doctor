# Security Audit Log

Entries are appended after every roadmap phase, before every release, and after any dependency or input-handling change.

## Phase 0 (2026-12-26)
- **Tools run:** `gitleaks git --pre-commit --staged`, `bandit -r backend/app ingest -c pyproject.toml`, `pip-audit`
- **Skipped (not yet applicable):** `npm audit` (frontend not scaffolded yet), `trivy` (Docker not installed locally; runs in CI), `pytest backend/tests/security` (no security tests yet; planned in Phase 5)
- **Findings:** no findings from these checks (108 LOC scanned by bandit; 0 leaks in staged files; `pip-audit` reported no known vulnerabilities across resolved dependencies; local package `deprecation-doctor` skipped as not on PyPI).
- **Threat model notes:** CSP, HSTS, X-Content-Type-Options, Referrer-Policy, and disabled `/docs` `/openapi.json` `/redoc` in production are implemented and unit-tested. CI Actions pinned to commit SHAs with `permissions: contents: read`.
- **Severity / fix / test:** None required in Phase 0.
