"""A token bucket for each sender, kept in the memory of this process."""

from __future__ import annotations

import math


class RateLimiter:
    """Each key may make `burst` requests at once and gets back `per_minute` of them each minute.

    Not thread safe: call it from the event loop only.
    """

    def __init__(self, per_minute: int, burst: int) -> None:
        self._per_second = per_minute / 60
        self._burst = burst
        self._buckets: dict[str, tuple[float, float]] = {}  # key: (tokens left, when counted)

    def wait(self, key: str, now: float) -> int:
        """Count one request. 0 when it may go on, otherwise the whole seconds until one may."""
        if not self._per_second:
            return 0
        tokens, then = self._buckets.get(key, (self._burst, now))
        # The clock can be set back. That must not take tokens away.
        tokens = min(self._burst, tokens + max(0.0, now - then) * self._per_second)
        if tokens < 1:
            self._buckets[key] = (tokens, now)
            return math.ceil((1 - tokens) / self._per_second)
        self._buckets[key] = (tokens - 1, now)
        return 0
