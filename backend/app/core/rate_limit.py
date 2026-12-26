"""In-memory per-IP rate limiter and global daily LLM budget tracker (T5, T6)."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after_seconds: int = 0


class RateLimiter:
    """Sliding-window per-IP limiter (5/min, 30/day) and global daily LLM budget."""

    def __init__(
        self,
        *,
        per_minute: int = 5,
        per_day: int = 30,
        daily_llm_limit: int = 200,
    ) -> None:
        self._per_minute = per_minute
        self._per_day = per_day
        self._daily_llm_limit = max(0, daily_llm_limit)
        self._minute_hits: dict[str, deque[float]] = {}
        self._day_hits: dict[str, deque[float]] = {}
        self._llm_calls: deque[float] = deque()
        self._lock = Lock()

    def check_ip(self, client_ip: str, now: float | None = None) -> RateLimitResult:
        ts = now if now is not None else time.time()
        with self._lock:
            min_q = self._minute_hits.setdefault(client_ip, deque())
            while min_q and ts - min_q[0] >= 60.0:
                min_q.popleft()
            if len(min_q) >= self._per_minute:
                retry = max(1, int(60.0 - (ts - min_q[0])) + 1)
                return RateLimitResult(allowed=False, retry_after_seconds=retry)

            day_q = self._day_hits.setdefault(client_ip, deque())
            while day_q and ts - day_q[0] >= 86_400.0:
                day_q.popleft()
            if len(day_q) >= self._per_day:
                retry = max(1, int(86_400.0 - (ts - day_q[0])) + 1)
                return RateLimitResult(allowed=False, retry_after_seconds=retry)

            min_q.append(ts)
            day_q.append(ts)
            return RateLimitResult(allowed=True)

    def consume_llm_budget(self, now: float | None = None) -> bool:
        """Reserve one call from the global 24-hour LLM quota."""
        if self._daily_llm_limit == 0:
            return False
        ts = now if now is not None else time.time()
        with self._lock:
            while self._llm_calls and ts - self._llm_calls[0] >= 86_400.0:
                self._llm_calls.popleft()
            if len(self._llm_calls) >= self._daily_llm_limit:
                return False
            self._llm_calls.append(ts)
            return True


def extract_client_ip(x_forwarded_for: str | None, fallback_host: str | None) -> str:
    """Extract client IP safely (T6).

    Behind Render's reverse proxy, the proxy appends the real connecting IP to the
    right end of ``X-Forwarded-For``. Trusting the leftmost entry allows trivial spoofing.
    """
    if x_forwarded_for:
        parts = [p.strip() for p in x_forwarded_for.split(",") if p.strip()]
        if parts:
            return parts[-1]
    return fallback_host or "unknown"
