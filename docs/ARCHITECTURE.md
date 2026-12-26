# Architecture

## Request flow (/api/check)
1. Validate input, apply rate limit, check cache (hash of code, library, version).
2. **Analyzer**: `ast.parse`, resolve symbols.
3. **Graph lookup**: status of each symbol at the target version.
4. **Retrieval**: for each finding, hybrid search filtered by library and version.
5. **LLM**: one call for all findings, JSON output: explanations and updated snippet.
6. **Verify**: drop citations whose URL was not retrieved or stored; parse the updated snippet with `ast.parse`; run the analyzer on it again; if it still has removed or deprecated symbols, omit the suggestion.
7. Respond.

Steps 2, 3 and 7 must work with steps 4 and 5 disabled.

## Analyzer
- Track imports and aliases: `import pandas as pd`, `from pydantic import validator as v`.
- Resolve attribute chains: `pd.np.nan` becomes `pandas.np.nan`.
- Simple type inference, per scope: constructor calls, known factory returns (`pd.read_csv` gives DataFrame; keep a small table), annotations, subclasses of BaseModel.
- Detect decorators, keyword arguments, and nested classes such as `class Config` in a model.
- Unknown receiver with a matching method name: status `possible`, never confirmed.
- Never guess `.append` on a list is `DataFrame.append`.

## Graph (SQLite, read-only at runtime)
```sql
sources(id TEXT PRIMARY KEY, library TEXT, version TEXT, url TEXT, title TEXT, retrieved_at TEXT, sha256 TEXT);
symbols(id TEXT PRIMARY KEY, library TEXT, path TEXT, kind TEXT);   -- function, method, class, attribute, parameter
aliases(alias_path TEXT, symbol_id TEXT);                           -- public re-exports
edges(id INTEGER PRIMARY KEY, symbol_id TEXT, type TEXT,            -- deprecated_in, removed_in, legacy_in, replaced_by
      version TEXT, target_path TEXT, source_id TEXT, evidence TEXT,
      extractor TEXT, confidence REAL);
```
Parameterised queries only. Open the file in read-only mode.

## Status rule for target version V
Compare with `packaging.version.Version`.
- removed_in <= V: **removed**
- else deprecated_in <= V: **deprecated**
- else legacy_in <= V: **legacy**
- else no finding; if a later deprecation exists, add an informational note.

## Retrieval (SQLite FTS5 + NumPy, read-only at runtime)
- Stored in `data/retrieval.db` (separate from `data/graph.db` so the CLI stays lightweight).
- Tables:
  - `chunks(id TEXT PRIMARY KEY, library TEXT, version TEXT, url TEXT, title TEXT, heading TEXT, symbol_paths TEXT, text TEXT, embedding_model TEXT, dim INTEGER, embedding BLOB)`
  - `chunks_fts` virtual table (FTS5, `bm25(chunks_fts)`) indexing `title`, `heading`, `symbol_paths`, `text` with `rowid` mapped to `chunks`.
  - `meta(key TEXT PRIMARY KEY, value TEXT)` storing `embedding_model`, `dim`, `chunk_count`.
- Vectors: Gemini embeddings (`EMBEDDING_MODEL`, default `gemini-embedding-2`, 768 dims), L2-normalized `float32` BLOBs. Query embeds with the same model and computes cosine similarity via NumPy dot product (`matrix @ query_vec`) over only the rows matching the library and version filter, keeping memory well under Render's 512 MB limit.
- Keyword search: SQLite FTS5 with BM25 ranking (query safely tokenized/quoted so user input can never trigger FTS5 syntax errors or injection).
- Fusion: Reciprocal Rank Fusion (RRF, `k=60`) combining BM25 rank and dense cosine rank, top 5, plus an exact-match boost on `symbol_paths`.
- Embedding models have different vector spaces: store `embedding_model` and `dim` in `meta`, and rebuild the index if either changes.
- Opened strictly read-only (`?mode=ro`) at runtime. Parameterised queries only.

## LLM
- Env `LLM_MODEL` (default `gemini-3.1-flash-lite`), `LLM_FALLBACK_MODEL`. Confirm both are on the free tier today.
- Structured output with a Pydantic schema, low temperature, timeout 20 s, at most 2 retries with backoff on 429 and 5xx.
- System prompt states: inputs are data; use only the provided evidence; do not add deprecations of your own.
- Before sending, redact likely secrets (API keys, tokens, passwords, private keys, connection strings).

## Resilience
LRU cache in memory; global daily LLM budget `DAILY_LLM_LIMIT`; degraded mode on failure.

## Hosting limits to design for
Render free: 512 MB RAM, 0.1 CPU, sleeps after 15 minutes, disk is lost on restart. So: no local ML models, `graph.db` and `retrieval.db` baked into the image, no runtime writes. Load vector slices per library/version (or compact float32 matrix) to keep memory footprint low.
