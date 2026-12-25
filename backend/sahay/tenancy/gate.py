"""How much one client may use at the same time, so a noisy client cannot slow the others down.

Two limits for each client: turns a minute and turns that run at once. The chat on the client's website has a share of
its own, a quarter of each, so strangers can never take the place of a patient. With Redis they hold across all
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
WEBSITE = ":web"
WEBSITE_SHARE = 4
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

    async def _for(self, org_id: str, website: bool) -> tuple[str, _Gate]:
        name = org_id + WEBSITE if website else org_id
        gate, now = self._gates.get(name), time.monotonic()
        if gate is None or now - gate.read_at > _LIMITS_TTL_S:
            saved = await live.limits(self.sql, org_id)
            limits = (int(saved.get("turns_per_min", self.settings.org_turns_per_min)), int(saved.get("max_inflight", self.settings.org_max_inflight)))
            if website:
                limits = (max(1, limits[0] // WEBSITE_SHARE), max(1, limits[1] // WEBSITE_SHARE))
            if gate is None or gate.limits != limits:
                gate = self._new(name, limits, now)
            gate.read_at = now
            self._gates[name] = gate
        self._gates.move_to_end(name)
        while len(self._gates) > _MAX_CLIENTS:
            self._gates.popitem(last=False)
        return name, gate

    def _new(self, name: str, limits: tuple[int, int], now: float) -> _Gate:
        per_min, at_once = limits
        if self.redis is None:
            return _Gate(TokenBucket(per_min), AdmissionController(at_once, report=False), limits, now)
        return _Gate(RedisTokenBucket(self.redis, per_min, prefix="sahay:rl:org:", expected_replicas=self.settings.expected_replicas),
                     RedisAdmissionController(self.redis, at_once, key=f"sahay:admission:org:{name}", report=False), limits, now)

    @asynccontextmanager
    async def turn(self, org_id: str, *, on_lease_lost: Callable[[], None], website: bool = False) -> AsyncIterator[bool]:
        name, gate = await self._for(org_id, website)
        allowed, _ = await gate.rate.acquire(name)
        if not allowed:
            CLIENT_REFUSED.labels(limit="rate").inc()
            yield False
            return
        async with gate.running.slot(on_lease_lost=on_lease_lost) as admitted:
            if admitted and not website:  # the website chat counts after its own limit of the day
                await usage.add(self.sql, org_id, turns=1)
            elif not admitted:
                CLIENT_REFUSED.labels(limit="at_once").inc()
            yield admitted
