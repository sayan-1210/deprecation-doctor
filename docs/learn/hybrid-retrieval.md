# Module: Hybrid SQLite retrieval (`backend/app/retrieval/`)

- [ ] I rewrote this myself

## What it does
`store.py` queries `data/retrieval.db` (read-only) using two signals: SQLite FTS5 BM25 keyword search and NumPy dot-product cosine similarity over L2-normalized `float32` Gemini embeddings (`gemini-embedding-2`, 768 dims). Results are filtered by library and version (`chunk_version <= target_version`), combined with Reciprocal Rank Fusion (RRF, `k=60`), and boosted when `symbol_paths` match exactly.

## Why this design
- Replaced an external cloud vector DB (Qdrant) to eliminate extra credentials, idle cluster suspension risk, and network hops.
- Render's free tier has 512 MB RAM, so no local embedding model is loaded; embeddings are precomputed offline into a 1.79 MB SQLite file (278 chunks) and sliced by `(library, eligible_versions)` with a bounded LRU cache (max 8 slices).

## Tiny worked example
Query: `"What replaces BaseModel.dict()?"` (`pydantic`, `2.14.4`).
- BM25 ranks chunk `c_dict` at rank 1 -> adds `1 / (60 + 1) = 0.01639`.
- Dense cosine ranks `c_dict` at rank 1 -> adds `1 / (60 + 1) = 0.01639`.
- Exact symbol boost (`pydantic.BaseModel.dict`) adds `0.03`.
- Total score: `0.06278`.

## Edge cases
- Hostile FTS5 syntax (`"DROP" OR NEAR* (x)`) is stripped and every token is quoted safely by `sanitize_fts_query`.
- Query vector dimension mismatch raises `ValueError` instead of silently computing nonsense.
- `gemini-embedding-2` merges a bare `list[str]` into one combined embedding; `GeminiEmbedder` wraps each text in `types.Content(parts=[types.Part.from_text(...)])` and asserts length equality.
- Dynamic version filter lists use `IN (SELECT value FROM json_each(?))` so SQL stays strictly parameterised.

## Complexity
- Dense similarity for $m$ chunks of dimension $d$: $O(m d)$ via NumPy BLAS (`matrix @ q`), plus $O(m)$ top-k via `np.argpartition`.
- Memory per cached slice: $4 m d$ bytes (~850 KB for all 278 chunks at $d=768$).

## Five interview questions
1. **Why L2-normalize vectors when storing them?** Cosine similarity reduces to a plain dot product `matrix @ q`, avoiding repeated norm divisions at query time.
2. **Why Reciprocal Rank Fusion instead of averaging raw scores?** BM25 scores are unbounded and vary by query length, while cosine similarity sits in `[-1, 1]`. RRF uses ranks, so no fragile score calibration is needed.
3. **Why not run `sentence-transformers` locally?** PyTorch + a local embedding model would blow past or crowd Render's 512 MB RAM free tier and slow cold starts.
4. **How do you keep FTS5 safe from malformed user input?** Only alphanumeric/underscore tokens of length >= 2 are extracted, reserved operators (`AND`, `OR`, `NOT`, `NEAR`) are dropped, and each token is double-quoted.
5. **When should you consider switching from SQLite + NumPy to an ANN index?** Once the corpus grows to tens or hundreds of thousands of chunks where a linear scan over `float32` vectors exceeds latency or RAM budgets.
