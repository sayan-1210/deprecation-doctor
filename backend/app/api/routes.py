"""FastAPI route handlers for /api/check, /api/ask, /api/libraries, and /api/evals."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.analyzer.ast_analyzer import analyze_code
from app.api.schemas import (
    AskRequest,
    AskResponse,
    CheckRequest,
    CheckResponse,
    CitationSchema,
    FindingSchema,
)
from app.core.cache import ResponseLRUCache
from app.core.logging_utils import log_request_meta
from app.core.rate_limit import RateLimiter, extract_client_ip
from app.core.redact import redact_secrets
from app.graph.store import GraphFinding, GraphStore
from app.llm.client import LLMCallContext, LLMClient
from app.llm.verifier import filter_known_citations, verify_suggested_code
from app.retrieval.embeddings import Embedder
from app.retrieval.store import RetrievalStore, RetrievedChunk

logger = logging.getLogger("deprecation_doctor")
router = APIRouter(prefix="/api")

_WEAK_ASK_MIN_SCORE = 0.005


def _error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    line: int | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error_obj: dict[str, Any] = {"code": code, "message": message}
    if line is not None:
        error_obj["line"] = line
    return JSONResponse(status_code=status_code, content={"error": error_obj}, headers=headers)


def _load_manifest(request: Request) -> dict[str, Any]:
    return dict(request.app.state.manifest)


def _validate_version(manifest: dict[str, Any], library: str, version: str) -> bool:
    lib_info = manifest.get("libraries", {}).get(library)
    if not isinstance(lib_info, dict):
        return False
    versions = lib_info.get("versions", [])
    return version in versions


def _default_explanation(finding: GraphFinding, library: str, version: str) -> str:
    since = f" since {finding.since}" if finding.since else ""
    rep = f" Use {finding.replacement} instead." if finding.replacement else ""
    if finding.status == "possible" and finding.underlying_status:
        return (
            f"Possible match: receiver type is unknown, but {finding.symbol} is "
            f"{finding.underlying_status}{since} in {library} {version}.{rep}"
        )
    return f"{finding.symbol} is {finding.status}{since} in {library} {version}.{rep}"


@router.get("/libraries")
async def get_libraries(request: Request) -> JSONResponse:
    manifest = _load_manifest(request)
    libs: dict[str, Any] = {}
    for name, info in manifest.get("libraries", {}).items():
        if isinstance(info, dict):
            libs[name] = {
                "versions": list(info.get("versions", [])),
                "latest": info.get("latest"),
            }
    return JSONResponse({"libraries": libs})


@router.get("/evals")
async def get_evals(request: Request) -> JSONResponse:
    path = request.app.state.settings.evals_results_path
    if not path.exists():
        return _error_response(404, "not_found", "Evaluation results are not available yet.")
    data = json.loads(path.read_text(encoding="utf-8"))
    return JSONResponse(data)


@router.post("/check")
async def check_code(payload: CheckRequest, request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    manifest = _load_manifest(request)
    if not _validate_version(manifest, payload.library, payload.version):
        return _error_response(
            400,
            "invalid_version",
            f"Version {payload.version!r} is not supported for {payload.library}.",
        )

    limiter: RateLimiter = request.app.state.rate_limiter
    client_ip = extract_client_ip(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
    )
    rate = limiter.check_ip(client_ip)
    if not rate.allowed:
        log_request_meta(
            route="/api/check",
            library=payload.library,
            version=payload.version,
            input_chars=len(payload.code),
            status_code=429,
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        )
        return _error_response(
            429,
            "rate_limited",
            "Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(rate.retry_after_seconds)},
        )

    cache: ResponseLRUCache = request.app.state.cache
    cache_key = cache.make_key(payload.code, payload.library, payload.version)
    cached = cache.get(cache_key)
    if cached is not None:
        log_request_meta(
            route="/api/check",
            library=payload.library,
            version=payload.version,
            input_chars=len(payload.code),
            status_code=200,
            elapsed_ms=(time.perf_counter() - t0) * 1000,
            degraded=bool(cached.get("degraded", False)),
            findings_count=len(cached.get("findings", [])),
        )
        return JSONResponse(cached)

    analysis = analyze_code(payload.code)
    if not analysis.ok and analysis.error is not None:
        status = 422 if analysis.error.code == "syntax_error" else 400
        return _error_response(
            status,
            analysis.error.code,
            analysis.error.message,
            line=analysis.error.line,
        )

    graph_store: GraphStore | None = request.app.state.graph_store
    if graph_store is None:
        return _error_response(503, "graph_unavailable", "Symbol graph is temporarily unavailable.")

    graph_findings, notes = graph_store.check_symbols(
        analysis.symbols,
        payload.library,
        payload.version,
    )
    notices = list(notes)
    degraded = False
    suggested_code: str | None = None
    explanation_map: dict[str, str] = {}

    if graph_findings:
        retrieval_store: RetrievalStore | None = request.app.state.retrieval_store
        embedder: Embedder | None = request.app.state.embedder
        llm_client: LLMClient | None = request.app.state.llm_client
        retrieved_chunks: list[RetrievedChunk] = []

        if retrieval_store is not None:
            try:
                seen_chunk_ids: set[str] = set()
                for gf in graph_findings[:5]:
                    q_text = f"{gf.symbol} {gf.replacement or ''} {payload.library}"
                    q_vec = embedder.embed_query(q_text) if embedder is not None else None
                    hits = retrieval_store.search_hybrid(
                        q_text,
                        q_vec,
                        payload.library,
                        payload.version,
                        top_k=2,
                        exact_symbol=gf.symbol,
                    )
                    for hit in hits:
                        if hit.chunk_id not in seen_chunk_ids:
                            seen_chunk_ids.add(hit.chunk_id)
                            retrieved_chunks.append(hit)
            except Exception as exc:
                logger.warning("Retrieval failed during /api/check: %s", type(exc).__name__)
                degraded = True
                notices.append(
                    "Documentation retrieval is unavailable; showing verified graph findings only."
                )

        if llm_client is not None and limiter.consume_llm_budget():
            try:
                redacted_code, redactions = redact_secrets(payload.code)
                if redactions > 0:
                    notices.append(
                        f"Redacted {redactions} potential secret(s) before requesting explanation."
                    )
                llm_out = llm_client.explain_findings(
                    LLMCallContext(
                        library=payload.library,
                        version=payload.version,
                        code=redacted_code,
                        findings=graph_findings,
                        chunks=retrieved_chunks,
                    )
                )
                for exp in llm_out.explanations:
                    explanation_map[exp.symbol] = exp.explanation
                suggested_code, omit_notice = verify_suggested_code(
                    llm_out.suggested_code,
                    library=payload.library,
                    version=payload.version,
                    graph_store=graph_store,
                )
                if omit_notice:
                    notices.append(omit_notice)
            except Exception as exc:
                logger.warning("LLM explanation failed during /api/check: %s", type(exc).__name__)
                degraded = True
                notices.append(
                    "AI explanations are temporarily unavailable; showing verified graph findings."
                )
        else:
            degraded = True
            notices.append(
                "AI explanations are unavailable or daily quota reached; "
                "showing verified graph findings."
            )

    findings_out = [
        FindingSchema(
            line=gf.line,
            symbol=gf.symbol,
            status=gf.status,
            since=gf.since,
            replacement=gf.replacement,
            explanation=explanation_map.get(
                gf.symbol,
                _default_explanation(gf, payload.library, payload.version),
            ),
            citations=[
                CitationSchema(title=c.title, url=c.url, quote=c.quote) for c in gf.citations
            ],
        )
        for gf in graph_findings
    ]

    response_model = CheckResponse(
        findings=findings_out,
        suggested_code=suggested_code,
        degraded=degraded,
        notices=notices,
    )
    body = response_model.model_dump()
    if not degraded:
        cache.set(cache_key, body)

    log_request_meta(
        route="/api/check",
        library=payload.library,
        version=payload.version,
        input_chars=len(payload.code),
        status_code=200,
        elapsed_ms=(time.perf_counter() - t0) * 1000,
        degraded=degraded,
        findings_count=len(findings_out),
    )
    return JSONResponse(body)


@router.post("/ask")
async def ask_docs(payload: AskRequest, request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    manifest = _load_manifest(request)
    if not _validate_version(manifest, payload.library, payload.version):
        return _error_response(
            400,
            "invalid_version",
            f"Version {payload.version!r} is not supported for {payload.library}.",
        )

    limiter: RateLimiter = request.app.state.rate_limiter
    client_ip = extract_client_ip(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
    )
    rate = limiter.check_ip(client_ip)
    if not rate.allowed:
        return _error_response(
            429,
            "rate_limited",
            "Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(rate.retry_after_seconds)},
        )

    retrieval_store: RetrievalStore | None = request.app.state.retrieval_store
    embedder: Embedder | None = request.app.state.embedder
    llm_client: LLMClient | None = request.app.state.llm_client
    if retrieval_store is None or llm_client is None:
        return _error_response(
            503,
            "service_unavailable",
            "Ask the docs is temporarily unavailable. Try again later.",
        )

    redacted_q, _ = redact_secrets(payload.question)
    try:
        q_vec = embedder.embed_query(redacted_q) if embedder is not None else None
        chunks = retrieval_store.search_hybrid(
            redacted_q,
            q_vec,
            payload.library,
            payload.version,
            top_k=5,
        )
    except Exception as exc:
        logger.warning("Retrieval failed during /api/ask: %s", type(exc).__name__)
        return _error_response(
            503,
            "retrieval_unavailable",
            "Documentation search is temporarily unavailable.",
        )

    if not chunks or chunks[0].score < _WEAK_ASK_MIN_SCORE:
        resp = AskResponse(
            answer=(
                f"I could not find a clear answer for that in the indexed "
                f"{payload.library} {payload.version} documentation."
            ),
            citations=[],
            found=False,
        )
        return JSONResponse(resp.model_dump())

    if not limiter.consume_llm_budget():
        return _error_response(
            429,
            "daily_quota_reached",
            "Daily AI quota has been reached. Please try again tomorrow.",
            headers={"Retry-After": "3600"},
        )

    try:
        llm_out = llm_client.answer_question(
            question=redacted_q,
            library=payload.library,
            version=payload.version,
            chunks=chunks,
        )
    except Exception as exc:
        logger.warning("LLM failed during /api/ask: %s", type(exc).__name__)
        return _error_response(
            503,
            "llm_unavailable",
            "The AI answer service is temporarily unavailable.",
        )

    allowed_urls = {c.url for c in chunks}
    verified_citations = filter_known_citations(llm_out.citations, allowed_urls)
    found = llm_out.found and bool(verified_citations)
    answer = llm_out.answer
    if llm_out.found and not verified_citations:
        answer = (
            f"I could not verify a supporting source citation in the indexed "
            f"{payload.library} {payload.version} documentation."
        )

    resp = AskResponse(
        answer=answer,
        citations=[
            CitationSchema(title=c.title, url=c.url, quote=c.quote) for c in verified_citations
        ],
        found=found,
    )
    log_request_meta(
        route="/api/ask",
        library=payload.library,
        version=payload.version,
        input_chars=len(payload.question),
        status_code=200,
        elapsed_ms=(time.perf_counter() - t0) * 1000,
    )
    return JSONResponse(resp.model_dump())
