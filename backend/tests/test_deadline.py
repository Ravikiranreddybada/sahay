from __future__ import annotations

import asyncio

import pytest

from sahay.reliability.deadline import bounded_timeout, run_bounded


@pytest.mark.asyncio
async def test_r8_turn_never_exceeds_deadline() -> None:
    loop = asyncio.get_running_loop()
    started = loop.time()
    with pytest.raises(TimeoutError):
        await run_bounded(asyncio.sleep(0.2), deadline=started + 0.02)
    assert loop.time() - started < 0.1


def test_r8_retry_not_started_when_deadline_too_close() -> None:
    assert bounded_timeout(configured=20, deadline=100.5, now=100, minimum=1) is None
    assert bounded_timeout(configured=20, deadline=105, now=100, minimum=1) == 5


def test_r8_emergency_answer_ignores_deadline_shedding() -> None:
    assert bounded_timeout(configured=5, deadline=100, now=100, minimum=1, emergency=True) == 5


def test_r8_tool_timeout_bounded_by_deadline() -> None:
    assert bounded_timeout(configured=5, deadline=103, now=100, minimum=0.1) == 3
