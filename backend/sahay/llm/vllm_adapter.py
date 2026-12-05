"""OpenAI-compatible vLLM adapter using guided JSON decoding when requested."""

from __future__ import annotations

import json
from typing import Any

import httpx

from .base import LLMError, LLMResponse, ToolCall, ToolSpec


class VLLMAdapter:
    name = "vllm"

    def __init__(self, endpoint: str, *, timeout_s: float = 15.0, client: httpx.AsyncClient | None = None) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.timeout_s = timeout_s
        self.client = client

    async def generate(self, *, model: str, system: str, messages: list[dict[str, Any]],
                       tools: list[ToolSpec] | None = None, tool_choice: dict[str, Any] | None = None,
                       max_tokens: int = 1024, task: str = "chat", hints: dict[str, Any] | None = None,
                       temperature: float | None = None) -> LLMResponse:
        chat = [{"role": "system", "content": system}, *messages]
        body: dict[str, Any] = {"model": model, "messages": chat, "max_tokens": max_tokens}
        if temperature is not None:
            body["temperature"] = temperature
        if tools:
            body["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                                   "parameters": t.input_schema}} for t in tools]
            if tool_choice:
                body["tool_choice"] = tool_choice
        schema = (hints or {}).get("json_schema")
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": task, "schema": schema, "strict": True}}
        try:
            if self.client:
                response = await self.client.post(f"{self.endpoint}/v1/chat/completions", json=body, timeout=self.timeout_s)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    response = await client.post(f"{self.endpoint}/v1/chat/completions", json=body)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError(f"local inference request failed: {type(exc).__name__}") from exc
        choice = data["choices"][0]
        message = choice["message"]
        calls = [ToolCall(id=row.get("id", ""), name=row["function"]["name"],
                          args=json.loads(row["function"].get("arguments") or "{}"))
                 for row in message.get("tool_calls", [])]
        usage = data.get("usage", {})
        return LLMResponse(text=message.get("content") or "", tool_calls=calls,
                           tokens_in=int(usage.get("prompt_tokens", 0)),
                           tokens_out=int(usage.get("completion_tokens", 0)), model=data.get("model", model),
                           stop_reason=choice.get("finish_reason", ""))
