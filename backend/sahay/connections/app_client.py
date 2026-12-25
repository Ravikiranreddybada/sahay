"""Calls one allowed tool on one app's MCP server, as the staff member who signed in."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from .apps import App, AppTool

log = logging.getLogger("sahay.connections")
CALL_S = 25.0
MAX_TEXT = 12_000
KNOWN_S = 600.0

Target = Callable[[App, httpx2.AsyncClient], Any]
_known: dict[str, tuple[float, dict[str, set[str]]]] = {}  # what each server offers: names only, the same for every client


class AppError(Exception):
    """`kind` is auth, changed, refused, unavailable (the tool was not called) or unknown (it was, and no answer came).
    It never holds what the app sent."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def _remote(app: App, http: httpx2.AsyncClient) -> Any:
    return streamable_http_client(app.mcp_url, http_client=http)


_target: Target = _remote
_transport: httpx2.AsyncBaseTransport | None = None  # a test gives its own


def set_target(target: Target | None) -> None:
    """A test gives a server in this process."""
    global _target
    _target = target or _remote
    _known.clear()


async def _offers(app: App, client: Client) -> dict[str, set[str]]:
    kept = _known.get(app.id)
    if kept and kept[0] > time.monotonic():
        return kept[1]
    found: dict[str, set[str]] = {}
    cursor: str | None = None
    for _ in range(10):
        page = await client.list_tools(cursor=cursor)
        found |= {t.name: set((t.input_schema or {}).get("properties", {})) for t in page.tools}
        cursor = page.next_cursor
        if not cursor:
            break
    _known[app.id] = (time.monotonic() + KNOWN_S, found)
    return found


def _text(result: Any) -> str:
    text = "\n".join(part.text for part in result.content if getattr(part, "type", "") == "text")
    if not text and result.structured_content is not None:
        text = json.dumps(result.structured_content, ensure_ascii=False)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n[cut: the answer was longer]"


async def call(app: App, tool: AppTool, args: dict[str, Any], token: str) -> str:
    """No redirect, no proxy from the environment: the token goes to the fixed address only."""
    if problem := tool.check(args):
        raise ValueError(problem)
    refused: list[int] = []  # the MCP library drops the status of a refusal, so it is read here
    called = False

    async def note(response: httpx2.Response) -> None:
        if 400 <= response.status_code < 500:
            refused.append(response.status_code)

    try:
        async with asyncio.timeout(CALL_S), httpx2.AsyncClient(
                headers={"Authorization": f"Bearer {token}"}, timeout=CALL_S, trust_env=False, follow_redirects=False,
                transport=_transport, event_hooks={"response": [note]}) as http:
            async with Client(_target(app, http)) as client:
                offered = (await _offers(app, client)).get(tool.name)
                if offered is not None and set(args) <= offered:
                    refused.clear()
                    called = True
                    result = await client.call_tool(tool.name, args)
    except Exception as exc:  # noqa: BLE001 - never show or store what the app or its library says
        log.warning("app %s failed: %s %s", app.id, type(exc).__name__, refused)
        if 401 in refused:
            raise AppError("auth") from None
        raise AppError("refused" if refused else "unknown" if called else "unavailable") from None
    if not called:
        raise AppError("changed")
    if result.is_error:
        raise AppError("refused")
    return _text(result)
