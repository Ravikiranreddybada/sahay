"""An idle demo stays awake in the daytime and leaves its database alone."""

import asyncio
from datetime import datetime
from types import SimpleNamespace

import httpx
import pytest

from sahay.api import idle
from sahay.config import Settings


def test_health_probes_are_not_visits():
    state = SimpleNamespace(last_visit=1.0)
    idle.note_visit(state, "/healthz", 50.0)
    assert state.last_visit == 1.0
    idle.note_visit(state, "/v1/chat", 60.0)
    assert state.last_visit == 60.0


def test_maintenance_follows_visits_and_is_hourly_when_quiet():
    assert idle.maintenance_due(100, last_visit=90, last_run=40)
    assert not idle.maintenance_due(160, last_visit=90, last_run=100)
    assert idle.maintenance_due(100 + idle.QUIET_MAINTENANCE_S, last_visit=90, last_run=100)


@pytest.mark.parametrize(("hour", "awake"), [(8, False), (9, True), (20, True), (21, False)])
def test_awake_only_in_the_daytime(hour, awake):
    assert idle.in_hours(datetime(2026, 12, 23, hour, 30, tzinfo=idle.IST), 9, 21) is awake
    assert not idle.in_hours(datetime(2026, 12, 23, hour, 30, tzinfo=idle.IST), 9, 9)


async def test_ping_uses_the_public_address_and_survives_a_failure():
    seen: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(503 if len(seen) == 1 else 200)

    client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    task = asyncio.create_task(idle.keep_awake("https://demo.example/", 0, 24, every_s=0.001, client=client))
    while len(seen) < 2:
        await asyncio.sleep(0.001)
    task.cancel()
    assert set(seen) == {"https://demo.example/healthz"}


def test_render_address_turns_it_on(monkeypatch):
    monkeypatch.delenv("SAHAY_KEEP_AWAKE_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://demo.example")
    assert Settings(_env_file=None).keep_awake_url == "https://demo.example"
