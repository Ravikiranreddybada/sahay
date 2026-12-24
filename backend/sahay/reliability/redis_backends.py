"""Redis-backed limiter and semantic cache: the multi-replica versions of ratelimit.py and
cache.py. Same interfaces, so the graph and API do not know which one they run on.

Why Redis and not per-pod memory: with 12 API pods behind a load balancer, an in-process
30/min limit is really 360/min, and an FAQ answered on pod 3 is a cache miss on pod 7.

Failure policy: Redis is an optimisation, never a dependency of a correct answer.
* limiter: if Redis is down, use a local bucket divided across expected replicas.
* cache: if Redis is down, behave as a miss / a no-op put.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any

import numpy as np

from ..obs import metrics
from ..rag.embed import Embedder, embed_query
from .cache import CACHEABLE_INTENTS
from .ratelimit import REDIS_LUA, TokenBucket

ADMISSION_ACQUIRE_LUA = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
local n = redis.call('ZCARD', KEYS[1])
if n >= tonumber(ARGV[1]) then return {0, n} end
redis.call('ZADD', KEYS[1], now + tonumber(ARGV[2]), ARGV[3])
redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[2]) * 2)
return {1, n + 1}
"""
ADMISSION_RELEASE_LUA = """
redis.call('ZREM', KEYS[1], ARGV[1])
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
return redis.call('ZCARD', KEYS[1])
"""
ADMISSION_RENEW_LUA = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
local expiry = redis.call('ZSCORE', KEYS[1], ARGV[1])
if not expiry or tonumber(expiry) <= now then return 0 end
redis.call('ZADD', KEYS[1], now + tonumber(ARGV[2]), ARGV[1])
redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[2]) * 2)
return 1
"""


class RedisAdmissionController:
    """Atomic per-turn leases bound global provider concurrency across replicas."""

    def __init__(self, redis: Any, limit: int, *, key: str = "sahay:admission:turns", lease_s: float = 120,
                 report: bool = True) -> None:
        if limit < 1 or lease_s <= 0:
            raise ValueError("limit and lease_s must be positive")
        self.r, self.limit, self.key, self.lease_ms = redis, limit, key, max(1, int(lease_s * 1000))
        self._acquire = redis.register_script(ADMISSION_ACQUIRE_LUA)
        self._release = redis.register_script(ADMISSION_RELEASE_LUA)
        self._renew = redis.register_script(ADMISSION_RENEW_LUA)
        self._held: dict[asyncio.Task, list[str]] = {}
        self._report = report  # only the platform-wide limit is shown in the metrics

    async def _acquire_lease(self, token: str) -> tuple[bool, int]:
        try:
            allowed, active = await self._acquire(keys=[self.key], args=[self.limit, self.lease_ms, token])
            if self._report:
                metrics.GLOBAL_IN_FLIGHT.set(int(active))
            return bool(allowed), int(active)
        except Exception as exc:
            log.error("redis admission unavailable; rejecting turn: %s", type(exc).__name__)
            return False, -1

    async def _release_lease(self, token: str) -> int:
        try:
            active = int(await self._release(keys=[self.key], args=[token]))
            if self._report:
                metrics.GLOBAL_IN_FLIGHT.set(active)
            return active
        except Exception as exc:
            log.error("redis admission release failed: %s", type(exc).__name__)
            return -1

    async def acquire(self) -> tuple[bool, int]:
        token = uuid.uuid4().hex
        admitted, active = await self._acquire_lease(token)
        task = asyncio.current_task()
        if admitted and task is not None:
            self._held.setdefault(task, []).append(token)
        return admitted, active

    async def release(self) -> int:
        task = asyncio.current_task()
        held = self._held.get(task, []) if task else []
        token = held.pop() if held else ""
        if not held and task is not None:
            self._held.pop(task, None)
        return await self._release_lease(token)

    @asynccontextmanager
    async def slot(self, *, on_lease_lost: Callable[[], None] | None = None) -> AsyncIterator[bool]:
        token = uuid.uuid4().hex
        admitted, _ = await self._acquire_lease(token)
        owner = asyncio.current_task()
        def lease_lost() -> None:
            if on_lease_lost is not None:
                on_lease_lost()
            elif owner is not None:
                owner.cancel()

        async def renew() -> None:
            try:
                while True:
                    await asyncio.sleep(self.lease_ms / 3000)
                    if not await self._renew(keys=[self.key], args=[token, self.lease_ms]):
                        log.error("redis admission lease lost")
                        lease_lost()
                        return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.error("redis admission renewal failed: %s", type(exc).__name__)
                lease_lost()

        renewal = asyncio.create_task(renew()) if admitted else None
        try:
            yield admitted
        finally:
            if renewal is not None:
                renewal.cancel()
                with suppress(asyncio.CancelledError):
                    await renewal
                await self._release_lease(token)

log = logging.getLogger("sahay.redis")


class RedisTokenBucket:
    def __init__(self, redis: Any, per_minute: int, burst: int | None = None, prefix: str = "sahay:rl:", *, expected_replicas: int = 2) -> None:
        if expected_replicas < 1:
            raise ValueError("expected_replicas must be positive")
        self.r = redis
        self.rate = per_minute / 60.0
        self.capacity = float(burst or max(5, per_minute // 3))
        self.prefix = prefix
        self._script = redis.register_script(REDIS_LUA)
        self._local = TokenBucket(per_minute / expected_replicas, self.capacity / expected_replicas)

    async def acquire(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        try:
            ok, tokens = await self._script(keys=[self.prefix + key], args=[self.rate, self.capacity, cost])
        except Exception as e:
            log.warning("redis limiter unavailable, using local bucket: %s", e)
            metrics.CACHE.labels("redis_error").inc()
            return self._local.allow(key, cost)
        tokens = float(tokens)
        retry = 0.0 if ok else (cost - tokens) / self.rate
        return bool(ok), round(retry, 2)


class RedisSemanticCache:
    """Namespaced entries use exact-key lookup and a bounded 128-entry candidate window."""

    def __init__(self, redis: Any, embedder: Embedder, threshold: float = 0.93, ttl_s: int = 3600, max_entries: int = 5000,
                 prefix: str = "sahay:sc:") -> None:
        self.r, self.e, self.threshold, self.ttl, self.max, self.prefix = redis, embedder, threshold, ttl_s, max_entries, prefix
        self._flights: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _query_key(query: str) -> str:
        return hashlib.sha256(" ".join(query.casefold().split()).encode()).hexdigest()

    @asynccontextmanager
    async def single_flight(self, query: str):
        key = f"{self.prefix}flight:{self._query_key(query)}"
        lock = self._flights.setdefault(key, asyncio.Lock())
        async with lock:
            async with self.r.lock(key, timeout=60, blocking_timeout=60):
                yield
        if not lock.locked():
            self._flights.pop(key, None)

    def _key(
        self, intent: str, prompt_version: str, kb_version: str,
        language: str = "en", tenant: str = "default", channel: str = "web",
    ) -> str:
        embedder_id = getattr(self.e, "id", "unknown")
        return f"{self.prefix}{tenant}|{language}|{channel}|{intent}|{prompt_version}|{kb_version}|{embedder_id}"

    async def get(
        self, query: str, intent: str, prompt_version: str, kb_version: str, *,
        language: str = "en", tenant: str = "default", channel: str = "web",
    ) -> dict[str, Any] | None:
        if intent not in CACHEABLE_INTENTS:
            return None
        try:
            key = self._key(intent, prompt_version, kb_version, language, tenant, channel)
            query_key = self._query_key(query)
            raw = await self.r.hget(key, query_key)
            if raw is None:
                candidates = await self.r.zrevrange(f"{key}:recent", 0, 127)
                raw = await self.r.hmget(key, candidates) if candidates else []
        except Exception as e:  # noqa: BLE001
            log.warning("redis cache get failed: %s", e)
            metrics.CACHE.labels("redis_error").inc()
            return None
        now = time.time()
        values = [raw] if isinstance(raw, (str, bytes)) else raw
        values = [v for v in values if v is not None]
        rows = await asyncio.get_running_loop().run_in_executor(None, _parse_cache_rows, values, now)
        if not rows:
            metrics.CACHE.labels("miss").inc()
            return None
        q = await asyncio.get_running_loop().run_in_executor(None, embed_query, self.e, query)
        sims = await asyncio.get_running_loop().run_in_executor(None, _score_cache_rows, rows, q)
        i = int(np.argmax(sims))
        if sims[i] >= self.threshold:
            metrics.CACHE.labels("hit").inc()
            return {**rows[i]["value"], "cache_similarity": round(float(sims[i]), 3)}
        metrics.CACHE.labels("miss").inc()
        return None

    async def put(
        self,
        query: str,
        intent: str,
        prompt_version: str,
        kb_version: str,
        value: dict[str, Any],
        *,
        shared: bool = False,
        language: str = "en",
        tenant: str = "default",
        channel: str = "web",
    ) -> None:
        if intent not in CACHEABLE_INTENTS or not shared:
            return
        key = self._key(intent, prompt_version, kb_version, language, tenant, channel)
        vec = await asyncio.get_running_loop().run_in_executor(None, embed_query, self.e, query)
        entry = {"vec": [round(float(x), 5) for x in vec], "value": value, "exp": time.time() + self.ttl}
        try:
            await self.r.eval("""
                redis.call('HSET', KEYS[1], ARGV[1], ARGV[2])
                redis.call('ZADD', KEYS[2], ARGV[3], ARGV[1])
                local excess = redis.call('ZCARD', KEYS[2]) - tonumber(ARGV[4])
                if excess > 0 then
                    local old = redis.call('ZRANGE', KEYS[2], 0, excess - 1)
                    for _, field in ipairs(old) do redis.call('HDEL', KEYS[1], field) end
                    redis.call('ZREMRANGEBYRANK', KEYS[2], 0, excess - 1)
                end
                redis.call('EXPIRE', KEYS[1], ARGV[5])
                redis.call('EXPIRE', KEYS[2], ARGV[5])
                return 1
            """, 2, key, f"{key}:recent", self._query_key(query), json.dumps(entry, default=str), time.time(), self.max, self.ttl)
        except Exception as e:  # noqa: BLE001
            log.warning("redis cache put failed: %s", e)
            metrics.CACHE.labels("redis_error").inc()


def _parse_cache_rows(values: list[bytes | str], now: float) -> list[dict[str, Any]]:
    rows = [json.loads(value) for value in values]
    return [row for row in rows if row.get("exp", 0) > now and row.get("vec")]


def _score_cache_rows(rows: list[dict[str, Any]], query: np.ndarray) -> np.ndarray:
    return np.array([float(np.asarray(row["vec"], dtype=np.float32) @ query) for row in rows])
