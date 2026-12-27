# Final security audit

Date: 2026-12-27
Commit audited: `c85019f` (plus test/doc additions in this pass)

## Scans run

| Tool | Command / where | Result |
|---|---|---|
| `gitleaks` | `gitleaks detect --source=. --no-banner --redact` (local) and CI job `Secret scan (gitleaks)` (`52145508442`) | 10 commits scanned, no leaks found |
| `pip-audit` | `.venv\Scripts\pip-audit` (local) and CI | No known vulnerabilities found (`deprecation-doctor` skipped as local package not on PyPI) |
| `npm audit` | `npm audit --audit-level=high` in `frontend/` (230 packages) | `found 0 vulnerabilities` |
| `bandit` | `bandit -r backend/app ingest -c pyproject.toml` (4,238 LOC) | No issues identified |
| `trivy` | GitHub Actions CI run `52145508442` (`aquasecurity/trivy-action`, `ignore-unfixed: true`, `severity: HIGH,CRITICAL`, `exit-code: 1`) | Passed (Docker not installed locally) |
| CodeQL | GitHub Actions run `52145508403` (`python`, `javascript-typescript`) | Both passed |
| Threat model suite | `pytest backend/tests/security` (13 tests) | 13 passed |

No high or critical findings from these checks.

## Earlier findings fixed
- **Frontend dev dependency advisories (fixed in Phase 6):** initial `vitest` 3 / `jsdom` 26 install reported 5 advisories (`parse5` high, `tinypool` critical, `@vitest/mocker` moderate). Fixed by upgrading `vitest` to `4.1.12` and replacing `jsdom` with `happy-dom`; `npm audit --audit-level=high` now reports `0 vulnerabilities`.
- **SQL query placeholder style (hardened in Phase 4):** replaced dynamic `IN (?,...)` string formatting in `backend/app/retrieval/store.py` with parameterised `json_each(?)`.
- **CI secret scan token:** added `GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}` to `gitleaks-action` for pull request events.

## Threat model coverage (`docs/THREAT_MODEL.md`)
- T1 (code execution): `ast.parse` only; tested in `test_t1_user_code_never_executed`.
- T2 (parser DoS): 20,000-char limit, 10,000 AST nodes, nesting depth 100, null-byte check, catches `RecursionError`/`MemoryError`/`ValueError`; tested in `test_t2_deeply_nested_input_returns_4xx`.
- T3 (prompt injection): delimited XML-like data tags, findings come solely from the graph, post-LLM citation/code verifier; tested in `test_t3_prompt_injection_does_not_alter_graph_findings`.
- T4 (XSS): React text rendering, no `dangerouslySetInnerHTML`, `https://`-only link helper, strict CSP; tested in `test_t4_xss_headers_and_text_preservation` and `frontend/src/App.test.tsx`.
- T5 (quota/cost abuse): 5/min and 30/day per IP, global `DAILY_LLM_LIMIT`, LRU cache; tested in `test_t5_rate_limit_returns_429_with_retry_after` and `test_core.py`.
- T6 (IP spoofing): trusts only the rightmost `X-Forwarded-For` entry; tested in `test_t6_spoofed_x_forwarded_for_uses_rightmost_proxy_ip`.
- T7 (secret leaks): `.gitignore`, `gitleaks`, GitHub push protection, metadata-only request logging; tested in `test_t7_logs_never_contain_snippet_or_question`.
- T8 (user secrets sent to LLM): regex redaction for keys, tokens, private keys, and connection strings plus UI notice; tested in `test_t8_secrets_redacted_before_llm` and `test_core.py`.
- T9 (SQL injection): parameterised queries (`?` and `json_each(?)`), read-only `?mode=ro` SQLite; tested in `test_t9_sql_injection_blocked_and_readonly`.
- T10 (SSRF): no user URLs fetched; ingestion enforces HTTPS host allowlist on every redirect hop; tested in `test_t10_ssrf_disallowed_redirect_rejected`.
- T11 (malicious wheels): binary wheels only, PyPI SHA-256 verification, zip-slip/absolute/symlink/size guards, never installed or imported; tested in `test_t11_path_traversal_archive_rejected`.
- T12 (supply chain): `uv.lock`, `frontend/package-lock.json`, Dependabot, `pip-audit`, `npm audit`, SHA-pinned GitHub Actions.
- T13 (CI token abuse): `permissions: contents: read` in CI, no `pull_request_target`, no secrets in PR jobs.
- T14 (data poisoning): official sources only, SHA-256 hashes, verbatim evidence substring check; tested in `test_t14_invented_evidence_rejected`.
- T15 (info leaks in errors): generic JSON error handler, `/docs`, `/redoc`, and `/openapi.json` disabled in production; tested in `test_t15_unhandled_exception_leaks_no_traceback`.

## What was not tested
- Local Docker build and local Trivy execution (Docker is not installed on this workstation; both run in GitHub Actions CI).
- Live Render `X-Forwarded-For` header ordering with an additional CDN or proxy placed in front of Render.
- Unfixed upstream OS vulnerabilities ignored by `trivy` (`ignore-unfixed: true`).
- Automated DAST/fuzz testing against the live Render deployment (skipped to avoid exhausting free-tier quota or tripping rate limits).
- Live unit tests of `GeminiLLMClient` / `GeminiEmbedder` retry paths (mocked/excluded from default offline suite; happy paths verified by live smoke tests).
