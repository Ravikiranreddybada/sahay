"""OpenAI-compatible vLLM adapter using guided JSON decoding when requested."""

from __future__ import annotations

import json
from typing import Any

import httpx

from .base import LLMError, LLMResponse, ToolCall, ToolSpec


def _openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate the common text and tool blocks to OpenAI chat messages."""
    out: list[dict[str, Any]] = []
    for message in messages:
        raw = message.get("content", "")
        if not isinstance(raw, list):
            out.append({"role": message["role"], "content": str(raw)})
            continue
        images = [{"type": "image_url", "image_url": {"url": f"data:{b['media_type']};base64,{b['data']}"}}
                  for b in raw if b.get("type") == "image"]
        text = "\n".join(str(b.get("text", "")) for b in raw if b.get("type", "text") == "text")
        if images:  # a message with a picture carries a list of parts
            out.append({"role": message["role"], "content": [*images, {"type": "text", "text": text}]})
            continue
        calls = [{"id": str(b["id"]), "type": "function",
                  "function": {"name": b["name"], "arguments": json.dumps(b.get("input", {}), default=str)}}
                 for b in raw if b.get("type") == "tool_use"]
        results = [b for b in raw if b.get("type") == "tool_result"]
        for block in results:  # each result is its own message, directly after the call it answers
            content = block.get("content", "")
            content = content if isinstance(content, str) else json.dumps(content, default=str)
            out.append({"role": "tool", "tool_call_id": str(block["tool_use_id"]), "content": content})
        if calls:
            out.append({"role": "assistant", "content": text or None, "tool_calls": calls})
        elif text:
            out.append({"role": message["role"], "content": text})
    return out


def _tool_calls(rows: list[dict[str, Any]]) -> list[ToolCall]:
    calls = []
    for row in rows:
        try:
            args = json.loads(row["function"].get("arguments") or "{}")
        except json.JSONDecodeError as exc:
            raise LLMError("local model returned unreadable tool arguments") from exc
        calls.append(ToolCall(id=row.get("id", ""), name=row["function"]["name"], args=args))
    return calls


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
        chat = [{"role": "system", "content": system}, *_openai_messages(messages)]
        # Reasoning models would otherwise spend the whole token allowance thinking aloud.
        body: dict[str, Any] = {"model": model, "messages": chat, "max_tokens": max_tokens,
                                "chat_template_kwargs": {"enable_thinking": False}}
        if temperature is not None:
            body["temperature"] = temperature
        if tools:
            body["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                                   "parameters": t.input_schema}} for t in tools]
            if tool_choice and tool_choice.get("type") == "tool":
                body["tool_choice"] = {"type": "function", "function": {"name": tool_choice["name"]}}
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
        calls = _tool_calls(message.get("tool_calls") or [])
        usage = data.get("usage", {})
        return LLMResponse(text=message.get("content") or "", tool_calls=calls,
                           tokens_in=int(usage.get("prompt_tokens", 0)),
                           tokens_out=int(usage.get("completion_tokens", 0)), model=data.get("model", model),
                           stop_reason=choice.get("finish_reason", ""))
