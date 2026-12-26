# Product requirements

## Problem
Developers copy outdated tutorials and use Python APIs that were deprecated or removed.

## Users
Students and developers upgrading or learning a library.

## Libraries in v1
pydantic, pandas, numpy, sqlalchemy. Build pydantic end to end first, then add the others.
Versions offered: for each library, the last release of each recent minor line, from the oldest version needed by the seed cases up to the latest stable on PyPI. Read the list from PyPI at ingest time and store it in data/manifest.json.

## Features
1. **Check code** (core): paste Python, choose library and target version, get findings.
   Each finding: line number, symbol, status (removed / deprecated / legacy / possible), since which version, replacement, short explanation, citation link with the quoted evidence.
   Plus: a suggested updated snippet, shown as a diff, labelled "AI suggestion, review before use".
2. **Ask the docs**: a question about one library and version, answered only from retrieved official docs, with citations. If retrieval is weak, say it was not found.
3. **Eval dashboard** at /evals: latest scores from evals/results/latest.json.
4. **CI reviewer**: a CLI `python -m app.cli check <paths> --library pydantic --version X` and a GitHub Action that runs it on changed files and prints warnings. Uses no LLM and no secrets.

## Behaviour that matters
- "No known issue found" is never worded as "your code is correct".
- A "possible" finding (receiver type unknown) is visually different from a confirmed one.
- If the LLM is unavailable or over quota, findings still appear from the graph, with a notice.
- Syntax error in the snippet: show the line and message.

## Out of scope for v1
Accounts, history, other languages, running user code, private packages, payments.

## Success
- Eval targets in docs/EVALS.md met
- A first-time visitor gets a result in under 3 clicks after pasting
- A warm check returns graph findings in under 3 s
