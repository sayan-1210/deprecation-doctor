"""Thread-safe bounded in-memory LRU cache for /api/check responses."""

from __future__ import annotations

import hashlib
from collections import OrderedDict
from threading import Lock
from typing import Any


class ResponseLRUCache:
    """Small LRU cache keyed by SHA-256 of (code, library, version)."""

    def __init__(self, max_entries: int = 256) -> None:
        self._max_entries = max(1, max_entries)
        self._data: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = Lock()

    @staticmethod
    def make_key(code: str, library: str, version: str) -> str:
        payload = f"{library}\x00{version}\x00{code}".encode()
        return hashlib.sha256(payload).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            self._data.move_to_end(key)
            return dict(item)

    def set(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = dict(value)
            while len(self._data) > self._max_entries:
                self._data.popitem(last=False)
