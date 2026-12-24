import asyncio
from contextlib import asynccontextmanager
from types import MethodType, SimpleNamespace

import fakeredis.aioredis

from sahay.agent.runner import Agent
from sahay.obs import metrics


class ShortLockRedis:
    def __init__(self, redis, timeout=0.15, blocking_timeout=0.05):
        self.redis = redis
        self.timeout = timeout
        self.blocking_timeout = blocking_timeout

    def lock(self, name, **kwargs):
        return self.redis.lock(name, timeout=self.timeout, blocking_timeout=self.blocking_timeout, sleep=0.01)


def make_agent(redis, handler, admission=None):
    agent = Agent.__new__(Agent)
    agent.redis = redis
    agent._locks = {}
    agent.deps = SimpleNamespace(settings=SimpleNamespace(max_inflight_turns=10))
    agent.admission = admission
    agent._stream_turn = MethodType(handler, agent)
    return agent


async def test_p0c_lock_renews_during_long_turn():
    # long enough for a busy machine: a stall longer than the lock's life is a lost lock, not a renewal
    redis = ShortLockRedis(fakeredis.aioredis.FakeRedis(), timeout=0.9)
    entered, finish = asyncio.Event(), asyncio.Event()

    async def handler(self, **kwargs):
        entered.set()
        await finish.wait()
        yield {"type": "final", "result": {"status": "answered"}}

    agent = make_agent(redis, handler)
    first = asyncio.create_task(agent.run_turn(user_id="u", thread_id="t", message="first"))
    await asyncio.wait_for(entered.wait(), 5)
    await asyncio.sleep(1.2)
    try:
        second = await asyncio.wait_for(agent.run_turn(user_id="u", thread_id="t", message="second"), 5)
        assert second["status"] == "busy"
    finally:
        finish.set()
        await first


async def test_p0c_busy_returns_busy_answer():
    redis = ShortLockRedis(fakeredis.aioredis.FakeRedis())
    held = redis.lock("sahay:turn:u:t")
    await held.acquire()

    async def handler(self, **kwargs):
        yield {"type": "final", "result": {"status": "answered"}}

    try:
        result = await make_agent(redis, handler).run_turn(user_id="u", thread_id="t", message="hi")
        assert result["status"] == "busy"
        assert result["answer"]
    finally:
        await held.release()


async def test_p0c_release_after_expiry_does_not_raise():
    redis = ShortLockRedis(fakeredis.aioredis.FakeRedis())
    before = metrics.ADMISSION.labels("lock_not_owned")._value.get()

    async def handler(self, **kwargs):
        await redis.redis.delete("sahay:turn:u:t")
        yield {"type": "final", "result": {"status": "answered"}}

    result = await make_agent(redis, handler).run_turn(user_id="u", thread_id="t", message="hi")
    assert result["status"] == "answered"
    assert metrics.ADMISSION.labels("lock_not_owned")._value.get() == before + 1


async def test_p0c_lock_taken_before_admission_slot():
    redis = ShortLockRedis(fakeredis.aioredis.FakeRedis())
    held = redis.lock("sahay:turn:u:t")
    await held.acquire()
    slots = []

    class Admission:
        @asynccontextmanager
        async def slot(self):
            slots.append(True)
            yield True

    async def handler(self, **kwargs):
        yield {"type": "final", "result": {"status": "answered"}}

    try:
        result = await make_agent(redis, handler, Admission()).run_turn(user_id="u", thread_id="t", message="hi")
        assert result["status"] == "busy"
        assert slots == []
    finally:
        await held.release()


async def test_p0c_renewal_failure_cancels_active_turn():
    redis = ShortLockRedis(fakeredis.aioredis.FakeRedis())
    original_lock = redis.lock
    cancelled = asyncio.Event()

    def broken_lock(name, **kwargs):
        lock = original_lock(name, **kwargs)

        async def fail_extend(*args, **kwargs):
            raise ConnectionError("redis unavailable")

        lock.extend = fail_extend
        return lock

    redis.lock = broken_lock

    async def handler(self, **kwargs):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
        yield {"type": "final", "result": {"status": "answered"}}

    result = await asyncio.wait_for(make_agent(redis, handler).run_turn(user_id="u", thread_id="t", message="hi"), 0.5)
    assert cancelled.is_set()
    assert result["status"] == "busy"


async def test_p0c_renewal_failure_during_admission_does_not_run_handler():
    redis = ShortLockRedis(fakeredis.aioredis.FakeRedis())
    original_lock = redis.lock
    invoked = []

    def broken_lock(name, **kwargs):
        lock = original_lock(name, **kwargs)

        async def fail_extend(*args, **kwargs):
            raise ConnectionError("redis unavailable")

        lock.extend = fail_extend
        return lock

    redis.lock = broken_lock

    class Admission:
        @asynccontextmanager
        async def slot(self):
            await asyncio.sleep(0.1)
            yield True

    async def handler(self, **kwargs):
        invoked.append(True)
        yield {"type": "final", "result": {"status": "answered"}}

    result = await make_agent(redis, handler, Admission()).run_turn(user_id="u", thread_id="t", message="hi")
    assert result["status"] == "busy"
    assert not invoked
