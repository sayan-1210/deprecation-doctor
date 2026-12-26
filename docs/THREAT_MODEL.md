# Threat model

| # | Threat | Defence | Test |
|---|---|---|---|
| T1 | User code gets executed | ast.parse only | snippet that would write a file; assert no file |
| T2 | Parser crash from huge or nested input | size limits, catch RecursionError, MemoryError, ValueError | deeply nested input returns 4xx |
| T3 | Prompt injection via code, question or docs | delimit data, schema output, verify citations and code, findings come only from graph | injection strings do not change findings |
| T4 | XSS through code or model output | React text rendering, strict CSP | script tags render as text |
| T5 | Quota or cost abuse | rate limits, daily cap, cache, no billing account | 429 tests |
| T6 | IP spoofing to skip limits | trust only the proxy-appended X-Forwarded-For entry; verify Render behaviour | spoofed header test |
| T7 | Secret leak in repo or logs | .gitignore, gitleaks in CI, GitHub push protection, log filter | log capture test |
| T8 | User's secrets sent to the LLM | redaction and UI warning | fake keys are redacted |
| T9 | SQL injection | parameterised, read-only database | hostile symbol names |
| T10 | SSRF | no user URLs; ingestion host allowlist, including redirects | disallowed redirect rejected |
| T11 | Malicious package in ingestion | wheels only, no install or import, safe unzip | path traversal archive rejected |
| T12 | Supply chain | lock files, Dependabot, audits, Actions pinned to commit SHA | CI |
| T13 | CI token abuse from forks | `permissions: contents: read`, no `pull_request_target`, no secrets in PR jobs | workflow review |
| T14 | Data poisoning through docs | official sources only, hashes, exact evidence check | invented evidence rejected |
| T15 | Info leak in errors | generic errors, docs endpoints off | forced exception returns no trace |

## Required headers
Content-Security-Policy: `default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'`
Strict-Transport-Security, X-Content-Type-Options: nosniff, Referrer-Policy: no-referrer.

## Container
Slim pinned base image, multi-stage build, non-root user, no build tools or .env in the final image.
