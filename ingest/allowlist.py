"""Strict URL allowlist and safe HTTP fetching for offline ingestion (T10)."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

import httpx

ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "docs.pydantic.dev",
        "pydantic.dev",
        "pandas.pydata.org",
        "numpy.org",
        "docs.sqlalchemy.org",
        "github.com",
        "raw.githubusercontent.com",
        "api.github.com",
        "pypi.org",
        "files.pythonhosted.org",
    }
)

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 15 * 1024 * 1024  # 15 MB


class DisallowedURLError(ValueError):
    """Raised when an ingestion URL or redirect target is not on the allowlist."""


def validate_url(url: str) -> str:
    """Validate scheme is HTTPS and host is explicitly allowlisted."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise DisallowedURLError(f"Only https:// URLs are allowed, got: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise DisallowedURLError(f"Host {host!r} is not on the official ingestion allowlist.")
    return url


def fetch_allowed_bytes(
    url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = 30.0,
) -> tuple[str, bytes]:
    """Fetch URL content while verifying the allowlist on every redirect hop.

    Returns ``(final_url, body_bytes)``.
    """
    current = validate_url(url)
    owns_client = client is None
    http = client or httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": "deprecation-doctor-ingest/0.1 (static-docs-fetcher)"},
    )
    try:
        for _ in range(MAX_REDIRECTS + 1):
            response = http.get(current)
            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise DisallowedURLError(f"Redirect without Location header from {current}")
                next_url = urljoin(current, location)
                current = validate_url(next_url)
                continue
            response.raise_for_status()
            content = response.content
            if len(content) > MAX_RESPONSE_BYTES:
                raise ValueError(f"Response from {current} exceeds {MAX_RESPONSE_BYTES} bytes.")
            return current, content
        raise DisallowedURLError(f"Too many redirects fetching {url}")
    finally:
        if owns_client:
            http.close()


def fetch_allowed_text(
    url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = 30.0,
) -> tuple[str, str]:
    """Fetch UTF-8 text from an allowlisted HTTPS URL."""
    final_url, data = fetch_allowed_bytes(url, client=client, timeout=timeout)
    return final_url, data.decode("utf-8", errors="replace")
