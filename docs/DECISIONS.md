# Decisions

Format: date, decision, why, alternatives.

1. SQLite for the graph, not Neo4j: small, read-only data, one less service.
2. Graph decides status, LLM only explains: avoids invented deprecations.
3. Render free, not Hugging Face Docker Spaces: the latter now needs a paid plan (checked 2026-12-26).
4. No local embedding model: the free server has 512 MB RAM.
5. 2026-12-26: Replace Qdrant Cloud with local read-only SQLite retrieval (`data/retrieval.db`): SQLite FTS5 with BM25 for keyword search, Gemini embeddings stored as L2-normalized `float32` BLOBs in SQLite with NumPy cosine similarity for vector search, combined with reciprocal rank fusion (RRF), filtered by library and version. Eliminates an external cloud dependency, idle cluster suspension risk, and `QDRANT_URL`/`QDRANT_API_KEY` secrets while staying well under Render's 512 MB RAM limit. Separate file from `data/graph.db` so the CLI reviewer never loads embeddings. Alternatives: Qdrant Cloud free (dropped by override), sqlite-vec (extra native extension not needed at this scale).
6. 2026-12-26: Provide `tasks.py` alongside `Makefile` because `make` is not installed on Windows.
7. 2026-12-26: Use `uv` (or fallback `python -m venv` + `uv`) for Python dependency locking (`uv.lock`).
