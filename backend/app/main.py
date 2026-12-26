"""FastAPI application factory and entrypoint for Deprecation Doctor."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.core.cache import ResponseLRUCache
from app.core.config import Settings, load_settings
from app.core.rate_limit import RateLimiter
from app.graph.store import GraphStore
from app.llm.client import GeminiLLMClient, LLMClient
from app.retrieval.embeddings import Embedder, GeminiEmbedder
from app.retrieval.store import RetrievalStore

logger = logging.getLogger("deprecation_doctor")

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)


def _load_manifest_file(cfg: Settings) -> dict[str, Any]:
    if not cfg.manifest_path.exists():
        return {"libraries": {}}
    return dict(json.loads(cfg.manifest_path.read_text(encoding="utf-8")))


def create_app(
    settings: Settings | None = None,
    *,
    graph_store: GraphStore | None = None,
    retrieval_store: RetrievalStore | None = None,
    embedder: Embedder | None = None,
    llm_client: LLMClient | None = None,
    rate_limiter: RateLimiter | None = None,
    manifest: dict[str, Any] | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application (supports injected test fakes)."""
    cfg = settings or load_settings()
    docs_enabled = not cfg.is_production

    app = FastAPI(
        title="Deprecation Doctor",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = cfg
    app.state.manifest = manifest if manifest is not None else _load_manifest_file(cfg)
    app.state.cache = ResponseLRUCache(max_entries=256)
    app.state.rate_limiter = rate_limiter or RateLimiter(daily_llm_limit=cfg.daily_llm_limit)

    if graph_store is not None:
        app.state.graph_store = graph_store
    elif cfg.graph_db_path.exists():
        app.state.graph_store = GraphStore(cfg.graph_db_path)
    else:
        app.state.graph_store = None

    if retrieval_store is not None:
        app.state.retrieval_store = retrieval_store
    elif cfg.retrieval_db_path.exists():
        app.state.retrieval_store = RetrievalStore(cfg.retrieval_db_path)
    else:
        app.state.retrieval_store = None

    if embedder is not None:
        app.state.embedder = embedder
    elif cfg.gemini_api_key:
        app.state.embedder = GeminiEmbedder(
            api_key=cfg.gemini_api_key,
            model_name=cfg.embedding_model,
        )
    else:
        app.state.embedder = None

    if llm_client is not None:
        app.state.llm_client = llm_client
    elif cfg.gemini_api_key:
        app.state.llm_client = GeminiLLMClient(
            api_key=cfg.gemini_api_key,
            primary_model=cfg.llm_model,
            fallback_model=cfg.llm_fallback_model,
        )
    else:
        app.state.llm_client = None

    @app.middleware("http")
    async def security_and_size_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method == "POST":
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > cfg.max_body_bytes:
                        return _with_security_headers(
                            JSONResponse(
                                status_code=413,
                                content={
                                    "error": {
                                        "code": "payload_too_large",
                                        "message": "Request body exceeds the 64 KB limit.",
                                    }
                                },
                            )
                        )
                except ValueError:
                    return _with_security_headers(
                        JSONResponse(
                            status_code=400,
                            content={
                                "error": {
                                    "code": "bad_request",
                                    "message": "Invalid Content-Length header.",
                                }
                            },
                        )
                    )
            body = await request.body()
            if len(body) > cfg.max_body_bytes:
                return _with_security_headers(
                    JSONResponse(
                        status_code=413,
                        content={
                            "error": {
                                "code": "payload_too_large",
                                "message": "Request body exceeds the 64 KB limit.",
                            }
                        },
                    )
                )

        response = await call_next(request)
        return _with_security_headers(response)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return _with_security_headers(
            JSONResponse(
                status_code=400,
                content={
                    "error": {
                        "code": "bad_input",
                        "message": "Request failed input validation. Check your inputs and retry.",
                    }
                },
            )
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception on %s", request.url.path)
        return _with_security_headers(
            JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "internal_error",
                        "message": "An unexpected error occurred. Please try again later.",
                    }
                },
            )
        )

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "commit": cfg.git_commit})

    app.include_router(api_router)

    dist_dir = cfg.frontend_dist_dir
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        index_file = dist_dir / "index.html"

        @app.get("/evals")
        async def evals_spa() -> FileResponse:
            return FileResponse(str(index_file))

        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="static")

    return app


def _with_security_headers[RespT: Response](response: RespT) -> RespT:
    response.headers["Content-Security-Policy"] = CSP_HEADER
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


app = create_app()
