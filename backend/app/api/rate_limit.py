"""In-memory per-IP sliding-window rate limiter protecting Indus credits."""

from __future__ import annotations

import math
import os
import time
from collections import deque


class RateLimitExceededError(Exception):
    def __init__(self, message: str, retry_after_s: int) -> None:
        super().__init__(message)
        self.message = message
        self.retry_after_s = max(1, retry_after_s)


class SlidingWindowRateLimiter:
    """Bounded per-IP sliding-window limiter (default <=10 tests / <=4 Fix My Name per 10m)."""

    def __init__(
        self,
        *,
        telephone_limit: int | None = None,
        fix_my_name_limit: int = 4,
        window_seconds: float = 600.0,
        max_tracked_keys: int = 2048,
    ) -> None:
        env_limit = int(os.getenv("IP_RATE_LIMIT_PER_10M", "10"))
        self.limits: dict[str, int] = {
            "telephone_test": max(1, telephone_limit if telephone_limit is not None else env_limit),
            "fix_my_name": max(1, fix_my_name_limit),
        }
        self.window_seconds = window_seconds
        self.max_tracked_keys = max_tracked_keys
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def check_and_record(self, ip: str, bucket: str) -> None:
        limit = self.limits.get(bucket, 10)
        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = (ip, bucket)

        if key not in self._buckets and len(self._buckets) >= self.max_tracked_keys:
            self._prune_stale(cutoff)

        timestamps = self._buckets.setdefault(key, deque())
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

        if len(timestamps) >= limit:
            retry_after = math.ceil(timestamps[0] + self.window_seconds - now)
            raise RateLimitExceededError(
                f"Rate limit exceeded for {bucket.replace('_', ' ')} ({limit} per 10 min). "
                f"Please wait {max(1, retry_after)}s.",
                retry_after_s=max(1, retry_after),
            )
        timestamps.append(now)

    def _prune_stale(self, cutoff: float) -> None:
        stale_keys = [
            key
            for key, dq in self._buckets.items()
            if not dq or dq[-1] <= cutoff
        ]
        for key in stale_keys:
            self._buckets.pop(key, None)
        if len(self._buckets) >= self.max_tracked_keys:
            # Drop oldest bucket deterministically if all are active
            oldest_key = next(iter(self._buckets))
            self._buckets.pop(oldest_key, None)
