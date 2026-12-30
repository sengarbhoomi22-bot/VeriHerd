"""Bounded process-local per-user sliding-window rate limiter.

LIMITATION: State lives in memory inside a single worker process and is NOT
shared across multiple backend workers or replicas. For multi-worker production
deployments, replace or back this limiter with a distributed store (e.g., Redis)
or edge/API-gateway rate limiting.
"""

from collections import OrderedDict, deque
import threading
import time


class BoundedUserRateLimiter:
    """Thread-safe LRU-bounded per-user sliding-window request limiter."""

    def __init__(self, *, max_users: int = 4096) -> None:
        self._max_users = max(1, max_users)
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(
        self,
        user_key: str,
        *,
        limit: int,
        window_seconds: int,
        now: float | None = None,
    ) -> bool:
        """Return True if the request is allowed and record it; False if rate-limited."""
        if limit <= 0 or window_seconds <= 0:
            return False

        timestamp = time.monotonic() if now is None else now
        cutoff = timestamp - float(window_seconds)

        with self._lock:
            bucket = self._buckets.get(user_key)
            if bucket is None:
                bucket = deque()
                self._buckets[user_key] = bucket
                while len(self._buckets) > self._max_users:
                    self._buckets.popitem(last=False)
            else:
                self._buckets.move_to_end(user_key)

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                return False

            bucket.append(timestamp)
            return True

    def reset(self) -> None:
        """Clear all tracked buckets (intended for unit tests)."""
        with self._lock:
            self._buckets.clear()
