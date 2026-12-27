"""Unit tests for core LRU cache, rate limiter, and secret redaction."""

from __future__ import annotations

from app.core.cache import ResponseLRUCache
from app.core.rate_limit import RateLimiter, extract_client_ip
from app.core.redact import redact_secrets


def test_lru_cache_evicts_least_recently_used() -> None:
    cache = ResponseLRUCache(max_entries=2)
    k1 = cache.make_key("a", "pydantic", "2.14.4")
    k2 = cache.make_key("b", "pydantic", "2.14.4")
    k3 = cache.make_key("c", "pydantic", "2.14.4")

    cache.set(k1, {"v": 1})
    cache.set(k2, {"v": 2})
    assert cache.get(k1) == {"v": 1}  # k1 becomes most recently used
    cache.set(k3, {"v": 3})  # evicts k2

    assert cache.get(k2) is None
    assert cache.get(k1) == {"v": 1}
    assert cache.get(k3) == {"v": 3}


def test_rate_limiter_minute_day_and_llm_budget() -> None:
    limiter = RateLimiter(per_minute=2, per_day=3, daily_llm_limit=2)

    assert limiter.check_ip("10.0.0.1", now=0.0).allowed is True
    assert limiter.check_ip("10.0.0.1", now=10.0).allowed is True
    blocked_min = limiter.check_ip("10.0.0.1", now=20.0)
    assert blocked_min.allowed is False
    assert blocked_min.retry_after_seconds >= 1

    # After 60s window passes, 3rd daily request succeeds, 4th fails daily limit.
    assert limiter.check_ip("10.0.0.1", now=70.0).allowed is True
    blocked_day = limiter.check_ip("10.0.0.1", now=140.0)
    assert blocked_day.allowed is False
    assert blocked_day.retry_after_seconds > 60

    # Global LLM budget.
    assert limiter.consume_llm_budget(now=0.0) is True
    assert limiter.consume_llm_budget(now=1.0) is True
    assert limiter.consume_llm_budget(now=2.0) is False
    assert limiter.consume_llm_budget(now=86_401.0) is True

    # Zero budget always rejects.
    assert RateLimiter(daily_llm_limit=0).consume_llm_budget(now=0.0) is False


def test_extract_client_ip_prefers_rightmost_xff() -> None:
    assert extract_client_ip("1.1.1.1, 2.2.2.2, 198.51.100.4", "10.0.0.9") == "198.51.100.4"
    assert extract_client_ip(" , ", "10.0.0.9") == "10.0.0.9"
    assert extract_client_ip(None, None) == "unknown"


def test_redact_secrets_covers_common_token_formats() -> None:
    sample = "\n".join(
        [
            "-----BEGIN RSA PRIVATE KEY-----\nMIIE...\n-----END RSA PRIVATE KEY-----",
            "GKEY = 'AIza" + "A" * 35 + "'",
            "OKEY = 'sk-" + "B" * 24 + "'",
            "GH = 'ghp_" + "C" * 24 + "'",
            "PAT = 'github_pat_" + "D" * 24 + "'",
            "AWS = 'AKIA" + "1" * 16 + "'",
            "AUTH = 'Bearer abcdef1234567890'",
            "DB = 'postgresql://svc:mysecretpw@db.example:5432/prod'",
        ]
    )
    redacted, count = redact_secrets(sample)
    assert count >= 8
    for leaked in ("MIIE...", "AIza", "sk-BBB", "ghp_CCC", "github_pat_", "AKIA111", "mysecretpw"):
        assert leaked not in redacted
