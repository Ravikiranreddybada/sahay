"""R-3: the circuit breaker's half-open probe must release on any outcome (including a
cancelled call), any exception must count as a failure of that model, and a single logical
request must count as at most one failure even after internal retries."""

import asyncio

import pytest

from sahay.config import Settings
from sahay.llm.base import LLMError, LLMResponse, ToolCall
from sahay.llm.router import ModelRouter
from sahay.reliability.breaker import CircuitBreaker


def test_r3_existing_threshold_behavior_unchanged():
    b = CircuitBreaker("m", failure_threshold=2, reset_timeout_s=0.05)
    b.record_failure()
    b.record_failure()
    assert b.state == "open" and not b.allow()
    import time

    time.sleep(0.06)
    assert b.allow() and not b.allow()  # exactly one half-open probe
    b.record_success()
    assert b.state == "closed"


class CancelledOnce:
    """Raises CancelledError on the first call, as a client-disconnect-mid-call would."""
    name = "cancels"

    def __init__(self):
        self.calls = 0

    async def generate(self, **kw):
        self.calls += 1
        raise asyncio.CancelledError()


async def test_r3_cancelled_probe_releases_half_open():
    s = Settings(llm_max_retries=0, model_smart="a", model_fallback="a", breaker_failures=1, breaker_reset_s=0.01,
                 degrade_to_offline=False)
    r = ModelRouter(s, provider=CancelledOnce())
    br = r._breaker("a")
    br.record_failure()  # opens (threshold=1)
    assert br.state == "open"
    import time

    time.sleep(0.02)
    assert br.state == "half_open"

    with pytest.raises(asyncio.CancelledError):
        await r.generate(tier="smart", system="s", messages=[{"role": "user", "content": "q"}], task="x")

    assert br._half_open_probe is False, "a cancelled probe must release, not stay stuck half-open forever"


class AlwaysRaises:
    """Raises a plain, unexpected exception type: not LLMError, not TimeoutError."""
    name = "boom"

    def __init__(self):
        self.calls = 0

    async def generate(self, **kw):
        self.calls += 1
        raise ValueError("unexpected provider bug")


async def test_r3_unexpected_exception_records_failure():
    s = Settings(llm_max_retries=0, model_smart="a", model_fallback="a", degrade_to_offline=False)
    r = ModelRouter(s, provider=AlwaysRaises())
    br = r._breaker("a")
    with pytest.raises(Exception):
        await r.generate(tier="smart", system="s", messages=[{"role": "user", "content": "q"}], task="x")
    assert br._failures == 1, "an exception type other than LLMError/TimeoutError must still count as a failure"


class AlwaysDownRetried:
    name = "down"

    def __init__(self):
        self.calls = 0

    async def generate(self, **kw):
        self.calls += 1
        raise LLMError("503")


async def test_r3_one_request_counts_one_failure():
    s = Settings(llm_max_retries=2, model_smart="a", model_fallback="a", degrade_to_offline=False)
    provider = AlwaysDownRetried()
    r = ModelRouter(s, provider=provider)
    br = r._breaker("a")
    with pytest.raises(Exception):
        await r.generate(tier="smart", system="s", messages=[{"role": "user", "content": "q"}], task="x")
    assert provider.calls == 3, "3 attempts (1 + 2 retries) should have been made against the provider"
    assert br._failures == 1, "one logical request must count as one failure, not one per retry attempt"


class FlakyThenGood:
    name = "flaky"

    def __init__(self):
        self.calls = 0

    async def generate(self, **kw):
        self.calls += 1
        if self.calls < 2:
            raise LLMError("transient")
        return LLMResponse(tool_calls=[ToolCall("1", "noop", {})])


async def test_r3_retry_then_success_counts_zero_failures():
    s = Settings(llm_max_retries=2, model_smart="a", model_fallback="a")
    r = ModelRouter(s, provider=FlakyThenGood())
    br = r._breaker("a")
    await r.generate(tier="smart", system="s", messages=[{"role": "user", "content": "q"}], task="x")
    assert br._failures == 0, "a request that eventually succeeds must not leave the breaker's failure count non-zero"
