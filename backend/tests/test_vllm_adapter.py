"""The local-model adapter speaks OpenAI chat; the agent speaks content blocks."""
import json

import httpx
import pytest

from sahay.config import get_settings
from sahay.llm.base import LLMError, ToolSpec
from sahay.llm.router import ModelRouter
from sahay.llm.vllm_adapter import VLLMAdapter

TOOL = ToolSpec(name="emit_x", description="d", input_schema={"type": "object"})


def _adapter(reply: dict, seen: list) -> VLLMAdapter:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": reply, "finish_reason": "stop"}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 3}, "model": "m"})

    return VLLMAdapter("http://local", client=httpx.AsyncClient(transport=httpx.MockTransport(handle)))


async def test_tool_history_and_forced_tool_are_translated():
    seen: list = []
    reply = {"content": None, "tool_calls": [{"id": "c2", "function": {"name": "emit_x", "arguments": '{"a": 1}'}}]}
    history = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "c1", "name": "emit_x", "input": {"a": "bad"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "is_error": True, "content": "nope"}]},
    ]
    out = await _adapter(reply, seen).generate(model="m", system="s", messages=history, tools=[TOOL],
                                               tool_choice={"type": "tool", "name": "emit_x"})
    body = seen[0]
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "tool"]
    assert body["messages"][2]["tool_calls"][0]["function"] == {"name": "emit_x", "arguments": '{"a": "bad"}'}
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "c1", "content": "nope"}
    assert body["tool_choice"] == {"type": "function", "function": {"name": "emit_x"}}
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert (out.tool_calls[0].args, out.tokens_in, out.tokens_out) == ({"a": 1}, 7, 3)


async def test_unreadable_tool_arguments_are_a_model_error():
    reply = {"content": None, "tool_calls": [{"id": "c", "function": {"name": "emit_x", "arguments": "{oops"}}]}
    with pytest.raises(LLMError):
        await _adapter(reply, []).generate(model="m", system="s", messages=[], tools=[TOOL])


def test_vllm_provider_has_no_silent_offline_stand_in():
    settings = get_settings().model_copy(update={"llm_provider": "vllm", "local_llm_endpoint": "http://local",
                                                 "local_llm_enabled": True, "local_llm_model": "Qwen/Qwen3-8B"})
    router = ModelRouter(settings)
    assert router.mode == "vllm" and router.local_provider is None
    assert router._model_for("fast") == router._model_for("smart") == router._fallback_model() == "Qwen/Qwen3-8B"
    with pytest.raises(RuntimeError, match="ENDPOINT"):
        ModelRouter(settings.model_copy(update={"local_llm_endpoint": None}))
