import asyncio

import fakeredis.aioredis
import pytest

from sahay.reliability.redis_backends import RedisAdmissionController


@pytest.mark.asyncio
async def test_r1_cap_never_exceeded_under_concurrency():
    redis = fakeredis.aioredis.FakeRedis()
    controller = RedisAdmissionController(redis, 5)
    release = asyncio.Event()
    entered = 0
    peak = 0

    async def turn():
        nonlocal entered, peak
        async with controller.slot() as allowed:
            if allowed:
                entered += 1
                peak = max(peak, entered)
                await release.wait()
                entered -= 1

    tasks = [asyncio.create_task(turn()) for _ in range(50)]
    await asyncio.sleep(0.1)
    assert entered == 5
    release.set()
    await asyncio.gather(*tasks)
    assert peak == 5
    await redis.aclose()


@pytest.mark.asyncio
async def test_r1_lease_expiry_frees_crashed_turn():
    redis = fakeredis.aioredis.FakeRedis()
    controller = RedisAdmissionController(redis, 1, lease_s=0.05)
    assert (await controller.acquire())[0]
    await asyncio.sleep(0.08)
    assert (await controller.acquire())[0]
    await redis.aclose()


@pytest.mark.asyncio
async def test_r1_counter_survives_longer_than_lease_when_renewed():
    redis = fakeredis.aioredis.FakeRedis()
    controller = RedisAdmissionController(redis, 1, lease_s=0.09)
    async with controller.slot() as allowed:
        assert allowed
        await asyncio.sleep(0.18)
        assert not (await controller.acquire())[0]
    assert (await controller.acquire())[0]
    await redis.aclose()


@pytest.mark.asyncio
async def test_r1_release_unknown_turn_is_noop():
    redis = fakeredis.aioredis.FakeRedis()
    controller = RedisAdmissionController(redis, 1)
    async with controller.slot():
        assert await controller.release() == 1
        assert not (await controller.acquire())[0]
    await redis.aclose()


@pytest.mark.asyncio
async def test_r1_lease_loss_during_stream_does_not_cancel_consumer():
    from test_turn_lock import make_agent

    redis = fakeredis.aioredis.FakeRedis()
    admission = RedisAdmissionController(redis, 1, lease_s=0.09)
    cancelled = asyncio.Event()

    async def handler(self, **kwargs):
        try:
            yield {"type": "progress"}
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    agent = make_agent(None, handler, admission)
    events = agent.stream_turn(user_id="u", thread_id="t", message="hello")
    assert (await anext(events))["type"] == "progress"
    await redis.delete(admission.key)
    await asyncio.sleep(0.12)
    remaining = [event async for event in events]
    assert cancelled.is_set()
    assert remaining[-1]["result"]["status"] == "busy"
    await redis.aclose()
