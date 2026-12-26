# Data pipeline (`make ingest`, runs offline, never on the server)

## Sources (official only; this is the ingestion allowlist)
| Library | Docs | Repository |
|---|---|---|
| pydantic | docs.pydantic.dev (migration guide, changelog) | github.com/pydantic/pydantic |
| pandas | pandas.pydata.org (what's new) | github.com/pandas-dev/pandas |
| numpy | numpy.org (release notes, 2.0 migration guide) | github.com/numpy/numpy |
| sqlalchemy | docs.sqlalchemy.org (changelog, 2.0 migration) | github.com/sqlalchemy/sqlalchemy |

Also pypi.org and files.pythonhosted.org for package files. Docs may have moved: follow official redirects and record the new host. Keep each project's license and attribution in data/ATTRIBUTION.md. Store only the chunks needed, always with a link back.

## Step 1: download
`pip download <lib>==<version> --no-deps --only-binary=:all:` into a temporary folder, verify hashes, unzip safely (reject paths that escape the folder). Never install or import.

## Step 2: extract (three independent extractors)
1. **Source markers** (AST): `@deprecated`, library-specific deprecation decorators, `warnings.warn(..., DeprecationWarning/FutureWarning/...)`.
2. **API diff**: Griffe with static analysis only (`allow_inspection=False`) between consecutive versions, giving removed objects and parameters. Include `.pyi` stubs. Compiled modules may be invisible, so a missing object alone is not proof if it was never visible.
3. **Release notes**: LLM extracts `{symbol, change, version, replacement, evidence}`. **Reject any item whose evidence is not an exact substring of the source document.** Cache results by document hash to save quota.

## Step 3: merge
- Prefer release notes for replacement text, source markers for deprecation version, diff for removal.
- A moved symbol still importable from its old public path is not removed.
- Conflicts and low-confidence items go to data/review_queue.json and are not used.
- Manual corrections live in data/overrides.yaml, each with a source URL and quote.

## Step 4: index (`data/retrieval.db`)
Chunk docs by heading (about 400 to 800 tokens), keep code blocks whole, attach library, version and symbol paths, embed with Gemini in batches that respect rate limits, L2-normalize to `float32` BLOBs, resume after interruption, and write atomically into SQLite (`chunks` + `chunks_fts` FTS5 index + `meta`) with stable IDs. Keep `data/retrieval.db` compact and commit it read-only.

## Step 5: verify
Run tests for every case in evals/seed/seed_cases.yaml against the built graph. Print counts per library. Write data/manifest.json (versions, sources, hashes, models, date).

Pipeline must be idempotent. Commit `graph.db`, `retrieval.db` and `manifest.json` (keep each DB under 50 MB).
