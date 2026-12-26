# Data pipeline

Runs offline via `python tasks.py ingest` (or `python -m ingest` and `python -m ingest.indexer`). Never runs on the web server.

## Allowlisted sources
| Library | Docs | Repository |
|---|---|---|
| pydantic | `docs.pydantic.dev`, `pydantic.dev` | `github.com/pydantic/pydantic` |
| pandas | `pandas.pydata.org` | `github.com/pandas-dev/pandas` |
| numpy | `numpy.org` | `github.com/numpy/numpy` |
| sqlalchemy | `docs.sqlalchemy.org` | `github.com/sqlalchemy/sqlalchemy` |

Package metadata and binary wheels are fetched only from `pypi.org` and `files.pythonhosted.org`. Every redirect hop is checked against the allowlist (`ingest/allowlist.py`). Source attribution is tracked in `data/ATTRIBUTION.md`.

## Implemented steps
1. **Download (`ingest/downloader.py`):** Queries PyPI JSON for the latest stable release per recent minor line, selects binary wheels only, verifies SHA-256 against PyPI metadata, and extracts only `.py`/`.pyi` files while rejecting path traversal, absolute paths, drive prefixes, and symlinks. Never installs or imports downloaded packages.
2. **Source markers (`ingest/extractors/source_markers.py`):** Parses unpacked files with `ast.parse` for deprecation decorators and `warnings.warn(..., DeprecationWarning|FutureWarning|...)`.
3. **Static API diff (`ingest/extractors/api_diff.py`):** Runs Griffe with `allow_inspection=False` between the oldest and latest extracted wheel to record removed public symbols.
4. **Docs and manual overrides (`ingest/extractors/release_notes.py`, `data/overrides.yaml`):** Fetches official docs with SHA-256 caching (`ingest/html_text.py` converts HTML to Markdown) and verifies every override quote verbatim against the fetched source text.
5. **Merge (`ingest/merge.py`):** Writes `data/graph.db` atomically (overrides take precedence; low-confidence facts go to `data/review_queue.json`) and updates `data/manifest.json`.
6. **Index (`ingest/indexer.py`):** Chunks official docs by heading while keeping fenced code blocks whole, embeds with Gemini (`gemini-embedding-2`, 768 dims) with per-batch disk caching and rate-limit backoff, stores L2-normalized `float32` BLOBs plus an FTS5 index in `data/retrieval.db`.

## Planned
- Calling an LLM during ingestion to extract candidate deprecation facts from release notes (the verbatim substring filter `filter_verified_facts` is already implemented).
- Separate handling for older large `pandas`/`numpy` wheels exceeding the 15 MB download limit.

Committed artifacts: `data/graph.db`, `data/retrieval.db`, `data/manifest.json`, `data/overrides.yaml`, `data/review_queue.json`, and `data/ATTRIBUTION.md`.
