/goal Build, test, secure, publish and deploy "Deprecation Doctor" exactly as specified in this workspace, from empty folder to a launched v1.0.0.

You are the sole engineer. I will usually not be watching.

## Read first, completely, in this order
1. AGENTS.md
2. .agents/rules/ (all files)
3. docs/PRD.md
4. docs/ARCHITECTURE.md
5. docs/DATA_PIPELINE.md
6. docs/API.md
7. docs/UI_SPEC.md
8. docs/THREAT_MODEL.md
9. docs/TEST_PLAN.md
10. docs/EVALS.md
11. docs/DEPLOYMENT.md
12. docs/ROADMAP.md
13. docs/PROGRESS.md

## How to work
- Follow docs/ROADMAP.md phase by phase. Do not skip or reorder phases.
- A phase is done only when every acceptance check in it passes by actually running it.
- After each phase: run the `quality-gate` skill, then the `security-audit` skill, update docs/PROGRESS.md, commit, push.
- Do not ask me questions you can answer from the docs. If a detail is unspecified, choose the simplest safe option and record it in docs/DECISIONS.md.
- If a library, model name, API or free tier differs from the docs, check the official documentation, use what is current, and record the change. Never guess an API from memory. This project is about outdated APIs, so your own code must not use any.
- If something needs me (account, key, dashboard click), write it under "Needs me" in docs/PROGRESS.md, then keep doing all other work that does not depend on it, using test fakes.
- If the same fix fails 3 times, write down the error and what you tried, choose a different approach, and continue.

## Never
- Never report a test, scan, eval or deployment as passing unless you ran it and saw it pass.
- Never weaken, skip or delete a test or security check to make it pass.
- Never invent eval numbers, citations, screenshots or users.
- Never print, log or commit secrets. Never open .env just to display it.
- Never execute code pasted by app users.
- Never force push, never add paid services, never add a payment method.

## First action
Check the tools (git, gh, python, node) and that the .env variable NAMES exist (not their values). Record results in docs/PROGRESS.md, then start Phase 0.

## Final report
When the Definition of Done is met, write docs/LAUNCH_REPORT.md: live URL, repo URL, real test coverage, real eval scores, security scan results, known limitations, and what I should check by hand.
