from __future__ import annotations

import asyncio

import pytest

from sahay.reliability.bulkhead import Bulkhead, RetryBudget, should_shed


def test_r9_retry_budget_blocks_retry_storm() -> None:
    budget = RetryBudget(window=10, retry_fraction=0.2)
    for _ in range(10):
        budget.record_request()
    assert budget.allow_retry() is True
    budget.record_retry()
    assert budget.allow_retry() is True
    budget.record_retry()
    assert budget.allow_retry() is False


@pytest.mark.asyncio
async def test_r9_semaphore_caps_concurrency() -> None:
    bulkhead = Bulkhead(limit=2)
    active = peak = 0

    async def call() -> None:
        nonlocal active, peak
        async with bulkhead:
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1

    await asyncio.gather(*(call() for _ in range(8)))
    assert peak == 2


def test_r9_connection_error_trips_server_breaker() -> None:
    from sahay.reliability.breaker import CircuitBreaker

    breaker = CircuitBreaker("mcp", failure_threshold=1)
    breaker.record_failure()
    assert breaker.state == "open"
    assert breaker.allow() is False


def test_r9_smalltalk_shed_before_faq() -> None:
    assert should_shed("chitchat", pressure=0.8)
    assert not should_shed("policy_faq", pressure=0.8)
    assert should_shed("policy_faq", pressure=0.95)


def test_r9_emergency_never_shed() -> None:
    assert not should_shed("emergency", pressure=1.0)
    assert not should_shed("confirmed_write", pressure=1.0)
