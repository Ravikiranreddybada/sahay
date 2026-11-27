"""Redis-backed limiter and semantic cache: the multi-replica versions of ratelimit.py and
cache.py. Same interfaces, so the graph and API do not know which one they run on.

Why Redis and not per-pod memory: with 12 API pods behind a load balancer, an in-process
30/min limit is really 360/min, and an FAQ answered on pod 3 is a cache miss on pod 7.

Failure policy: Redis is an optimisation, never a dependency of a correct answer.
* limiter: if Redis is down, fail *open* to the local bucket (a Redis blip must not 429 the
  whole user base) and count it in metrics.
* cache: if Redis is down, behave as a miss / a no-op put.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator
from typing import Any

import numpy as np

from ..obs import metrics
from ..rag.embed import Embedder
from .cache import CACHEABLE_INTENTS
from .ratelimit import REDIS_LUA, TokenBucket

ADMISSION_ACQUIRE_LUA = """
local t = redis.call('TIME')
local now_ms = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now_ms)
local n = redis.call('ZCARD', KEYS[1])
if n >= tonumber(ARGV[1]) then return {0, n} end
redis.call('ZADD', KEYS[1], now_ms + tonumber(ARGV[2]), ARGV[3])
return {1, n + 1}
"""
ADMISSION_RELEASE_LUA = """
if ARGV[1] ~= '' then
  redis.call('ZREM', KEYS[1], ARGV[1])
else
  redis.call('ZPOPMIN', KEYS[1])
end
local t = redis.call('TIME')
local now_ms = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now_ms)
return redis.call('ZCARD', KEYS[1])
"""
ADMISSION_RENEW_LUA = """
local t = redis.call('TIME')
local now_ms = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
if redis.call('ZSCORE', KEYS[1], ARGV[2]) then
  redis.call('ZADD', KEYS[1], now_ms + tonumber(ARGV[1]), ARGV[2])
  return 1
end
return 0
"""


class RedisAdmissionController:
    """A global cap tracked as a ZSET of per-turn leases (member = turn id, score = expiry,
    time from Redis `TIME` so client clock skew cannot under/over-admit).

    Why a ZSET and not one shared counter+TTL: a shared TTL counts every in-flight turn
    down from a single creation time, so it either expires while turns are still running
    (undercounting, admitting more than the cap) or never expires until the last holder's
    deadline (overcounting a crashed turn's slot for too long). A per-turn lease expires on
    its own schedule and a long turn renews only its own lease.
    """

    def __init__(self, redis: Any, limit: int, *, key: str = "sahay:admission:turns", lease_s: float = 120,
                 renew_interval_s: float | None = None) -> None:
        self.r, self.limit, self.key, self.lease_ms = redis, limit, key, lease_s * 1000
        self.renew_interval_s = renew_interval_s if renew_interval_s is not None else max(1.0, lease_s / 2)
        self._acquire = redis.register_script(ADMISSION_ACQUIRE_LUA)
        self._release = redis.register_script(ADMISSION_RELEASE_LUA)
        self._renew = redis.register_script(ADMISSION_RENEW_LUA)

    async def acquire(self) -> tuple[bool, str | None]:
        turn_id = uuid.uuid4().hex
        try:
            allowed, active = await self._acquire(keys=[self.key], args=[self.limit, self.lease_ms, turn_id])
            metrics.GLOBAL_IN_FLIGHT.set(int(active))
            return (bool(allowed), turn_id if allowed else None)
        except Exception as exc:  # availability of Redis must not create unbounded provider load
            log.error("redis admission unavailable; rejecting turn: %s", exc)
            return False, None

    async def release(self, turn_id: str | None = None) -> int:
        try:
            active = int(await self._release(keys=[self.key], args=[turn_id or ""]))
            metrics.GLOBAL_IN_FLIGHT.set(active)
            return active
        except Exception as exc:  # lease expiry is the crash-safe fallback
            log.error("redis admission release failed: %s", exc)
            return -1

    async def _renew_loop(self, turn_id: str) -> None:
        while True:
            await asyncio.sleep(self.renew_interval_s)
            try:
                await self._renew(keys=[self.key], args=[self.lease_ms, turn_id])
            except Exception as exc:  # lease expiry is the crash-safe fallback
                log.warning("redis admission renew failed: %s", exc)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[bool]:
        admitted, turn_id = await self.acquire()
        renew_task = asyncio.create_task(self._renew_loop(turn_id)) if admitted and turn_id else None
        try:
            yield admitted
        finally:
            if renew_task is not None:
                renew_task.cancel()
                with suppress(asyncio.CancelledError):
                    await renew_task
            if admitted:
                await self.release(turn_id)

log = logging.getLogger("sahay.redis")


class RedisTokenBucket:
    def __init__(self, redis: Any, per_minute: int, burst: int | None = None, prefix: str = "sahay:rl:",
                 *, expected_replicas: int = 2) -> None:
        self.r = redis
        self.rate = per_minute / 60.0
        self.capacity = float(burst or max(5, per_minute // 3))
        self.prefix = prefix
        self._script = redis.register_script(REDIS_LUA)
        # If every replica fails open to the full limit, N replicas effectively grant N times
        # the configured rate. Divide it so a Redis outage degrades, it does not multiply.
        self._local = TokenBucket(max(1, per_minute // expected_replicas), burst)

    async def acquire(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        try:
            ok, tokens = await self._script(keys=[self.prefix + key], args=[self.rate, self.capacity, cost])
        except Exception as e:  # noqa: BLE001 - fail open, see module docstring
            log.warning("redis limiter unavailable, using local bucket: %s", e)
            metrics.CACHE.labels("redis_error").inc()
            return self._local.allow(key, cost)
        tokens = float(tokens)
        retry = 0.0 if ok else (cost - tokens) / self.rate
        return bool(ok), round(retry, 2)


class RedisSemanticCache:
    """Entries live in one hash per namespace (intent|prompt_version|kb_version), so a KB or
    prompt change orphans the old namespace and its TTL cleans it up. Lookup is brute-force
    cosine over the namespace (≤ a few thousand FAQ phrasings, ~1 ms in numpy). Past that,
    the same interface goes onto a Redis vector index (RediSearch HNSW)."""

    def __init__(self, redis: Any, embedder: Embedder, threshold: float = 0.93, ttl_s: int = 3600, max_entries: int = 5000,
                 prefix: str = "sahay:sc:") -> None:
        self.r, self.e, self.threshold, self.ttl, self.max, self.prefix = redis, embedder, threshold, ttl_s, max_entries, prefix

    def _key(self, intent: str, prompt_version: str, kb_version: str, *, language: str = "en",
              tenant: str = "default", channel: str = "web") -> str:
        # A WhatsApp answer has no citations UI and a Hinglish phrasing is not the same
        # question as its English counterpart: each is its own namespace.
        return f"{self.prefix}{intent}|{prompt_version}|{kb_version}|{language}|{tenant}|{channel}"

    async def get(self, query: str, intent: str, prompt_version: str, kb_version: str, *, language: str = "en",
                   tenant: str = "default", channel: str = "web") -> dict[str, Any] | None:
        if intent not in CACHEABLE_INTENTS:
            return None
        try:
            raw = await self.r.hgetall(self._key(intent, prompt_version, kb_version, language=language, tenant=tenant, channel=channel))
        except Exception as e:  # noqa: BLE001
            log.warning("redis cache get failed: %s", e)
            metrics.CACHE.labels("redis_error").inc()
            return None
        now = time.time()
        rows = [json.loads(v) for v in raw.values()]
        rows = [x for x in rows if x["exp"] > now]
        if not rows:
            metrics.CACHE.labels("miss").inc()
            return None
        q = self.e.embed([query])[0]
        mat = np.array([x["vec"] for x in rows], dtype=np.float32)
        sims = mat @ q
        i = int(sims.argmax())
        if sims[i] >= self.threshold:
            metrics.CACHE.labels("hit").inc()
            return {**rows[i]["value"], "cache_similarity": round(float(sims[i]), 3)}
        metrics.CACHE.labels("miss").inc()
        return None

    async def _evict_expired(self, key: str) -> None:
        now = time.time()
        raw = await self.r.hgetall(key)
        dead = [field for field, v in raw.items() if json.loads(v)["exp"] <= now]
        if dead:
            await self.r.hdel(key, *dead)

    async def put(self, query: str, intent: str, prompt_version: str, kb_version: str, value: dict[str, Any],
                   *, tool_results: list[Any] | None = None, language: str = "en", tenant: str = "default",
                   channel: str = "web") -> None:
        if intent not in CACHEABLE_INTENTS:
            return
        if tool_results:
            # hard check at the cache layer: a turn that touched a tool is per-user data, even
            # if the caller's own guard (the graph's "not tool_results" check) has a gap.
            log.warning("cache put rejected: turn used %d tool result(s), intent=%s", len(tool_results), intent)
            return
        key = self._key(intent, prompt_version, kb_version, language=language, tenant=tenant, channel=channel)
        vec = self.e.embed([query])[0]
        entry = {"vec": [round(float(x), 5) for x in vec], "value": value, "exp": time.time() + self.ttl}
        try:
            await self._evict_expired(key)  # capacity below must count live entries only
            if await self.r.hlen(key) >= self.max:
                return  # genuinely full: keep serving what we have
            await self.r.hset(key, uuid.uuid4().hex[:12], json.dumps(entry, default=str))
            await self.r.expire(key, self.ttl)
        except Exception as e:  # noqa: BLE001
            log.warning("redis cache put failed: %s", e)
            metrics.CACHE.labels("redis_error").inc()
