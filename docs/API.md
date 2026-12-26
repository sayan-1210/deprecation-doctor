# API

## POST /api/check
Request: `{"code": str (1..20000 chars), "library": "pydantic|pandas|numpy|sqlalchemy", "version": str (from manifest)}`

Response:
```json
{
  "findings": [{
    "line": 3, "symbol": "pydantic.BaseModel.dict", "status": "deprecated",
    "since": "2.0", "replacement": "model_dump", "explanation": "...",
    "citations": [{"title": "...", "url": "https://...", "quote": "..."}]
  }],
  "suggested_code": "string or null",
  "degraded": false,
  "notices": []
}
```

## POST /api/ask
Request: `{"question": str (3..500), "library": str, "version": str}`
Response: `{"answer": str, "citations": [...], "found": bool}`

## GET /api/libraries
Libraries and versions from the manifest.

## GET /api/evals
Contents of evals/results/latest.json.

## GET /health
`{"status":"ok","commit":"..."}`. No external calls, so it stays cheap.

## Errors
`{"error": {"code": "...", "message": "..."}}`
400 bad input, 413 body over 64 KB, 422 syntax error (with line), 429 rate limit (with Retry-After), 503 dependency down (only /api/ask; /api/check degrades instead).

## Limits
Per IP: 5 per minute and 30 per day on POST routes. Global daily LLM cap. Same-origin only, no CORS. Disable /docs and /openapi.json in production.
