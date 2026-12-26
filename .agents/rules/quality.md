---
trigger: always_on
---
# Quality rules

- Write the test with the feature, in the same commit.
- Every bug fix starts with a failing test.
- Run the code. "It should work" is not a result.
- Before using a library call, check the installed version's signature or official docs.
- Treat deprecation warnings from our own code as test failures (`filterwarnings = error::DeprecationWarning`; list any third-party exception with a reason).
- Small commits. Never commit a broken main branch.
- Keep it simple: no feature that is not in docs/PRD.md.
- Update docs/PROGRESS.md after each task and docs/DECISIONS.md for each choice.
