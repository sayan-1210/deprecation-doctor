# Blockers and human actions

## 1. Instruction conflict: local-only files vs `git mv` / committing `AGENTS.md` and `PROGRESS.md`
An earlier instruction in this session explicitly required:
- Stop tracking `.agents/`, `AGENTS.md`, `PROMPT.md`, `START_HERE.md`, `docs/PROGRESS.md`, `docs/README_TEMPLATE.md`, `docs/LAUNCH_POST.md`, and `docs/LAUNCH_REPORT.md`, keep them locally in `.git/info/exclude`, and **never commit them**.

The latest request asks to:
- `git mv PROMPT.md docs/ai-workflow/` and `git mv START_HERE.md docs/ai-workflow/`, keep `AGENTS.md`, and update `PROGRESS.md`.

Because those files are currently untracked and excluded per the earlier "never commit" instruction, they were **not** committed or moved with `git mv`. `docs/PROGRESS.md` was updated locally only.

**Human decision needed:**
- If you want to keep those files private/local-only, no action is needed.
- If you now want `AGENTS.md` and `docs/ai-workflow/{PROMPT.md,START_HERE.md}` tracked on GitHub again, confirm explicitly and I will remove them from `.git/info/exclude`, run the moves, and commit them in a separate PR/commit.

## 2. Six open Dependabot PRs left unmerged (`#5`–`#10`)
All six have failing CI checks and are major version bumps (details in `docs/PR_REVIEW.md`):
- **PR #5** (`python:3.12-slim` → `3.15-slim`): fails `Trivy scan (fail on fixable high/critical)`.
- **PR #6** (`eslint` `9.39.5` → `10.17.0`): fails frontend checks and Docker build.
- **PR #7** (`eslint-plugin-react-hooks` `5.2.0` → `7.1.1`): fails frontend checks.
- **PR #8** (`@eslint/js` `9.39.5` → `10.0.1`): fails frontend checks and Docker build.
- **PR #9** (`@vitejs/plugin-react` `4.7.0` → `6.4.0`): fails frontend checks and Docker build.
- **PR #10** (`@testing-library/jest-dom` `6.9.1` → `8.0.0`): fails frontend checks and Docker build.

**Human step:** close these if you prefer to stay on Python 3.12 / ESLint 9 / Vite 6, or upgrade them together in dedicated migration branches with CI green.

## 3. Existing remote tag `v1.0.0`
Remote tag `v1.0.0` still points to the pre-cleanup commit (`436a2d0`) because tags were not rewritten without explicit approval.
- **Human step (optional):** if you want `v1.0.0` to point to a post-cleanup commit, move it manually or cut a new patch tag (e.g., `v1.0.1`) from `main`.
