# Evaluation

## Golden set (evals/golden.jsonl), at least 80 cases, about 20 per library
Fields: id, library, version, code, expected [{symbol, status, replacement}], source_url.
- About 60% with issues, 25% clean modern code, 15% tricky (list.append, same method name on user classes, version just before a deprecation, aliased imports, injection text in comments)
- Start from evals/seed/seed_cases.yaml. **Verify every expected answer against the official source. Never create expected answers from our own graph or output.**
- Split: 60 development, 20 held out. Do not tune on held-out cases.

## Metrics and targets
| Metric | Target |
|---|---|
| Detection precision (confirmed findings) | >= 0.95 |
| Detection recall | >= 0.85 |
| Replacement accuracy | >= 0.90 |
| Citation validity (URL known and quote present) | 1.00 |
| Clean snippets with a confirmed finding | <= 0.05 |
| Ask: retrieval hit at 5 (25 questions) | >= 0.80 |

## Comparisons to record
BM25 only, dense only, hybrid (retrieval). Graph pipeline against the LLM alone (detection). Report whatever happens, including if the baseline wins somewhere.

Output: evals/results/latest.json plus a dated copy. Detection evals run in CI without keys and fail on a drop below target. LLM evals run by hand within quota, caching responses.
If a target is missed, show the real number, analyse failures in docs/EVAL_NOTES.md, and improve. Never edit the golden set to raise a score.
