import asyncio
import json
import time

import fakeredis.aioredis
import numpy as np
import pytest

from sahay.reliability.redis_backends import RedisSemanticCache


class Embedder:
    def embed(self, queries):
        return np.array([[1.0, 0.0] for _ in queries], dtype=np.float32)


@pytest.mark.asyncio
async def test_d1_expired_entries_do_not_block_new_puts():
    redis = fakeredis.aioredis.FakeRedis()
    cache = RedisSemanticCache(redis, Embedder(), max_entries=1)
    key = cache._key("policy_faq", "v1", "k1")
    await redis.hset(key, "expired", json.dumps({"exp": time.time() - 10, "vec": [1, 0], "value": {}}))
    await redis.zadd(f"{key}:recent", {"expired": time.time() - 10})
    await cache.put("question", "policy_faq", "v1", "k1", {"answer": "new"}, shared=True)
    assert (await cache.get("question", "policy_faq", "v1", "k1"))["answer"] == "new"
    assert await redis.hlen(key) == 1
    await redis.aclose()


@pytest.mark.asyncio
async def test_d1_capacity_counts_live_entries_only():
    redis = fakeredis.aioredis.FakeRedis()
    cache = RedisSemanticCache(redis, Embedder(), max_entries=1)
    await cache.put("a", "policy_faq", "v1", "k1", {"answer": "first"}, shared=True)
    await cache.put("b", "policy_faq", "v1", "k1", {"answer": "second"}, shared=True)
    assert (await cache.get("a", "policy_faq", "v1", "k1"))["answer"] == "second"
    assert await redis.hlen(cache._key("policy_faq", "v1", "k1")) == 1
    await redis.aclose()


@pytest.mark.asyncio
async def test_d1_ttl_respected():
    redis = fakeredis.aioredis.FakeRedis()
    cache = RedisSemanticCache(redis, Embedder(), ttl_s=1, max_entries=1)
    await cache.put("a", "policy_faq", "v1", "k1", {"answer": "first"}, shared=True)
    await asyncio.sleep(1.05)
    assert await cache.get("a", "policy_faq", "v1", "k1") is None
    await cache.put("b", "policy_faq", "v1", "k1", {"answer": "second"}, shared=True)
    assert (await cache.get("b", "policy_faq", "v1", "k1"))["answer"] == "second"
    await redis.aclose()
