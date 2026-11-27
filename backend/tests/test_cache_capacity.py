"""D-1: the Redis semantic cache's capacity must count only live entries. `put` must prune
expired hash fields itself, or an expired, max-sized namespace stops caching forever."""

import asyncio
import json
import time

import pytest

from sahay.rag.embed import HashingEmbedder

fakeredis = pytest.importorskip("fakeredis")


@pytest.fixture
def redis():
    return fakeredis.FakeAsyncRedis()


def make_cache(redis, **kw):
    from sahay.reliability.redis_backends import RedisSemanticCache

    return RedisSemanticCache(redis, HashingEmbedder(), threshold=0.1, **kw)


async def test_d1_expired_entries_do_not_block_new_puts(redis):
    # a long ttl_s (so fakeredis's own real-time key TTL never factors in): liveness here is
    # governed purely by each entry's own recorded "exp", the thing `put` must prune on.
    cache = make_cache(redis, ttl_s=1000, max_entries=3)
    await cache.put("refund time for a lab test", "policy_faq", "v1", "kb1", {"answer": "a"})
    await cache.put("how do I cancel an order", "policy_faq", "v1", "kb1", {"answer": "b"})
    key = cache._key("policy_faq", "v1", "kb1")
    stale = {"vec": [0.0] * 8, "value": {"answer": "old"}, "exp": time.time() - 10}
    await redis.hset(key, "stale0", json.dumps(stale))
    assert await redis.hlen(key) == 3  # at max_entries, but one of the three is dead

    await cache.put("what is the refund window", "policy_faq", "v1", "kb1", {"answer": "c"})
    assert await redis.hlen(key) == 3, "the dead entry must be pruned, freeing room for the new one"
    got = await cache.get("what is the refund window", "policy_faq", "v1", "kb1")
    assert got is not None and got["answer"] == "c"


async def test_d1_capacity_counts_live_entries_only(redis):
    cache = make_cache(redis, ttl_s=1000, max_entries=2)
    key = cache._key("policy_faq", "v1", "kb1")
    # two pre-existing fields that are already expired, filled in directly (simulating entries
    # whose TTL passed before this process ever pruned them)
    for i in range(2):
        stale = {"vec": [0.0] * 8, "value": {"answer": "old"}, "exp": time.time() - 10}
        await redis.hset(key, f"stale{i}", json.dumps(stale))
    assert await redis.hlen(key) == 2  # at the configured max, but all dead

    await cache.put("refund time for a lab test", "policy_faq", "v1", "kb1", {"answer": "fresh"})
    got = await cache.get("refund time for a lab test", "policy_faq", "v1", "kb1")
    assert got is not None and got["answer"] == "fresh", (
        "a namespace full of expired entries must not permanently block new puts"
    )


async def test_d1_ttl_respected(redis):
    cache = make_cache(redis, ttl_s=1, max_entries=10)
    await cache.put("refund time for a lab test", "policy_faq", "v1", "kb1", {"answer": "a"})
    assert (await cache.get("refund time for a lab test", "policy_faq", "v1", "kb1"))["answer"] == "a"
    await asyncio.sleep(1.2)
    assert await cache.get("refund time for a lab test", "policy_faq", "v1", "kb1") is None
