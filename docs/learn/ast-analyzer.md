# Module: Static AST analyzer (`backend/app/analyzer/ast_analyzer.py`)

- [ ] I rewrote this myself

## What it does
Parses untrusted Python text using `ast.parse` only, checks AST node count and nesting depth, walks scopes to track import aliases, shadowing, type annotations, factory return types, and `BaseModel` subclasses, and emits `ResolvedSymbol` records tagged `confirmed` or `possible`.

## Why this design
- Executing or importing user code (or even third-party packages) is unsafe (RCE risk).
- Separating confirmed receivers from unknown receivers keeps false positives low: `items = []; items.append(1)` is ignored, while `def f(x): x.append(1)` is labeled `possible`, never `confirmed`.

## Tiny worked example
```python
import pandas as pd
df = pd.read_csv("a.csv")
df.append({"x": 1})
```
1. `Import` records alias `pd -> pandas`.
2. `Assign` sees `pd.read_csv(...)`, checks `KNOWN_FACTORY_RETURNS["pandas.read_csv"]` -> `pandas.DataFrame`, stores `var_types["df"] = "pandas.DataFrame"`.
3. `Call` on `df.append` emits `ResolvedSymbol(line=3, symbol_path="pandas.DataFrame.append", kind="method_call", confidence="confirmed")`.

## Edge cases
- Shadowed imports (`def f(validator): validator("x")`): parameter shadows the imported symbol in `fn_scope`, so line 1 is emitted but the inner call is not.
- Null bytes (`\x00`), syntax errors, >20,000 chars, >10,000 AST nodes, or nesting depth >100 return structured `AnalysisError` objects instead of raising.
- Transitive `BaseModel` subclasses (`Admin(User)` where `User(BaseModel)`) use a `_seen` set to avoid cycles.
- Nested `class Config` inside a `BaseModel` subclass emits both `pydantic.BaseModel.Config` and `pydantic.BaseModel.Config.<attr>`.

## Complexity
- Time: $O(n)$ in the number of AST nodes ($n \le 10,000$).
- Space: $O(d + s)$ for recursion/stack depth $d$ and scope symbol tables $s$.

## Five interview questions
1. **Why not use `eval`/`exec` or inspect objects at runtime?** Untrusted user code could run arbitrary commands, read secrets, or crash the host. Static `ast.parse` only builds a syntax tree.
2. **How do you prevent `list.append` from triggering `DataFrame.append`?** Builtin literals (`[]`, `{}`) and constructors (`list()`) map to `builtins.<type>`; calls on `builtins.*` or non-Pydantic `user.*` classes are skipped.
3. **Why use a `possible` status instead of dropping unknown receivers?** Single-file snippets often omit imports or annotations (e.g., `def f(df): df.append(row)`). Surfacing a visually distinct `possible` finding warns the user without polluting confirmed precision.
4. **How do you defend against pathological deeply nested inputs?** Input length is capped at 20,000 chars, AST complexity is checked iteratively against 10,000 nodes and depth 100, and `RecursionError`/`MemoryError`/`ValueError` are caught.
5. **What can this analyzer NOT handle?** Cross-file imports, dynamic `getattr`/`setattr`, runtime monkey-patching, and complex generic type inference beyond simple annotations and the factory table.
