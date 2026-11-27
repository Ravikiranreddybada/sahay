"""R-2: on Redis failure the limiter must fail open to a divided (not full) per-replica
budget, refill must use Redis TIME (not the caller's clock), and idle local buckets must
be evicted."""

import time

import pytest

fakeredis = pytest.importorskip("fakeredis")


@pytest.fixture
def redis():
    return fakeredis.FakeAsyncRedis()


async def test_r2_redis_down_uses_divided_limit(redis):
    from sahay.reliability.redis_backends import RedisTokenBucket

    lim = RedisTokenBucket(redis, 60, burst=10, expected_replicas=5)
    assert lim._local.rate == pytest.approx((60 / 5) / 60.0), (
        "local fallback bucket must use limit/expected_replicas, not the full limit"
    )


async def test_r2_uses_redis_time_not_client_clock(redis):
    # fakeredis's TIME emulation reads the same process clock a client-clock-skew test would
    # have to patch, so that approach cannot distinguish "client" from "server" clock reads in
    # this harness. Assert the real fix directly: the client no longer sends a timestamp.
    from sahay.reliability import redis_backends as rb

    lim = rb.RedisTokenBucket(redis, 60, burst=3)
    real_script = lim._script
    captured: dict = {}

    async def spy(keys, args):
        captured["args"] = args
        return await real_script(keys=keys, args=args)

    lim._script = spy
    await lim.acquire("U1")
    assert captured["args"] == [lim.rate, lim.capacity, 1.0], (
        "the Lua call must only carry rate, capacity, cost: no client-supplied now_ms"
    )


def test_r2_local_buckets_are_evicted():
    from sahay.reliability.ratelimit import TokenBucket

    b = TokenBucket(60, burst=5, max_buckets=2, idle_ttl_s=0.05)
    b.allow("k1")
    b.allow("k2")
    time.sleep(0.1)
    b.allow("k3")  # over max_buckets while k1/k2 are idle past idle_ttl_s: must sweep them
    assert "k1" not in b._b
    assert "k2" not in b._b
    assert "k3" in b._b
