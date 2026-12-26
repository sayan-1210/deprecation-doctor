# Deprecation Doctor — v1.0.0 Launch Report

- **Date:** 2026-12-26
- **Live URL:** https://deprecation-doctor.onrender.com
- **Repository URL:** https://github.com/sayan-1210/deprecation-doctor
- **Release:** `v1.0.0`
- **Deployed commit verified by smoke test:** `9cb5c1635430acfb858263751259907b4640af37`

## Architecture Summary (incl. Qdrant Override)
- **Facts come from data, wording comes from the LLM.**
- **Symbol graph (`data/graph.db`, 188 KB, read-only `?mode=ro`):** 261 symbols, 337 edges across `pydantic` (74/102), `pandas` (60/75), `numpy` (45/72), and `sqlalchemy` (82/88), backed by 132 verbatim-verified official doc overrides and static wheel AST/Griffe extraction.
- **Hybrid retrieval (`data/retrieval.db`, 1.79 MB, read-only `?mode=ro`):** Qdrant Cloud fully removed. Built with SQLite **FTS5 BM25** + L2-normalized `float32` **`gemini-embedding-2` (768-dim)** vectors + **NumPy cosine similarity** + **Reciprocal Rank Fusion (RRF)** filtered by library and version (278 chunks). Fits comfortably inside Render's 512 MB RAM free tier.
- **LLM (`google-genai`):** `gemini-3.1-flash-lite` with fallback `gemini-3.8-flash`, structured JSON output, secret redaction before calling, citation URL verification, and static AST re-verification of suggested diffs.

## Real Test Coverage & Checks
- **Backend (`pytest --cov=app`):** 50 passed, **89.56% total coverage**
  - `backend/app/analyzer/ast_analyzer.py`: 96%
  - `backend/app/graph/store.py`: 96%
  - `backend/app/graph/status.py`: 100%
  - `backend/app/retrieval/store.py`: 90%
  - `backend/app/llm/verifier.py`: 94%
  - `backend/app/main.py`: 90%
- **Frontend (`vitest`):** 5 passed (`eslint`, `tsc --noEmit`, `vite build`: 239.07 kB JS + 5.94 kB CSS)
- **Live browser verification:** Verified desktop (`1280px`) and mobile (`360px`) flows (Check code, Ask the docs, `/evals`), zero console errors, zero horizontal page overflow.
- **Live Render verification:**
  - `scripts/smoke_test.py` passed: `/health` 200 (`commit=9cb5c16...`), security headers present, `/docs` 404, `/api/libraries` returned all 4 libraries, `/api/check` detected `pydantic.BaseModel.dict` (`degraded=False`).
  - Additional live checks passed: `/` 200, `/evals` 200, `/api/evals` 200 (80 cases), `/api/ask` (`pandas 3.1.2` `DataFrame.append`) 200 (`found=True`, 1 citation), syntax error returns structured 422 with line number.
- **Weekly scheduled workflow (`.github/workflows/weekly.yml`):** Manual trigger run `51953458012` completed with **`success`**.

## Real Evaluation Scores (`evals/results/latest.json`)
| Metric | Score | Target | Result |
|---|---:|---:|---|
| Detection precision (confirmed, 80 cases) | `0.9828` | `>= 0.95` | PASS |
| Detection recall | `1.0000` | `>= 0.85` | PASS |
| Replacement accuracy | `1.0000` | `>= 0.90` | PASS |
| Citation validity | `1.0000` | `1.00` | PASS |
| Clean snippets with confirmed finding | `0.0357` | `<= 0.05` | PASS |
| Retrieval `hit@5` (25 questions) — BM25 only | `1.0000` | `>= 0.80` | PASS |
| Retrieval `hit@5` (25 questions) — Dense only | `1.0000` | `>= 0.80` | PASS |
| Retrieval `hit@5` (25 questions) — Hybrid RRF | `1.0000` | `>= 0.80` | PASS |

### Graph Pipeline vs LLM Alone (16-case stratified sample, 4 per library)
| Approach | Precision | Recall | Clean FP Rate |
|---|---:|---:|---:|
| Graph pipeline (`ast.parse` + `data/graph.db`) | `1.0000` | `1.0000` | `0.0000` |
| LLM alone (`gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`) | `0.4615` | `0.6667` | `0.3750` |

## Security Scan Results
- **`gitleaks`** (full git history): 0 leaks found.
- **`bandit -r backend/app ingest -c pyproject.toml`** (4,247 LOC): 0 issues.
- **`pip-audit`**: No known vulnerabilities found (`deprecation-doctor` skipped as local package).
- **`npm audit --audit-level=high`** (230 packages): 0 vulnerabilities.
- **Docker build + Trivy scan** (in GitHub Actions CI, fail on fixable HIGH/CRITICAL): passed.
- **CodeQL** (`python` and `javascript-typescript`): passed.
- **Threat model suite (`backend/tests/security/test_threat_model.py`):** 13 passed covering T1–T11, T14, T15 (T12/T13 enforced by lockfiles, Dependabot, SHA-pinned Actions, and `permissions: contents: read`).
- **Live attack probe:** 8/8 blocked (oversized 70 KB body → 413, deep nesting → 400, invalid library → 400, script tag → text only, prompt injection → ignored, fake `AIza...` key → redacted, rapid repeated requests with spoofed `X-Forwarded-For` → 429, `/docs` → 404).
- **Repo security:** Dependabot alerts enabled, secret scanning + push protection enabled, private vulnerability reporting enabled, MIT LICENSE added.
- **Qdrant removal check:** Zero Qdrant references in code, env files, `render.yaml`, or workflows.

No findings from these checks.

## Known Limitations
- Covers the most common documented migrations across 4 libraries (`pydantic`, `pandas`, `numpy`, `sqlalchemy`), not every internal symbol.
- Single-file static analysis cannot track dynamic runtime types or cross-file imports; unknown receivers are labeled `possible`.
- Golden-set case `np-18` checks `np.float(1)` at `numpy 1.23.5` expecting `[]`, while NumPy officially deprecated `np.float` in `1.20` (removed in `1.24`). The golden set was left untouched and the real `0.9828` precision is reported honestly (details in `docs/EVAL_NOTES.md`).
- The 25 retrieval evaluation questions are direct migration lookups, so BM25, dense, and hybrid all tie at `1.0000`.
- Free-tier Gemini API latency and occasional 503/429 spikes apply; `/api/check` degrades gracefully to graph-only findings.
- Backticks inside doc excerpts and Ask responses currently render as literal backtick characters (safe plain-text rendering).
- Render free tier sleeps after 15 minutes idle (first load can take ~30–60s).
- GitHub may pause scheduled `weekly.yml` runs in inactive repositories.

## What You Should Check by Hand
1. Open https://deprecation-doctor.onrender.com in your browser (desktop & phone) and run one snippet from each of the 4 libraries.
2. Confirm your Render dashboard shows `GEMINI_API_KEY` set and no billing method attached to the Gemini project or Render account.
3. Verify your GitHub repository settings → **Code security** (Dependabot alerts, Secret scanning push protection, Private vulnerability reporting) are active.
4. Read `docs/ARCHITECTURE.md` and `docs/DECISIONS.md` (especially Decision 5 on SQLite retrieval replacing Qdrant) before sharing publicly or discussing in interviews.
5. Review `docs/LAUNCH_POST.md` and publish manually only if you want to share it.
6. Optionally verify Render's exact `X-Forwarded-For` header behavior if you ever put another CDN/proxy in front of Render.
