"""Bounded turn admission control for preventing model-provider overload."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from ..obs import metrics


class AdmissionController:
    """Process-local fallback used only for development and single-process tests."""

    def __init__(self, limit: int, *, report: bool = True) -> None:
        self.limit = limit
        self._report = report  # only the platform-wide limit is shown in the metrics
        self._active = 0
        self._lock = asyncio.Lock()

    def _show(self) -> None:
        if self._report:
            metrics.GLOBAL_IN_FLIGHT.set(self._active)

    async def acquire(self) -> tuple[bool, int]:
        async with self._lock:
            if self._active >= self.limit:
                self._show()
                return False, self._active
            self._active += 1
            self._show()
            return True, self._active

    async def release(self) -> int:
        async with self._lock:
            self._active = max(0, self._active - 1)
            self._show()
            return self._active

    @asynccontextmanager
    async def slot(self, *, on_lease_lost: Callable[[], None] | None = None) -> AsyncIterator[bool]:
        admitted, _ = await self.acquire()
        try:
            yield admitted
        finally:
            if admitted:
                await self.release()
