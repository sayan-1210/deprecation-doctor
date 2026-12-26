---
name: quality-gate
description: Run after every roadmap phase and before every release to verify lint, types, tests, build and behaviour.
---
# Quality gate

1. `make lint` (ruff check, ruff format --check, mypy --strict, eslint, tsc --noEmit).
2. `make test`. Backend line coverage must be at least 85%, analyzer and graph at least 90%.
3. `make build`.
4. If an API exists: start the app and call every endpoint with one valid and one invalid request.
5. If a UI exists: open it in the browser agent, run the flows in docs/TEST_PLAN.md, at 1280px and 360px. Save screenshots to docs/screenshots/.
6. Review your own diff: unused code, unhandled errors, missing tests, claims in docs that the code does not support.
7. Fix everything found, then start again from step 1.
8. Write the real results (counts, coverage) in docs/PROGRESS.md.

Skip only steps for things that do not exist yet, and say which.
