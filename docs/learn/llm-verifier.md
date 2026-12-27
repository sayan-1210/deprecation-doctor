# Module: LLM client and verifier (`backend/app/llm/`)

- [ ] I rewrote this myself

## What it does
`client.py` defines an `LLMClient` protocol with `GeminiLLMClient` (structured JSON output via `google-genai`, primary `gemini-3.1-flash-lite`, fallback `gemini-3.8-flash`, 20s timeout, up to 2 retries) and `FakeLLMClient` for offline tests. `verifier.py` enforces post-LLM guardrails: drops any citation whose URL was not retrieved or stored, and re-runs `analyze_code` + `GraphStore.check_symbols` on `suggested_code`, omitting it if it fails to parse or still contains confirmed `removed`/`deprecated` APIs.

## Why this design
- Facts come from the graph; wording comes from the LLM.
- Putting the LLM behind a protocol keeps the entire test suite fast, deterministic, and key-free.
- Verification treats LLM output as untrusted data rather than assuming the model followed the prompt.

## Tiny worked example
If the model returns `suggested_code = "user.dict()"` for `pydantic 2.14.4`:
1. `verify_suggested_code` parses it (`ok=True`).
2. `GraphStore.check_symbols` flags `pydantic.BaseModel.dict` (`deprecated`).
3. The verifier returns `(None, "AI suggested code was omitted because it still contained deprecated or removed APIs.")`.

## Edge cases
- Daily quota exhausted or Gemini 429/503 failure: `/api/check` catches the error, sets `degraded=True`, adds a notice, and still returns verified graph findings.
- Hallucinated citation URL (e.g. `https://evil.example.com/fake`): dropped by `filter_known_citations`; if `/api/ask` loses all citations, `found` becomes `False`.
- Prompt injection inside user code comments: inputs are wrapped in `<user_code>`, `<findings>`, and `<official_docs>` tags, and findings themselves never come from the LLM.

## Complexity
- Verification cost matches one extra static analysis pass: $O(n)$ in snippet AST nodes.
- Network latency dominates LLM calls (~1.4s warm observed on Render).

## Five interview questions
1. **Why not let the LLM detect deprecations directly?** In our 16-case stratified comparison, `gemini-3.1-flash-lite` alone achieved `0.4615` precision and a `0.3750` false-positive rate on clean code, whereas the graph pipeline hit `1.0000` / `0.0000`.
2. **What happens when Gemini is down?** `/api/check` degrades gracefully and returns graph findings with a notice; `/api/ask` returns HTTP 503 because it relies on retrieval + generation.
3. **Why verify `suggested_code` statically?** An LLM can accidentally keep a deprecated call or introduce a syntax error. Re-running the AST analyzer catches both before displaying the diff.
4. **How do you test LLM failure modes without spending quota?** Inject `FakeLLMClient(should_raise=True)` or configure it to return bad suggestions and unknown URLs.
5. **What does structured output (`response_schema`) solve—and not solve?** It guarantees valid JSON matching the Pydantic schema, but it does not guarantee factual accuracy or valid URLs—that is why `verifier.py` still runs afterwards.
