"""P0-C: the Redis turn lock must survive a long turn, never 500 on contention, never
raise on a late release, and must be taken before the admission slot."""

import asyncio

import pytest

from sahay.agent.graph import Agent, Deps
from sahay.config import Settings
from sahay.reliability.admission import AdmissionController

fakeredis = pytest.importorskip("fakeredis")


class StubLLM:
    name = "stub"

    async def generate(self, **kw):
        raise AssertionError("not reached in these tests")


def make_agent(redis) -> Agent:
    s = Settings()
    deps = Deps(settings=s, router=None, hub=None, index=None, cache=None, traces=None, handoffs=None, prompts={})
    agent = Agent.__new__(Agent)
    agent.deps = deps
    agent.graph = None
    agent._locks = {}
    agent.redis = redis
    agent.admission = AdmissionController(s.max_inflight_turns)
    agent.lock_timeout_s = 0.3
    agent.lock_blocking_timeout_s = 0.2
    agent.lock_renew_interval_s = 0.1
    return agent


@pytest.fixture
def redis():
    return fakeredis.FakeAsyncRedis()


async def test_p0c_lock_renews_during_long_turn(redis, monkeypatch):
    agent = make_agent(redis)  # lock_timeout_s=0.3, lock_renew_interval_s=0.1
    started = asyncio.Event()

    async def slow_stream(**kw):
        started.set()
        await asyncio.sleep(0.5)  # longer than lock_timeout_s (0.3s): only survives via renewal
        yield {"type": "final", "result": {"status": "answered"}}

    monkeypatch.setattr(agent, "_stream_turn", slow_stream)

    task = asyncio.create_task(_drain(agent.stream_turn(user_id="u1", thread_id="t1")))
    await started.wait()
    pttl0 = await redis.pttl("sahay:turn:u1:t1")
    assert 0 < pttl0 <= 400, f"lock timeout is not using the configured 0.3s (pttl={pttl0}ms)"

    await asyncio.sleep(0.35)  # past the original 0.3s timeout
    pttl1 = await redis.pttl("sahay:turn:u1:t1")
    assert pttl1 > 0, "lock key expired mid-turn: it is not being renewed"

    events = await task
    assert events[-1]["result"]["status"] == "answered"


async def test_p0c_busy_returns_busy_answer(redis, monkeypatch):
    agent = make_agent(redis)

    async def hang_stream(**kw):
        await asyncio.sleep(1.0)
        yield {"type": "final", "result": {"status": "answered"}}

    monkeypatch.setattr(agent, "_stream_turn", hang_stream)

    first = asyncio.create_task(_drain(agent.stream_turn(user_id="u2", thread_id="t2")))
    await asyncio.sleep(0.05)
    events = await _drain(agent.stream_turn(user_id="u2", thread_id="t2"))
    assert events[-1]["type"] == "final"
    assert events[-1]["result"]["status"] == "busy"
    first.cancel()
    try:
        await first
    except asyncio.CancelledError:
        pass


async def test_p0c_release_after_expiry_does_not_raise(redis, monkeypatch):
    agent = make_agent(redis)
    agent.lock_renew_interval_s = 10.0  # disable renewal so the lock really expires

    async def slow_stream(**kw):
        await asyncio.sleep(0.5)  # longer than lock_timeout_s (0.3s): key expires mid-turn
        yield {"type": "final", "result": {"status": "answered"}}

    monkeypatch.setattr(agent, "_stream_turn", slow_stream)
    events = await _drain(agent.stream_turn(user_id="u3", thread_id="t3"))
    assert events[-1]["result"]["status"] == "answered"


async def test_p0c_lock_taken_before_admission_slot(redis, monkeypatch):
    agent = make_agent(redis)
    order: list[str] = []

    real_lock = agent._lock

    def spy_lock(key):
        order.append("lock")
        return real_lock(key)

    monkeypatch.setattr(agent, "_lock", spy_lock)

    class SpyAdmission(AdmissionController):
        async def acquire(self):
            order.append("admission")
            return await super().acquire()

    agent.admission = SpyAdmission(agent.deps.settings.max_inflight_turns)

    async def fast_stream(**kw):
        yield {"type": "final", "result": {"status": "answered"}}

    monkeypatch.setattr(agent, "_stream_turn", fast_stream)
    await _drain(agent.stream_turn(user_id="u4", thread_id="t4"))
    assert order == ["lock", "admission"]


async def _drain(aiter):
    return [ev async for ev in aiter]
