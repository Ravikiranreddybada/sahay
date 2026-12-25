"""Provider-neutral LLM contract.

Messages use Anthropic-style content blocks (text / tool_use / tool_result) because that is
the richest common format; adapters translate if a provider needs something else.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from .pricing import model_config

Tier = Literal["fast", "smart"]


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    server: str = "local"
    writes: bool = False  # write tools need human confirmation (see agent/nodes/tools.py)

    def to_anthropic(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    cached_tokens: int = 0
    model: str = ""
    stop_reason: str = ""


ErrorKind = Literal["auth", "model", "quota", "request", "unavailable"]


class LLMError(Exception):
    """A provider call that failed. `kind` is ours and safe to store; the message may hold provider text."""

    def __init__(self, message: str = "", *, kind: ErrorKind = "unavailable") -> None:
        super().__init__(message)
        self.kind: ErrorKind = kind


def error_kind(status: int, text: str = "") -> ErrorKind:
    if status in (401, 403) or "API_KEY_INVALID" in text:
        return "auth"
    if status == 404:
        return "model"
    if status == 429:
        return "quota"
    return "unavailable" if status >= 500 else "request"


class LLM(Protocol):
    name: str

    async def generate(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        tool_choice: dict[str, Any] | None = None,
        max_tokens: int = 1024,
        task: str = "chat",
        hints: dict[str, Any] | None = None,
        temperature: float | None = None,
    ) -> LLMResponse: ...


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    config = model_config()
    prices = config["models"].get(model, config["models"][config["default_model"]])
    p_in = prices["input_usd_per_million"]
    p_out = prices["output_usd_per_million"]
    return (tokens_in * p_in + tokens_out * p_out) / 1_000_000
