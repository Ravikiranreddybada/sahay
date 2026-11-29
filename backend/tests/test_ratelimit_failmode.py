from types import SimpleNamespace

import fakeredis
import fakeredis.aioredis
import pytest

from sahay.reliability.ratelimit import TokenBucket
from sahay.reliability.redis_backends import RedisTokenBucket


@pytest.mark.asyncio
async def test_r2_redis_down_uses_divided_limit():
    server = fakeredis.FakeServer()
    redis = fakeredis.aioredis.FakeRedis(server=server)
    limiter = RedisTokenBucket(redis, 60, burst=6, expected_replicas=2)
    server.connected = False
    results = [await limiter.acquire("user") for _ in range(4)]
    assert [allowed for allowed, _ in results] == [True, True, True, False]
    assert results[-1][1] > 1.9
    await redis.aclose()


@pytest.mark.asyncio
async def test_r2_uses_redis_time_not_client_clock(monkeypatch):
    import sahay.reliability.redis_backends as backends
    redis = fakeredis.aioredis.FakeRedis()
    limiter = RedisTokenBucket(redis, 60, burst=2)
    assert (await limiter.acquire("user"))[0]
    monkeypatch.setattr(backends, "time", SimpleNamespace(time=lambda: 10**12))
    assert (await limiter.acquire("user"))[0]
    assert not (await limiter.acquire("user"))[0]
    await redis.aclose()


def test_r2_local_buckets_are_evicted():
    limiter = TokenBucket(60, max_entries=2)
    limiter.allow("first")
    limiter.allow("second")
    limiter.allow("third")
    assert len(limiter._b) == 2
    assert "first" not in limiter._b
