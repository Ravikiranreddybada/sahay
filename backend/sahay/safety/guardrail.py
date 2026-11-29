"""Optional OpenAI-compatible safety-classifier adapter and routing gate."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import httpx

SAFE_REFUSAL = "I can’t help with instructions that could make care unsafe. I can help with safe, general information."


class Guardrail:
    def __init__(self, endpoint: str | None, *, timeout_s: float = 0.3, fail_closed: bool = True,
                 client: httpx.AsyncClient | None = None) -> None:
        self.endpoint = endpoint.rstrip("/") if endpoint else None
        self.timeout_s = timeout_s
        self.fail_closed = fail_closed
        self.client = client

    async def flagged(self, text: str) -> bool:
        if not self.endpoint:
            return self.fail_closed
        try:
            if self.client:
                response = await self.client.post(f"{self.endpoint}/classify", json={"text": text})
            else:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    response = await client.post(f"{self.endpoint}/classify", json={"text": text})
            response.raise_for_status()
            data: Any = response.json()
            return bool(data["flagged"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return self.fail_closed


async def route_prompt(text: str, guardrail: Any, call_llm: Callable[[], Awaitable[str]], *, emergency: bool = False) -> tuple[str, str]:
    if emergency:
        return "emergency", "emergency"
    if await guardrail.flagged(text):
        return "refuse", SAFE_REFUSAL
    return "classify", await call_llm()
