import asyncio

import pytest

from sahay.config import Settings
from sahay.llm.base import LLMError
from sahay.llm.router import ModelRouter
from sahay.reliability.breaker import CircuitBreaker


class FailingProvider:
    name = "test"

    def __init__(self, error):
        self.error = error

    async def generate(self, **kwargs):
        raise self.error


def router_for(error, retries=0):
    settings = Settings(model_fast="same", model_fallback="same", llm_max_retries=retries,
                        degrade_to_offline=False)
    return ModelRouter(settings, provider=FailingProvider(error))


async def call(router):
    return await router.generate(tier="fast", system="", messages=[], task="test")


@pytest.mark.asyncio
async def test_r3_cancelled_probe_releases_half_open():
    router = router_for(asyncio.CancelledError())
    breaker = router._breaker("same")
    breaker.record_failure()
    breaker._opened_at = 0
    with pytest.raises(asyncio.CancelledError):
        await call(router)
    assert breaker.allow()


@pytest.mark.asyncio
async def test_r3_unexpected_exception_records_failure():
    router = router_for(ValueError("provider failed"))
    with pytest.raises(LLMError):
        await call(router)
    assert router._breaker("same")._failures == 1


@pytest.mark.asyncio
async def test_r3_one_request_counts_one_failure(monkeypatch):
    async def no_sleep(_):
        return None
    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    router = router_for(LLMError("provider failed"), retries=2)
    with pytest.raises(LLMError):
        await call(router)
    assert router._breaker("same")._failures == 1


def test_r3_existing_threshold_behavior_unchanged():
    breaker = CircuitBreaker("model", failure_threshold=2)
    breaker.record_failure()
    assert breaker.state == "closed"
    breaker.record_failure()
    assert breaker.state == "open"


def test_r3_sliding_failure_and_slow_call_rates():
    failure = CircuitBreaker("failure", failure_threshold=10, window_size=4,
                             failure_rate_threshold=0.5)
    failure.record_failure()
    failure.record_success()
    failure.record_success()
    assert failure.state == "closed"
    failure.record_failure()
    assert failure.state == "open"

    slow = CircuitBreaker("slow", window_size=2, slow_call_threshold_s=1.0,
                          slow_call_rate_threshold=0.5)
    slow.record_success(0.1)
    assert slow.state == "closed"
    slow.record_success(1.1)
    assert slow.state == "open"


@pytest.mark.asyncio
async def test_r3_old_request_does_not_release_active_probe():
    from sahay.llm.base import LLMResponse

    old_started = asyncio.Event()
    old_release = asyncio.Event()
    probe_started = asyncio.Event()
    probe_release = asyncio.Event()

    class Provider:
        name = "test"

        async def generate(self, **kwargs):
            task = kwargs["task"]
            if task == "old":
                old_started.set()
                await old_release.wait()
                return LLMResponse()
            if task == "fail":
                raise LLMError("failed")
            probe_started.set()
            await probe_release.wait()
            return LLMResponse()

    router = ModelRouter(Settings(model_fast="same", model_fallback="same", llm_max_retries=0,
                                  breaker_failures=1, breaker_reset_s=0, degrade_to_offline=False),
                         provider=Provider())

    async def generate(task):
        return await router.generate(tier="fast", system="", messages=[], task=task)

    old = asyncio.create_task(generate("old"))
    await old_started.wait()
    with pytest.raises(LLMError):
        await generate("fail")
    probe = asyncio.create_task(generate("probe"))
    await probe_started.wait()
    old_release.set()
    await old
    assert not router._breaker("same").allow()
    probe_release.set()
    await probe
