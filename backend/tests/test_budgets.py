from __future__ import annotations

import pytest

from sahay.reliability.budget import UserBudget


class Clock:
    def __init__(self):
        self.value = 1_800_000_000.0
    def __call__(self):
        return self.value


@pytest.mark.asyncio
async def test_s10_user_blocked_after_budget() -> None:
    budget = UserBudget(None, daily_tokens=100, daily_cost_usd=1.0)
    hold = await budget.reserve("user-1", 90, 0.2)
    assert hold is not None
    await budget.commit("user-1", hold, 90, 0.2)
    assert await budget.reserve("user-1", 20, 0.1) is None


@pytest.mark.asyncio
async def test_s10_emergency_exempt_from_budget() -> None:
    budget = UserBudget(None, daily_tokens=1, daily_cost_usd=0.01)
    hold = await budget.reserve("user-1", 1000, 10.0, emergency=True)
    assert hold is not None


@pytest.mark.asyncio
async def test_s10_budget_resets_next_day() -> None:
    clock = Clock()
    budget = UserBudget(None, daily_tokens=100, daily_cost_usd=1.0, clock=clock)
    hold = await budget.reserve("user-1", 90, 0.2)
    assert hold is not None
    await budget.commit("user-1", hold, 90, 0.2)
    clock.value += 86400
    assert await budget.reserve("user-1", 20, 0.1) is not None


@pytest.mark.asyncio
async def test_s10_two_users_independent() -> None:
    budget = UserBudget(None, daily_tokens=100, daily_cost_usd=1.0)
    hold = await budget.reserve("user-1", 90, 0.2)
    assert hold is not None
    await budget.commit("user-1", hold, 90, 0.2)
    assert await budget.reserve("user-2", 90, 0.2) is not None
