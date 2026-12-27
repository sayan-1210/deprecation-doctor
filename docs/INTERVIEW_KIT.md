# Interview kit

## 60-second pitch
Deprecation Doctor is a web app and CI tool that checks Python snippets for deprecated, removed, and legacy APIs in `pydantic`, `pandas`, `numpy`, and `sqlalchemy`, showing replacements and verbatim official doc quotes. The core design rule is **facts from data, wording from the LLM**: a static `ast.parse` analyzer and a read-only SQLite symbol graph decide what is outdated, while Gemini only writes short explanations and draft diffs that are re-verified statically before returning. On an 80-case golden set it reached 98.3% precision and 100% recall, and on a 16-case comparison the graph beat `gemini-3.1-flash-lite` alone (`1.000` vs `0.462` precision). Everything runs inside a single free-tier Docker service with local SQLite FTS5 + NumPy hybrid retrieval—no external vector database.

## 3-minute walkthrough
1. **Problem (20s):** Tutorials and LLMs frequently emit outdated Python APIs (`BaseModel.dict()`, `DataFrame.append()`, `np.float`, `Engine.execute()`). Asking an LLM directly produces hallucinated deprecations and false positives on clean code.
2. **Architecture (45s):**
   - `ast.parse` only (`backend/app/analyzer/ast_analyzer.py`): resolves aliases, chains, annotations, factory returns, and `BaseModel` subclasses. Unknown receivers become `possible`, never `confirmed`.
   - Read-only `data/graph.db` (188 KB): stores official sources, symbols, aliases, and lifecycle edges (`deprecated_in`, `removed_in`, `legacy_in`, `replaced_by`). Version comparison uses `packaging.version.Version`.
   - Read-only `data/retrieval.db` (1.79 MB): SQLite FTS5 BM25 + 768-dim L2-normalized `gemini-embedding-2` vectors + NumPy cosine similarity + RRF fusion, filtered by library and version.
   - Gemini (`gemini-3.1-flash-lite` / fallback `gemini-3.8-flash`) with secret redaction, delimited data prompts, structured JSON output, and post-LLM verification (`verifier.py`).
3. **Evaluation & failure honesty (45s):**
   - 80 golden cases (60 dev, 20 held-out): precision `0.9828`, recall `1.0000`, replacement `1.0000`, citation validity `1.0000`, clean FP rate `0.0357`.
   - Call out the real mismatch (`np-18`): NumPy deprecated `np.float` in 1.20 (removed in 1.24), so our graph flagged it at 1.23.5 while the golden case expected `[]`. Left untouched and documented in `docs/EVAL_NOTES.md`.
   - Retrieval: 25/25 `hit@5` across BM25, dense, and hybrid (honest caveat: direct migration queries make BM25 tie dense/hybrid).
4. **Security & engineering discipline (40s):**
   - No `exec`/`eval`/`import` on user code or downloaded wheels; binary wheels checked by SHA-256 and safe unzip; SSRF allowlist checks every redirect hop; rightmost-`X-Forwarded-For` rate limiting; metadata-only logging; CSP/HSTS headers; `/docs` disabled in production.
   - CI runs `ruff`, `mypy --strict`, `pytest` (89%+ coverage), key-free eval gate, `bandit`, `pip-audit`, `eslint`, `tsc`, `vitest`, `npm audit`, `gitleaks`, Docker build + Trivy, and CodeQL.
5. **Degraded mode & CLI (30s):**
   - If Gemini is down or rate-limited, `/api/check` still returns verified graph findings with a notice.
   - `python -m app.cli check` runs completely offline with no LLM or secrets in PRs.

## Honest answer to "Did you use AI?"
Yes. I built Deprecation Doctor with AI coding agents (Google Antigravity) under my direction. I chose the scope, architecture constraints (including replacing Qdrant with local SQLite FTS5 + NumPy to fit Render's 512 MB limit and drop an external dependency), and reviewed test/eval/security outputs. I am using `docs/learn/` to review and rewrite core modules myself so I can explain and modify every line without assistance.

## Honest answer to "What would you change?"
1. **Fix the golden-set review process:** `np-18` slipped in with `expected: []` at `numpy 1.23.5` when `np.float` was already deprecated in `1.20`. I'd add a double-check step against release notes before freezing golden cases.
2. **Add harder paraphrased retrieval questions:** All 25 current questions contain close symbol terms, so BM25, dense, and hybrid all tie at `1.0000`—they don't differentiate hybrid's value well enough.
3. **Add Playwright + axe in CI:** Right now UI tests use Vitest + Testing Library, and browser/360px checks were run manually. Automating Playwright + axe would catch layout or contrast regressions on every PR.
4. **Add automated LLM release-notes extraction in `ingest/`:** The verbatim substring verifier exists, but facts currently come from AST markers, Griffe diffs, and `overrides.yaml`.
5. **Split older wheel handling and support inline code rendering:** Lift the 15 MB cap selectively for pure-Python or pinned platform wheels, and safely render backticked identifiers as `<code>` elements without `dangerouslySetInnerHTML`.
