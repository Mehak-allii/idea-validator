"""Per-domain rate limiter: at least min_interval_s between calls to one host."""
from __future__ import annotations

import threading
import time


class RateLimiter:
    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self._clock = clock
        self._sleep = sleep

    def wait(self, host: str, min_interval_s: float) -> float:
        """Block until the host may be called again. Returns seconds waited."""
        with self._lock:
            now = self._clock()
            last = self._last.get(host)
            delay = 0.0 if last is None else max(0.0, min_interval_s - (now - last))
            self._last[host] = now + delay
        if delay:
            self._sleep(delay)
        return delay
