"""The "Test" button: one small real call with fixed text. It never sends patient data."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from ..llm.base import LLM, LLMError, ToolSpec
from .ai import Http, adapter
from .store import Connection

log = logging.getLogger("sahay.connections")

REASONS = {
    "auth": "The provider refused this key. Check the key and add it again.",
    "model": "This key cannot use the chosen model. Choose another model.",
    "quota": "The key works, but its limit at the provider is used up.",
    "request": "The provider refused the test request.",
    "unavailable": "The provider did not answer. Try the test again in a minute.",
}
_TOOL = ToolSpec("emit_test", "Return the word that the user gives you.",
                 {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]})


@dataclass(frozen=True)
class Outcome:
    passed: bool
    detail: str


async def _ask(provider: LLM, model: str) -> bool:
    """The same kind of call that a real answer needs, so a model that cannot do it is not switched on."""
    reply: Any = await provider.generate(
        model=model, system="You test a connection.", messages=[{"role": "user", "content": "The word is ready."}], tools=[_TOOL],
        tool_choice={"type": "tool", "name": _TOOL.name}, max_tokens=300, task="connection_test")
    return any(call.name == _TOOL.name for call in reply.tool_calls)


async def test_ai(conn: Connection, secret: str, http: Http) -> Outcome:
    provider = adapter(conn.provider, secret, http)
    for model in dict.fromkeys((conn.config["fast"], conn.config["smart"])):
        try:
            if not await _ask(provider, model):
                return Outcome(False, f"{model} answered, but not in the form that Sahay needs. Choose another model.")
        except LLMError as exc:
            return Outcome(False, REASONS[exc.kind])
        except Exception as exc:  # noqa: BLE001 - never show or store what a provider library says
            log.warning("connection test failed: %s", type(exc).__name__)
            return Outcome(False, REASONS["unavailable"])
    return Outcome(True, "The key and the models work.")


async def run(conn: Connection, secret: str, http: Http) -> Outcome:
    if conn.kind == "ai":
        return await test_ai(conn, secret, http)
    return Outcome(False, "This service cannot be tested yet.")
