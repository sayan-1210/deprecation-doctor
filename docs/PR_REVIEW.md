# Pull request review

Date: 2026-12-27
Base branch: `main` (`c85019f`, CI and CodeQL green)

## Summary

Six Dependabot pull requests are open. None were merged because all six have failing CI checks and are major version bumps.

| PR | Title | Failing checks | Decision | Reason |
|---|---|---|---|---|
| #5 | `chore(deps): bump python from 3.12-slim to 3.15-slim` | `Docker build and Trivy scan` (`Trivy scan (fail on fixable high/critical)`) | Leave open | CI red (Trivy failure) and unrequested Python major runtime bump (project targets Python 3.12). |
| #6 | `chore(deps-dev): bump eslint from 9.39.5 to 10.17.0 in /frontend` | `Frontend lint, types, tests, build` (`Check frontend checks`), `Docker build and Trivy scan` (`Build image`) | Leave open | CI red; major ESLint bump incompatible with current plugins/config. |
| #7 | `chore(deps-dev): bump eslint-plugin-react-hooks from 5.2.0 to 7.1.1 in /frontend` | `Frontend lint, types, tests, build` (`Check frontend checks`) | Leave open | CI red; major plugin bump. |
| #8 | `chore(deps-dev): bump @eslint/js from 9.39.5 to 10.0.1 in /frontend` | `Frontend lint, types, tests, build` (`Check frontend checks`), `Docker build and Trivy scan` (`Build image`) | Leave open | CI red; major bump requires coordinated ESLint 10 migration. |
| #9 | `chore(deps-dev): bump @vitejs/plugin-react from 4.7.0 to 6.4.0 in /frontend` | `Frontend lint, types, tests, build` (`Check frontend checks`), `Docker build and Trivy scan` (`Build image`) | Leave open | CI red; major bump incompatible with Vite 6. |
| #10 | `chore(deps-dev): bump @testing-library/jest-dom from 6.9.1 to 8.0.0 in /frontend` | `Frontend lint, types, tests, build` (`Check frontend checks`), `Docker build and Trivy scan` (`Build image`) | Leave open | CI red; major bump. |

Previously closed Dependabot PRs (`#1` node 26-slim, `#2` griffe 2.5.0, `#3` google-genai 3.12.0, `#4` mypy 2.5.0) were automatically closed after an earlier repository cleanup push.

Note: Local checkout tests were not re-run individually on each PR branch because all six PRs already fail required CI checks on GitHub (`Frontend` and/or `Docker/Trivy`). See `BLOCKERS.md`.
