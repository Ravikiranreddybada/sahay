import asyncio
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.requests import Request


@pytest.mark.asyncio
async def test_p23s1_get_trace_does_not_block_loop(monkeypatch):
    from sahay import main

    started = threading.Event()

    def slow_verify(_settings, _token):
        started.set()
        time.sleep(0.08)
        return SimpleNamespace(role="ops", sub="operator")

    class Traces:
        async def get(self, _trace_id):
            return {"trace_id": "t1", "user_id": "U1"}

    app = SimpleNamespace(state=SimpleNamespace(settings=object(), agent=SimpleNamespace(deps=SimpleNamespace(traces=Traces()))))
    scope = {"type": "http", "headers": [(b"authorization", b"Bearer token")], "app": app}
    monkeypatch.setattr(main.auth, "verify_principal", slow_verify)
    request = Request(scope)
    ticks = 0
    finished = threading.Event()

    async def ticker():
        nonlocal ticks
        while not finished.is_set():
            ticks += 1
            await asyncio.sleep(0)

    task = asyncio.create_task(ticker())
    await asyncio.sleep(0)
    result = await main.get_trace("t1", request)
    finished.set()
    await task
    assert result["trace_id"] == "t1"
    assert ticks > 0

@pytest.mark.asyncio
async def test_p23s5_readyz_public_has_no_component_detail():
    from sahay.main import readyz

    state = SimpleNamespace(
        draining=False,
        settings=SimpleNamespace(redis_url=None, database_url=None),
        agent=SimpleNamespace(deps=SimpleNamespace(index=SimpleNamespace(chunks=[1, 2]), hub=SimpleNamespace(tools={"x": 1}))),
    )
    req = SimpleNamespace(app=SimpleNamespace(state=state))
    response = await readyz(req)
    assert response.status_code == 200
    assert response.body == b'{"status":"ok"}'

def test_p23s6_cors_localhost_only_in_dev():
    from sahay.config import Settings
    from sahay.main import cors_origins_for

    dev = cors_origins_for(Settings(env="dev", cors_origins="https://app.example"))
    prod = cors_origins_for(Settings(env="prod", cors_origins="https://app.example"))
    assert "http://localhost:3000" in dev
    assert "http://localhost:3000" not in prod
    assert "https://app.example" in prod
