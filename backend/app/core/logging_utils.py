"""Safe metadata-only request logging (never logs snippets, questions, or secrets)."""

from __future__ import annotations

import logging

logger = logging.getLogger("deprecation_doctor")


def log_request_meta(
    *,
    route: str,
    library: str,
    version: str,
    input_chars: int,
    status_code: int,
    elapsed_ms: float,
    degraded: bool = False,
    findings_count: int | None = None,
) -> None:
    """Log strictly non-sensitive operational metrics."""
    extra = f" findings={findings_count}" if findings_count is not None else ""
    logger.info(
        "route=%s library=%s version=%s chars=%d status=%d elapsed_ms=%.1f degraded=%s%s",
        route,
        library,
        version,
        input_chars,
        status_code,
        elapsed_ms,
        degraded,
        extra,
    )
