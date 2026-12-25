"""Reads records for one report. Each tool call runs once, and a failed read is never an empty record."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from ..mcp_servers.hub import ToolResult

Call = Callable[[str, dict[str, Any]], Awaitable[ToolResult]]
Reason = Literal["off", "unavailable", "none"]

# The tools say this when the account simply has no such record.
_NOTHING_THERE = ("No child profile", "There are no health records on this account yet")


class NoFact(Exception):
    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason = reason


class Facts:
    def __init__(self, call: Call, tools: frozenset[str]) -> None:
        self._call = call
        self._tools = tools
        self.read: dict[str, dict[str, Any]] = {}  # for a live client: the system and the time of each read
        self._running: dict[str, asyncio.Task[ToolResult]] = {}

    def on(self, tool: str) -> bool:
        return tool in self._tools

    async def get(self, tool: str, **args: Any) -> dict[str, Any]:
        if not self.on(tool):
            raise NoFact("off")
        key = f"{tool}|{json.dumps(args, sort_keys=True)}"
        if key not in self._running:
            self._running[key] = asyncio.ensure_future(self._call(tool, args))
        answer = await self._running[key]
        if answer.result is not None:
            if source := answer.result.get("record_source"):
                self.read = {**self.read, tool: source}
            return answer.result
        raise NoFact("none" if (answer.error or "").startswith(_NOTHING_THERE) else "unavailable")
