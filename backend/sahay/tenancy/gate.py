"""How much one client may use at the same time, so a noisy client cannot slow the others down.

Two limits for each client: turns a minute and turns that run at once. With Redis they hold across all
replicas. An emergency message never waits here.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from ..config import Settings
from ..obs.metrics import CLIENT_REFUSED
from ..reliability.admission import AdmissionController
from ..reliability.ratelimit import TokenBucket
from ..reliability.redis_backends import RedisAdmissionController, RedisTokenBucket
from ..store.sql import SqlBackend
from . import live, usage

BUSY = "Many people are using this service right now. Please try again in a moment."
_LIMITS_TTL_S = 30.0
_MAX_CLIENTS = 1000


@dataclass
class _Gate:
    rate: Any
    running: Any
    limits: tuple[int, int]
    read_at: float


class ClientGate:
    def __init__(self, settings: Settings, sql: SqlBackend, redis: Any = None) -> None:
        self.settings, self.sql, self.redis = settings, sql, redis
        self._gates: OrderedDict[str, _Gate] = OrderedDict()

    async def _for(self, org_id: str) -> _Gate:
        gate, now = self._gates.get(org_id), time.monotonic()
        if gate is None or now - gate.read_at > _LIMITS_TTL_S:
            saved = await live.limits(self.sql, org_id)
            limits = (int(saved.get("turns_per_min", self.settings.org_turns_per_min)), int(saved.get("max_inflight", self.settings.org_max_inflight)))
            if gate is None or gate.limits != limits:
                gate = self._new(org_id, limits, now)
            gate.read_at = now
            self._gates[org_id] = gate
        self._gates.move_to_end(org_id)
        while len(self._gates) > _MAX_CLIENTS:
            self._gates.popitem(last=False)
        return gate

    def _new(self, org_id: str, limits: tuple[int, int], now: float) -> _Gate:
        per_min, at_once = limits
        if self.redis is None:
            return _Gate(TokenBucket(per_min), AdmissionController(at_once, report=False), limits, now)
        return _Gate(RedisTokenBucket(self.redis, per_min, prefix="sahay:rl:org:", expected_replicas=self.settings.expected_replicas),
                     RedisAdmissionController(self.redis, at_once, key=f"sahay:admission:org:{org_id}", report=False), limits, now)

    @asynccontextmanager
    async def turn(self, org_id: str, *, on_lease_lost: Callable[[], None], count: bool = True) -> AsyncIterator[bool]:
        gate = await self._for(org_id)
        allowed, _ = await gate.rate.acquire(org_id)
        if not allowed:
            CLIENT_REFUSED.labels(limit="rate").inc()
            yield False
            return
        async with gate.running.slot(on_lease_lost=on_lease_lost) as admitted:
            if admitted and count:
                await usage.add(self.sql, org_id, turns=1)
            elif not admitted:
                CLIENT_REFUSED.labels(limit="at_once").inc()
            yield admitted
