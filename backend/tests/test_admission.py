"""R-1: the Redis admission counter must track per-turn leases in a ZSET so the cap can never
be exceeded, a crashed turn's slot frees on expiry, and a long turn can renew its lease."""

import asyncio

import pytest

fakeredis = pytest.importorskip("fakeredis")


@pytest.fixture
def redis():
    return fakeredis.FakeAsyncRedis()


def make_admission(redis, limit, **kw):
    from sahay.reliability.redis_backends import RedisAdmissionController

    return RedisAdmissionController(redis, limit, **kw)


async def test_r1_cap_never_exceeded_under_concurrency(redis):
    admission = make_admission(redis, 5, lease_s=5)
    peak = 0
    active = 0
    lock = asyncio.Lock()

    async def worker():
        nonlocal peak, active
        allowed, turn_id = await admission.acquire()
        if not allowed:
            return
        async with lock:
            active += 1
            peak = max(peak, active)
        await asyncio.sleep(0.02)
        async with lock:
            active -= 1
        await admission.release(turn_id)

    await asyncio.gather(*(worker() for _ in range(50)))
    assert peak <= 5


async def test_r1_lease_expiry_frees_crashed_turn(redis):
    admission = make_admission(redis, 1, lease_s=0.2)
    allowed, turn_id = await admission.acquire()
    assert allowed
    # simulate a crash: never release. The lease must still expire.
    await asyncio.sleep(0.3)
    allowed2, _ = await admission.acquire()
    assert allowed2, "expired lease from a crashed turn must free the slot"


async def test_r1_counter_survives_longer_than_lease_when_renewed(redis):
    admission = make_admission(redis, 1, lease_s=0.2, renew_interval_s=0.05)
    async with admission.slot() as admitted:
        assert admitted
        await asyncio.sleep(0.35)  # longer than the lease, but renewed twice
        # the slot must still be held: a second acquire must be rejected
        allowed, _ = await admission.acquire()
        assert not allowed, "lease was not renewed and expired while the turn was still running"


async def test_r1_release_unknown_turn_is_noop(redis):
    admission = make_admission(redis, 2, lease_s=5)
    allowed, turn_id = await admission.acquire()
    assert allowed
    active = await admission.release("not-a-real-turn-id")
    assert active == 1, "releasing an unknown turn id must not remove a real lease"
    active2 = await admission.release(turn_id)
    assert active2 == 0
