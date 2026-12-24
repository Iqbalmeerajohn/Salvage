"""Token-bucket rate limiter for the public write endpoints.

Each caller has a bucket that refills at a steady rate, so short bursts pass and
sustained floods do not. O(1) per request; an LRU bound keeps memory constant no
matter how many distinct callers appear.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict


class TokenBucket:
    # ponytail: per-process state. On serverless each instance counts separately;
    # move the buckets to Redis if an exact global limit is ever needed.
    def __init__(self, capacity: int, refill_per_second: float, max_callers: int = 10_000) -> None:
        self.capacity = capacity
        self.rate = refill_per_second
        self.max_callers = max_callers
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, caller: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            tokens, last = self._buckets.pop(caller, (float(self.capacity), now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            ok = tokens >= 1
            self._buckets[caller] = (tokens - ok, now)
            if len(self._buckets) > self.max_callers:
                self._buckets.popitem(last=False)
            return ok
