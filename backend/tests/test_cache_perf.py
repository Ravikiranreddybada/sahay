from __future__ import annotations

import asyncio
import time

import fakeredis.aioredis
import pytest

from sahay.rag.embed import HashingEmbedder
from sahay.reliability.cache import SemanticCache
from sahay.reliability.redis_backends import RedisSemanticCache


@pytest.mark.asyncio
async def test_d4_lookup_cost_does_not_grow_with_entries() -> None:
    class CountRedis(fakeredis.aioredis.FakeRedis):
        hgetall_calls = 0

        async def hgetall(self, *args, **kwargs):
            self.hgetall_calls += 1
            return await super().hgetall(*args, **kwargs)

    redis = CountRedis()
    cache = RedisSemanticCache(redis, HashingEmbedder())
    key = cache._key("policy_faq", "p", "k")
    for count in (100, 5000):
        await redis.delete(key, f"{key}:recent")
        await redis.hset(key, mapping={f"entry-{i}": '{"exp":9999999999,"vec":[],"value":{}}' for i in range(count)})
        before = redis.hgetall_calls
        await cache.get("refund policy", "policy_faq", "p", "k")
        assert redis.hgetall_calls - before == 0


@pytest.mark.asyncio
async def test_d4_embedding_runs_off_event_loop() -> None:
    class SlowEmbedder(HashingEmbedder):
        def embed(self, texts):
            time.sleep(0.04)
            return super().embed(texts)

    cache = SemanticCache(SlowEmbedder())
    await cache.put("refund timeline", "policy_faq", "p", "k", {"draft": {}}, shared=True)
    ticks = 0
    task = asyncio.create_task(cache.get("refund timeline", "policy_faq", "p", "k"))
    while not task.done():
        ticks += 1
        await asyncio.sleep(0.001)
    await task
    assert ticks >= 5


@pytest.mark.asyncio
async def test_d4_stampede_generates_once() -> None:
    cache = SemanticCache(HashingEmbedder())
    generated = 0

    async def request():
        nonlocal generated
        async with cache.single_flight("same query"):
            hit = await cache.get("same query", "policy_faq", "p", "k")
            if not hit:
                generated += 1
                await asyncio.sleep(0.01)
                await cache.put("same query", "policy_faq", "p", "k", {"draft": {}}, shared=True)

    await asyncio.gather(request(), request(), request())
    assert generated == 1


def test_only_a_question_with_a_shared_answer_waits_for_the_same_question():
    from sahay.agent.runner import shares_answer

    assert shares_answer("What is your refund policy?")
    assert shares_answer("What are the visiting hours?")
    for personal in ("What medicines am I taking?", "Show my HbA1c over time", "Show my appointments", "Where is my order ORD-1042?"):
        assert not shares_answer(personal), personal
    assert not shares_answer("My father has severe chest pain and cannot breathe")  # an emergency never waits
    assert not shares_answer("")  # a confirmation has no text; two people must not wait for each other
