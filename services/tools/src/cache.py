"""Small in-process TTL cache for fetched responses."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from typing import Any, Optional


class TTLCache:
    def __init__(self, max_items: int = 2000, clock=time.monotonic):
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self._max = max_items
        self._clock = clock

    @staticmethod
    def key(method: str, url: str, body: Any) -> str:
        raw = json.dumps([method.upper(), url, body], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires, value = item
            if expires < self._clock():
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_s: float) -> None:
        with self._lock:
            if len(self._data) >= self._max:
                self._data.pop(next(iter(self._data)))
            self._data[key] = (self._clock() + ttl_s, value)
