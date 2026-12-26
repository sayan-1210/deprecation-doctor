# Evaluation Notes

## Detection Evaluation (80 cases: numpy, pandas, pydantic, sqlalchemy)
- Date: 2026-12-26
- Split: 60 development, 20 held-out (20 cases per library).
- Metrics (latest run saved in `evals/results/latest.json`):
  - **Detection precision (confirmed findings):** `0.9828` (target `>= 0.95`) — PASS
  - **Detection recall:** `1.0000` (target `>= 0.85`) — PASS
  - **Replacement accuracy:** `1.0000` (target `>= 0.90`) — PASS
  - **Citation validity:** `1.0000` (target `1.00`) — PASS
  - **Clean snippets with confirmed finding:** `0.0357` (target `<= 0.05`) — PASS

### Analysis of the 1 failing case (`np-18`)
- Case `np-18` checks `np.float(1)` against `numpy 1.23.5` with `expected: []`.
- The symbol graph predicted `numpy.float (deprecated)`.
- Official source verification (NumPy 1.24.0 Release Notes): `np.float` was deprecated in **NumPy 1.20** and expired/removed in **NumPy 1.24**. Therefore `numpy.float` really *is* deprecated in `1.23.5` (and only *removed* in `1.24.0`).
- Per `docs/EVALS.md`, we did **not** edit `evals/golden.jsonl` to raise the score; the real number (`0.9828` precision, `0.0357` clean FP rate) is reported honestly.

## Retrieval Evaluation (25 questions across all 4 libraries)
- Index: `data/retrieval.db` (`278` chunks, `1.79 MB`, SQLite FTS5 BM25 + `gemini-embedding-2` 768-dim L2-normalized `float32` BLOBs + NumPy cosine similarity + RRF fusion).
- **BM25 only (`hit@5`):** `1.0000` (25/25)
- **Dense only (`hit@5`):** `1.0000` (25/25)
- **Hybrid RRF (`hit@5`):** `1.0000` (25/25, target `>= 0.80`)
- Note: These 25 evaluation questions focus on direct migration lookups (symbol names appear directly in headings/text), so BM25, dense, and hybrid all tie at `1.0000` on the full 4-library index. On the earlier Pydantic-only 7-question subset, BM25 was `0.8571` while dense and hybrid were `1.0000`.

## Graph Pipeline vs LLM Alone (16-case stratified sample, 4 per library)
- Model: `gemini-3.1-flash-lite` (fallback `gemini-3.8-flash` on transient 503/504 errors).
- **Graph pipeline:** precision `1.0000`, recall `1.0000`, clean FP rate `0.0000`.
- **LLM alone:** precision `0.4615`, recall `0.6667`, clean FP rate `0.3750` (6 TP, 7 FP, 3 FN across 8 clean and 8 issue snippets).
- Caveat: strict `(canonical_symbol, status)` matching penalizes an LLM if it emits a slightly different dotted path or status name (e.g. `deprecated` vs `removed`), which is itself a major reason deterministic graph facts + schema verification are more reliable.

## Ingestion Notes
- `pandas==1.4.4` and `numpy==1.23.5` binary wheels exceeded the 15 MB download safety cap in `ingest/allowlist.py` (macOS universal2/x86_64 wheels selected because no cp312 wheel existed for those older releases). Their facts are still grounded in the verified official release notes (`overrides.yaml`) and newer wheel markers.
- `pydantic` (730 static wheel facts), `sqlalchemy` (1,826 static wheel facts), `pandas` 2.x/3.x (45 facts), and `numpy` 2.x (74 facts) all passed static AST + Griffe analysis without installation or import.
