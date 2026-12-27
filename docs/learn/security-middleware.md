# Module: Security controls and middleware (`backend/app/core/`, `backend/app/main.py`)

- [ ] I rewrote this myself

## What it does
Implements request safety around the API: 64 KB body limit (`413`), strict security headers (CSP, HSTS, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`), disabled `/docs`/`/redoc`/`/openapi.json` in production, generic JSON error handlers (no tracebacks), regex secret redaction before LLM calls, in-memory LRU caching, sliding-window per-IP rate limiting (5/min, 30/day) plus a global daily LLM cap, rightmost-`X-Forwarded-For` IP extraction, and metadata-only logging.

## Why this design
- Every control maps directly to a row in `docs/THREAT_MODEL.md` and a test in `backend/tests/security/test_threat_model.py`.
- Zero external Redis/database needed for a single-worker free-tier service.

## Tiny worked example
Header `X-Forwarded-For: 1.1.1.1, 203.0.113.5` from a client trying to rotate spoofed left-side IPs:
- `extract_client_ip` splits on `,` and takes `parts[-1]` (`203.0.113.5`, appended by the reverse proxy).
- Requests 1–3 pass; requests 4–5 return `429` with `Retry-After`.

## Edge cases
- Invalid `Content-Length` header returns `400` instead of crashing.
- Body checked both via `Content-Length` header and actual `await request.body()` length (handles chunked transfer).
- Unhandled exceptions log full details server-side but return only `{"error": {"code": "internal_error", ...}}`.
- `ResponseLRUCache` skips caching degraded responses so transient LLM failures are not stuck in cache.

## Complexity
- Rate limiter cleanup pops expired timestamps from the front of a `deque`: amortized $O(1)$ per request.
- LRU cache lookup/insert via `OrderedDict`: $O(1)$, bounded to 256 entries.

## Five interview questions
1. **Why trust the rightmost `X-Forwarded-For` entry instead of the leftmost?** A client can send any fake leftmost value. The reverse proxy appends the real connecting IP on the right.
2. **Why avoid logging code snippets?** Users may accidentally paste secrets or proprietary code. Logging only lengths, timings, library, version, and status avoids creating a secondary leak.
3. **Why regex-redact before calling Gemini even with a UI warning?** Defense in depth: users still paste keys despite warnings.
4. **What is the limitation of an in-memory rate limiter?** It resets on restart and would not share state across multiple workers or replicas. Render runs 1 worker here, matching the free-tier scope.
5. **Why disable CORS?** Frontend and API are served same-origin from FastAPI, so cross-origin browser access is unnecessary.
