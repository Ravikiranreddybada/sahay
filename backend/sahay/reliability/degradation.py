"""Hysteretic service degradation level, shared through Redis when configured."""

from __future__ import annotations

import time
from typing import Any

from ..obs import metrics


class DegradationController:
    def __init__(self, redis: Any | None = None, *, prefix: str = "sahay:degradation", recovery_samples: int = 5,
                 refresh_s: float = 5.0, hold_s: int = 300) -> None:
        self.redis = redis
        self.prefix = prefix
        self.recovery_samples = recovery_samples
        self.refresh_s = refresh_s  # how long a replica may use the level it last read
        self._level = 0
        self.hold_s = hold_s
        self._candidate: int | None = None
        self._samples = 0
        self._read_at = float("-inf")

    @staticmethod
    def target_level(*, error_rate: float, p95_s: float, all_breakers_open: bool) -> int:
        if all_breakers_open:
            return 4
        if error_rate >= 0.5:
            return 3
        if error_rate >= 0.2 or p95_s >= 8:
            return 2
        if error_rate >= 0.05 or p95_s >= 3:
            return 1
        return 0

    async def get_level(self) -> int:
        if self.redis is not None and time.monotonic() - self._read_at >= self.refresh_s:
            value = await self.redis.get(f"{self.prefix}:level")
            self._read_at = time.monotonic()
            self._level = int(value) if value is not None else 0
        return self._level

    async def observe(self, *, error_rate: float, p95_s: float, all_breakers_open: bool) -> int:
        current = await self.get_level()
        target = self.target_level(error_rate=error_rate, p95_s=p95_s, all_breakers_open=all_breakers_open)
        needed = self.recovery_samples if target < current else 2
        if target == current:
            self._candidate, self._samples = None, 0
            return current
        if target != self._candidate:
            self._candidate, self._samples = target, 1
        else:
            self._samples += 1
        if self._samples >= needed:
            current = target
            self._level = current
            self._candidate, self._samples = None, 0
            if self.redis is not None:
                # Expires, so a level nobody can observe any more (no model is called at 4) does not stick.
                await self.redis.set(f"{self.prefix}:level", str(current), ex=self.hold_s)
        metrics.DEGRADATION_LEVEL.set(current)
        return current
