import httpx
import pytest

from sahay.llm.vllm_adapter import VLLMAdapter


@pytest.mark.asyncio
async def test_m_l4_2_local_down_falls_through_to_hosted() -> None:
    from sahay.config import Settings
    from sahay.llm.base import LLMResponse
    from sahay.llm.router import ModelRouter

    class Hosted:
        name = "hosted"
        async def generate(self, **kwargs):
            return LLMResponse(text="hosted-answer", model="hosted-model")

    local = VLLMAdapter("http://vllm", client=httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(503))))
    router = ModelRouter(Settings(_env_file=None, llm_provider="offline", local_llm_enabled=True,
                                  local_llm_endpoint="http://vllm"), provider=Hosted(), local_provider=local)
    response = await router.generate(tier="fast", system="", messages=[{"role": "user", "content": "hello"}], task="chat")
    assert response.text == "hosted-answer"


def test_m_l4_2_local_breaker_independent() -> None:
    from sahay.config import Settings
    from sahay.llm.router import ModelRouter

    router = ModelRouter(Settings(_env_file=None))
    assert router._breaker("local:model") is not router._breaker("hosted:model")


@pytest.mark.asyncio
async def test_m_l4_2_guided_json_request_shape() -> None:
    seen = {}
    async def handle(request):
        seen.update(__import__("json").loads(await request.aread()))
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok":true}'}}],
                                          "usage": {"prompt_tokens": 2, "completion_tokens": 3}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    response = await VLLMAdapter("http://vllm", client=client).generate(
        model="qwen", system="safety", messages=[{"role": "user", "content": "hi"}],
        hints={"json_schema": {"type": "object"}},
    )
    assert response.text == '{"ok":true}'
    assert seen["response_format"]["type"] == "json_schema"
    assert seen["model"] == "qwen"


def test_m_l4_2_emergency_path_never_uses_llm() -> None:
    from pathlib import Path
    graph = Path("sahay/agent/graph.py").read_text()
    assert '"emergency": "emergency"' in graph
    assert 'for n in ("emergency", "handoff", "smalltalk")' in graph
