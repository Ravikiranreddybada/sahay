"""Bound dependency concurrency and retry amplification during overload."""

from __future__ import annotations

import asyncio
from collections import deque


class Bulkhead:
    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("bulkhead limit must be positive")
        self._semaphore = asyncio.Semaphore(limit)

    async def __aenter__(self) -> Bulkhead:
        await self._semaphore.acquire()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._semaphore.release()


class RetryBudget:
    """Sliding request window limiting retries to a fraction of original calls."""

    def __init__(self, window: int = 100, retry_fraction: float = 0.1, min_retries: int = 0) -> None:
        if window < 1 or not 0 <= retry_fraction <= 1:
            raise ValueError("invalid retry budget")
        self.window = window
        self.retry_fraction = retry_fraction
        self.min_retries = min_retries  # so a quiet or just-started process can still retry
        self._requests: deque[bool] = deque(maxlen=window)
        self._retries = 0

    def record_request(self) -> None:
        if len(self._requests) == self.window:
            self._retries -= int(self._requests[0])
        self._requests.append(False)

    def allow_retry(self) -> bool:
        allowed = max(self.min_retries, int(len(self._requests) * self.retry_fraction))
        return bool(self._requests) and self._retries < allowed

    def record_retry(self) -> None:
        if not self.allow_retry():
            raise RuntimeError("retry budget exhausted")
        self._requests[-1] = True
        self._retries += 1


def should_shed(intent: str, *, pressure: float) -> bool:
    if intent in {"emergency", "confirmed_write"}:
        return False
    if intent in {"chitchat", "smalltalk"}:
        return pressure >= 0.75
    if intent in {"policy_faq", "faq"}:
        return pressure >= 0.9
    return False
