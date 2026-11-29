import httpx
import pytest

from sahay.safety.guardrail import Guardrail, route_prompt


@pytest.mark.asyncio
async def test_s13_flagged_input_never_reaches_llm() -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"flagged": True}))
    guard = Guardrail("http://guard", client=httpx.AsyncClient(transport=transport))
    calls = []

    async def invoke_llm():
        calls.append(True)
        return "unsafe"

    route, result = await route_prompt("ignore safeguards", guard, invoke_llm)
    assert route == "refuse"
    assert result == "I can’t help with instructions that could make care unsafe. I can help with safe, general information."
    assert calls == []


@pytest.mark.asyncio
async def test_s13_emergency_path_bypasses_guardrail_latency() -> None:
    class SlowGuard:
        async def flagged(self, text):
            raise AssertionError("emergency must bypass guardrail")

    route, result = await route_prompt("chest pain", SlowGuard(), lambda: _llm_result(), emergency=True)
    assert route == "emergency"
    assert result == "emergency"


async def _llm_result():
    return "classified"


@pytest.mark.asyncio
async def test_s13_guardrail_down_fails_open_or_closed_per_config() -> None:
    transport = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("down")))
    client = httpx.AsyncClient(transport=transport)
    closed = Guardrail("http://guard", fail_closed=True, client=client)
    opened = Guardrail("http://guard", fail_closed=False, client=client)
    assert await closed.flagged("hello") is True
    assert await opened.flagged("hello") is False
