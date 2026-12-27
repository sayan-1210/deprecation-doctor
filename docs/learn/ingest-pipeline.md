# Module: Offline ingestion pipeline (`ingest/`)

- [ ] I rewrote this myself

## What it does
Downloads PyPI binary wheels and allowlisted official docs offline, extracts deprecation decorators/`warnings.warn` via AST (`source_markers.py`) and removed public symbols via Griffe static analysis (`api_diff.py`, `allow_inspection=False`), verifies manual overrides verbatim against fetched official docs (`merge.py`), and builds `data/graph.db`, `data/retrieval.db`, and `data/manifest.json`.

## Why this design
- All heavy/network work happens offline, never on the web server.
- Binary wheels are unzipped safely and never installed or imported (no `setup.py` execution or import-time side effects).
- Verbatim substring matching guarantees every override quote actually appears in the cited official page.

## Tiny worked example
`ingest/allowlist.py` fetches `https://docs.pydantic.dev/latest/migration/`:
1. Checks scheme is `https` and host is in `ALLOWED_HOSTS`.
2. Sends request with `follow_redirects=False`.
3. Redirect target `https://pydantic.dev/docs/validation/latest/get-started/migration/` is validated again against `ALLOWED_HOSTS`.
4. Any redirect to an unknown host raises `DisallowedURLError`.

## Edge cases
- Wheel zip-slip (`../escape.py`), absolute paths, Windows drive letters, symlinks, >10,000 files, or >250 MB uncompressed data raise `UnsafeArchiveError`.
- Wheels exceeding the 15 MB download cap (`pandas==1.4.4`, `numpy==1.23.5`) are logged and skipped rather than exhausting disk/memory.
- Free-tier Gemini embedding limits (30,000 tokens/min): `ingest/indexer.py` writes each batch to disk cache immediately and sleeps 62s on HTTP 429 so interrupted runs resume cleanly.

## Complexity
- Dominated by network fetches, AST parsing across wheel files ($O(\text{bytes of } .py/.pyi)$), and embedding API rate limits.

## Five interview questions
1. **Why disable automatic redirects in `httpx`?** Automatic redirects could bounce from an allowlisted host to an internal or untrusted host (SSRF). Checking every hop closes that gap.
2. **Why require `allow_inspection=False` in Griffe?** Importing downloaded packages could execute arbitrary top-level code or fail on missing compiled dependencies.
3. **How do you guard against poisoned or hallucinated release-note extractions?** `verify_evidence_substring` normalizes whitespace and rejects any candidate quote not found verbatim in the fetched source document.
4. **Why verify wheel SHA-256 against PyPI JSON?** Detects corrupted or tampered downloads before extracting a single file.
5. **What is still manual or planned in ingestion?** Adding an automated LLM extraction pass over release notes (the verifier helper already exists) and handling older large binary wheels (>15 MB).
