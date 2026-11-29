from __future__ import annotations

import fakeredis.aioredis
import pytest

from sahay.reliability.degradation import DegradationController


@pytest.mark.asyncio
async def test_r10_levels_escalate_on_failures() -> None:
    controller = DegradationController()
    await controller.observe(error_rate=0.8, p95_s=10, all_breakers_open=True)
    level = await controller.observe(error_rate=0.8, p95_s=10, all_breakers_open=True)
    assert level == 4


@pytest.mark.asyncio
async def test_r10_hysteresis_prevents_flapping() -> None:
    controller = DegradationController()
    assert await controller.observe(error_rate=0, p95_s=0, all_breakers_open=False) == 0
    assert await controller.observe(error_rate=0.8, p95_s=10, all_breakers_open=True) == 0
    assert await controller.observe(error_rate=0, p95_s=0, all_breakers_open=False) == 0


@pytest.mark.asyncio
async def test_r10_level_shared_across_two_instances() -> None:
    redis = fakeredis.aioredis.FakeRedis()
    one, two = DegradationController(redis), DegradationController(redis)
    await one.observe(error_rate=0.8, p95_s=10, all_breakers_open=True)
    await one.observe(error_rate=0.8, p95_s=10, all_breakers_open=True)
    assert await two.get_level() == 4


@pytest.mark.asyncio
async def test_r10_l4_serves_offline_engine_and_emergency_still_works() -> None:
    from sahay.config import Settings
    from sahay.llm.router import ModelRouter

    controller = DegradationController()
    await controller.observe(error_rate=0.9, p95_s=10, all_breakers_open=True)
    await controller.observe(error_rate=0.9, p95_s=10, all_breakers_open=True)
    router = ModelRouter(Settings(llm_provider="offline"), degradation=controller)
    answer = await router.generate(tier="fast", system="", messages=[{"role": "user", "content": "hello"}], task="chat")
    assert answer.model == "offline"
    from sahay.safety.triage import triage
    assert triage("I have chest pain").emergency
