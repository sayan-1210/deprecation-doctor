"""Secret redaction applied to untrusted code and questions before calling any LLM (T8)."""

from __future__ import annotations

import re

_REDACTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "PRIVATE_KEY",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
    ),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{30,}\b")),
    ("OPENAI_STYLE_KEY", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("GITHUB_PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("BEARER_TOKEN", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")),
    (
        "CONN_STRING",
        re.compile(
            r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s]+:[^@\s]+@"
        ),
    ),
    (
        "ASSIGNED_SECRET",
        re.compile(
            r"(?i)(\b(?:api_?key|secret|token|password|passwd|access_?key|client_?secret)"
            r"\s*[:=]\s*)(['\"])[^'\"]{6,}\2"
        ),
    ),
)


def redact_secrets(text: str) -> tuple[str, int]:
    """Replace likely secrets with ``[REDACTED_<TYPE>]`` placeholders.

    Returns ``(redacted_text, replacement_count)``.
    """
    redacted = text
    total = 0
    for label, pattern in _REDACTION_PATTERNS:
        if label == "ASSIGNED_SECRET":
            redacted, count = pattern.subn(rf"\1\2[REDACTED_{label}]\2", redacted)
        elif label == "CONN_STRING":

            def _mask_conn(match: re.Match[str]) -> str:
                raw = match.group(0)
                scheme, rest = raw.split("://", 1)
                user = rest.split(":", 1)[0]
                return f"{scheme}://{user}:[REDACTED_PASSWORD]@"

            redacted, count = pattern.subn(_mask_conn, redacted)
        else:
            redacted, count = pattern.subn(f"[REDACTED_{label}]", redacted)
        total += count
    return redacted, total
