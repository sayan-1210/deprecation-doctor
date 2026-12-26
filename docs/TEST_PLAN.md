# Test plan

Default tests need no network and no keys. Live tests are marked `@pytest.mark.live` and run only by hand or on schedule.

## Unit
- Analyzer: aliases, from-imports, chains, type inference, decorators, kwargs, nested Config, shadowed names, list.append not flagged, syntax errors
- Status rule: boundaries (version equal to, just before, after)
- Extractors on small fixture packages; evidence check rejects invented quotes
- Redaction, cache, rate limiter

## Integration (fakes)
Every endpoint: success, each error code, degraded mode when LLM or retrieval raises, bad LLM JSON, unknown citation dropped, bad suggested code omitted.

## Security
One test per row of docs/THREAT_MODEL.md.

## Frontend
Vitest and Testing Library: all states. Playwright: paste, check, see a finding, copy; Ask tab; keyboard only; 360px; axe has no serious violations.

## CLI
Fixture repo produces expected warnings and exit code (0 by default, 1 with `--fail-on removed`).

## Smoke (against LIVE_URL)
/health; one known deprecated snippet returns the expected symbol; security headers present; /docs returns 404.

## CI (`.github/workflows/ci.yml`, on push and pull_request)
Jobs: backend lint, types, tests with coverage; frontend lint, types, tests, build; gitleaks; pip-audit; npm audit; bandit; Docker build and Trivy (fail on fixable high or critical).
Also CodeQL for Python and JavaScript, and Dependabot (pip or uv, npm, docker, github-actions, weekly).
