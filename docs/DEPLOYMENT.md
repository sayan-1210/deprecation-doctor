# GitHub and deployment

## GitHub
1. `git init -b main`. Check `git status` shows no .env before the first commit.
2. `gh repo create deprecation-doctor --public --source=. --push`. Run gitleaks before this first push.
3. Set description and topics. Enable Dependabot alerts, secret scanning with push protection, and CodeQL (use `gh api`).
4. Protect main from force pushes and deletion.
5. Repo variable `LIVE_URL`. (No Qdrant secrets needed; retrieval runs locally from committed `data/retrieval.db`.)

## Docker
Multi-stage: Node builds frontend; Python slim installs locked dependencies; copy app, built frontend, data. Non-root. Listen on `0.0.0.0:$PORT`, one worker.

## Render (free)
render.yaml is in the repo root. When the code is pushed and CI is green, write **RENDER STEP** under "Needs me" in docs/PROGRESS.md (the user creates the Blueprint and enters keys). After LIVE_URL exists, run the smoke test.
Rollback: Render dashboard > previous deploy > Rollback, or `git revert` and push.

## Scheduled checks (`.github/workflows/weekly.yml`)
Weekly plus manual trigger:
- smoke test on LIVE_URL (allow 90 s for wake-up)
- pip-audit, npm audit, gitleaks
On failure, open a GitHub issue (only this job gets `issues: write`).
GitHub may pause schedules in inactive repositories: note this in the README.

## CI reviewer (`.github/workflows/deprecation-check.yml`)
On pull_request, run the CLI on changed Python files and emit `::warning file=,line=::` annotations and a job summary. Read-only permissions, no secrets.

## Launch
Release v1.0.0, README with live link and screenshots, and docs/LAUNCH_POST.md with a short draft post for the user to publish. Do not post anywhere yourself.

## Repo settings the README and SECURITY.md rely on
Enable private vulnerability reporting. Add an MIT LICENSE file (year 2026, holder: the GitHub account's display name).
