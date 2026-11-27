"""Per-user token bucket. In-process for dev; prod uses the same algorithm as one atomic
Redis Lua script (see docs/SYSTEM_DESIGN.md) so limits hold across all API replicas."""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class _Bucket:
    tokens: float
    updated: float


class TokenBucket:
    def __init__(self, per_minute: int, burst: int | None = None, *, max_buckets: int = 10_000,
                 idle_ttl_s: float = 600.0) -> None:
        self.rate = per_minute / 60.0
        self.capacity = float(burst or max(5, per_minute // 3))
        self.max_buckets = max_buckets
        self.idle_ttl_s = idle_ttl_s
        self._b: dict[str, _Bucket] = {}

    def _evict_idle(self, now: float) -> None:
        if len(self._b) < self.max_buckets:
            return
        self._b = {k: v for k, v in self._b.items() if now - v.updated <= self.idle_ttl_s}

    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        now = time.monotonic()
        self._evict_idle(now)
        b = self._b.get(key) or _Bucket(self.capacity, now)
        b.tokens = min(self.capacity, b.tokens + (now - b.updated) * self.rate)
        b.updated = now
        ok = b.tokens >= cost
        if ok:
            b.tokens -= cost
        self._b[key] = b
        retry_after = 0.0 if ok else (cost - b.tokens) / self.rate
        return ok, round(retry_after, 2)

    async def acquire(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        return self.allow(key, cost)


REDIS_LUA = """
-- KEYS[1]=bucket key, ARGV: rate_per_s, capacity, cost. Time comes from Redis TIME, never the
-- caller's clock: an unsynced or fast client clock must not be able to inflate the refill.
local tm = redis.call('TIME')
local now_ms = tonumber(tm[1]) * 1000 + math.floor(tonumber(tm[2]) / 1000)
local b = redis.call('HMGET', KEYS[1], 't', 'u')
local t = tonumber(b[1]) or tonumber(ARGV[2])
local u = tonumber(b[2]) or now_ms
t = math.min(tonumber(ARGV[2]), t + (now_ms - u) / 1000 * tonumber(ARGV[1]))
local ok = 0
if t >= tonumber(ARGV[3]) then t = t - tonumber(ARGV[3]); ok = 1 end
redis.call('HSET', KEYS[1], 't', t, 'u', now_ms)
redis.call('PEXPIRE', KEYS[1], 120000)
return {ok, tostring(t)}
"""
