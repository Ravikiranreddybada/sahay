from __future__ import annotations

import inspect
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from sahay.agent.runner import Agent


@pytest.mark.asyncio
async def test_se7_confirm_without_pending_returns_409() -> None:
    agent = object.__new__(Agent)

    class Graph:
        async def aget_state(self, _config: dict[str, Any]) -> SimpleNamespace:
            return SimpleNamespace(tasks=[])

    agent.graph = Graph()
    assert await agent.has_pending("member-a", "thread-1") is False


@pytest.mark.asyncio
async def test_se7_confirm_wrong_user_cannot_see_thread() -> None:
    seen: list[str] = []
    agent = object.__new__(Agent)

    class Graph:
        async def aget_state(self, config: dict[str, Any]) -> SimpleNamespace:
            seen.append(config["configurable"]["thread_id"])
            return SimpleNamespace(tasks=[])

    agent.graph = Graph()
    await agent.has_pending("member-b", "thread-1")
    assert seen == ["member-b:thread-1"]


def test_se7_main_does_not_touch_private_pending() -> None:
    main_source = Path(inspect.getfile(Agent)).parents[1].joinpath("api", "chat_routes.py").read_text()
    assert "._pending" not in main_source
    assert main_source.count("Depends(_pending_agent)") == 2
