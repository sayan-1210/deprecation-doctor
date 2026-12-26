# Roadmap

| Phase | Build | Done when |
|---|---|---|
| 0 Setup | repo skeleton, tooling, Makefile, CI, private-safe .gitignore, push to GitHub | CI green on an empty app; gitleaks clean |
| 1 Analyzer | AST analyzer and status rule | unit tests pass with fixtures |
| 2 Graph (pydantic) | download, extractors, merge, graph.db, CLI | pydantic seed cases detected by the CLI |
| 3 Eval harness | golden set for pydantic, runner | precision and recall reported |
| 4 Retrieval | chunk, embed, SQLite FTS5 + NumPy RRF search | retrieval comparison recorded |
| 5 API | endpoints, LLM, verification, limits, headers | integration and security tests pass, degraded mode works |
| 6 UI | docs/UI_SPEC.md | Playwright and accessibility checks pass |
| 7 More libraries | pandas, numpy, sqlalchemy; full golden set | all EVALS targets met or gaps documented |
| 8 Ship | Docker, Render, weekly checks, CI reviewer | smoke test passes on LIVE_URL |
| 9 Launch | full audit, README, release | Definition of Done |

## Definition of Done
- [ ] Live URL works; smoke test passes
- [ ] All tests and CI green on a clean clone
- [ ] No open high or critical findings
- [ ] Real eval results on /evals and in README
- [ ] README complete with screenshots and limitations
- [ ] Weekly workflow has run once by manual trigger and passed
- [ ] v1.0.0 released
- [ ] docs/LAUNCH_REPORT.md written
