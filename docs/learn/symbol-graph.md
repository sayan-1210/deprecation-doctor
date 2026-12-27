# Module: Symbol graph and status rule (`backend/app/graph/`)

- [ ] I rewrote this myself

## What it does
`store.py` opens `data/graph.db` strictly read-only (`?mode=ro`) and runs parameterised SQLite queries to fetch lifecycle edges (`deprecated_in`, `removed_in`, `legacy_in`, `replaced_by`) for confirmed symbol paths (including public re-export aliases) and suffix matches for unknown receivers. `status.py` compares edge versions against the user's target version using `packaging.version.Version`.

## Why this design
- The graph holds only 261 symbols and 337 edges (188 KB). SQLite requires zero external services, opens in ~9 ms, and bakes directly into the container image.
- Keeping status evaluation in a pure function (`evaluate_symbol_status`) makes version-boundary unit testing trivial.

## Tiny worked example
Edges for `pandas.DataFrame.append`: `deprecated_in=1.4`, `removed_in=2.0`, `replaced_by=pandas.concat`.
- Target `1.3.5`: status `None`, upcoming note about `1.4`.
- Target `1.5.3`: status `deprecated`, `since="1.4"`, `replacement="pandas.concat"`.
- Target `2.0.0`: status `removed`, `since="2.0"`, `replacement="pandas.concat"`.

## Edge cases
- Invalid PEP 440 version strings return `status=None` instead of crashing.
- If a symbol has both `deprecated_in=1.4` and `removed_in=2.0`, priority order ensures `removed` wins at `>= 2.0`.
- Deduplication prevents emitting the same `(line, canonical_symbol)` twice if an alias and canonical path both appear.
- Opening with `mode=ro` guarantees runtime code cannot mutate the database even if a bug existed.

## Complexity
- Indexed lookup per symbol: $O(\log V + e)$ where $V$ is symbols and $e$ is edges for that symbol.
- Status rule per symbol: $O(e \log e)$ (sorting small edge lists, typically $e \le 5$).

## Five interview questions
1. **Why SQLite instead of Neo4j?** The dataset is small, static, and read-only. A graph database server would add hosting cost, latency, and operational complexity for no benefit here.
2. **Why store `aliases` separately?** Libraries frequently re-export symbols (e.g., `pydantic.main.BaseModel.dict` vs `pydantic.BaseModel.dict`). Separating aliases avoids duplicating edges.
3. **Why compare versions with `packaging.version.Version` instead of strings?** String comparison treats `"1.9" > "1.10"`, which breaks real version boundaries.
4. **How do you prevent SQL injection?** Every query uses `?` parameter binding and the SQLite connection is opened with `?mode=ro`.
5. **What happens if `graph.db` has no evidence for a symbol?** The app returns "No known issue found ... This does not prove the code is correct" rather than claiming the code is safe.
