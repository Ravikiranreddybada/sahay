"""The live-client side of Sahay with a made-up hospital, for showing it to people. Start it with ``scripts/showcase.sh``.

The product code is the real one. Only the outside services are stand-ins (``showcase_world.py``). It refuses to start
outside a developer's computer, and the Docker image does not hold this folder. Never deploy it.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import replace
from typing import Any

import httpx

from loadtest.showcase_world import World, think
from sahay.config import get_settings
from sahay.connections import app_assistant, app_client
from sahay.connections.ai import Http
from sahay.connections.apps import APPS
from sahay.connections.outbound import Outbound, set_outbound
from sahay.llm.router import use_client_router

log = logging.getLogger("sahay.showcase")
HERE = os.environ["SHOWCASE_API_URL"]  # this server, as the browser sees it
WORK_EVERY_S = 2.0

_s = get_settings()
_real = [name for name, value in _s if value and (name.endswith("_endpoint") or name in {"whatsapp_access_token", "neon_auth_url", "mcp_public_url"})]
if _real:
    raise RuntimeError(f"The showcase must reach no real service. Remove these settings: {', '.join(_real)}")
if _s.env != "dev" or _s.database_url or _s.redis_url or not _s.platform_live or not HERE.startswith("http://127.0.0.1:"):
    raise RuntimeError("The showcase runs only on this computer, with its own empty data folder. Start it with scripts/showcase.sh")

world = World()
set_outbound(Outbound(lambda host, port: ("93.184.216.34",), httpx.MockTransport(world.answer)))
app_client.set_target(lambda app, http: world.apps[app.id])
for _name in ("slack", "gmail", "calendar"):  # the sign-in page of Slack and Google is a page of ours here
    APPS[_name] = replace(APPS[_name], authorize_url=f"{HERE}/showcase/sign-in/{_name}")

from loadtest.showcase_pages import build_pages  # noqa: E402
from loadtest.showcase_seed import seed  # noqa: E402
from sahay.channels.worker import OutboxWorker  # noqa: E402
from sahay.main import app as sahay  # noqa: E402
from sahay.store.tenant import every_org  # noqa: E402
from sahay.tenancy import events, jobs  # noqa: E402

# The made-up model can only play the staff assistant. Patients get Sahay's own offline engine, as without a key.
_staff: ContextVar[bool] = ContextVar("showcase_staff", default=False)
_ask = app_assistant.ask


async def _ask_as_staff(*args: Any, **kwargs: Any) -> dict[str, Any]:
    mark = _staff.set(True)
    try:
        return await _ask(*args, **kwargs)
    finally:
        _staff.reset(mark)


app_assistant.ask = _ask_as_staff
_add_hook = events.add_hook


async def _add_hook_and_tell(*args: Any, **kwargs: Any) -> dict[str, str]:
    """An owner copies the new secret to the receiver by hand. Here the receiver learns it at once."""
    made = await _add_hook(*args, **kwargs)
    world.hook_secrets.append(made["secret"])
    return made


events.add_hook = _add_hook_and_tell


async def work(due: bool = False) -> None:
    """What the worker process does by the clock. With ``due``, as if a day and a week went by."""
    deps, email = sahay.state.agent.deps, sahay.state.channels.email
    if due:
        with every_org():
            await deps.sql.execute("domain", "UPDATE schedules SET done_day='2000-01-01'", ())
    await events.run_once(deps, email, sahay.state.settings)
    await jobs.run_once(deps, email, sahay.state.settings)
    outbox = OutboxWorker(email.outbox, email.deliver_outbox)
    while await outbox.dispatch_once():
        pass


async def _work_loop(busy: asyncio.Lock) -> None:
    while True:
        await asyncio.sleep(WORK_EVERY_S)
        try:
            async with busy:
                await work()
        except Exception:  # one bad pass must not end the showcase; the next one tries again
            log.exception("a work pass failed")


shown: dict[str, str] = {}
_busy = asyncio.Lock()


async def run_due() -> None:
    async with _busy:
        await work(due=True)


_start = sahay.router.lifespan_context


@asynccontextmanager
async def _lifespan(started: Any) -> AsyncIterator[Any]:
    async with _start(started) as state:
        clients = sahay.state.agent.deps.clients
        clients.http = Http(httpx.AsyncClient(transport=httpx.MockTransport(think)), clients.http.anthropic)
        sahay.state.channels.email.http = httpx.AsyncClient(transport=httpx.MockTransport(world.post_mail))
        enter = clients.enter

        async def enter_as(org_id: str) -> None:
            if _staff.get():
                await enter(org_id)
            else:
                use_client_router(None)

        clients.enter = enter_as
        shown.update(await seed(sahay, sahay.state.settings))
        loop = asyncio.create_task(_work_loop(_busy))
        try:
            yield state
        finally:
            loop.cancel()


sahay.router.lifespan_context = _lifespan
_pages = build_pages(world, shown, run_due)


async def app(scope: Any, receive: Any, send: Any) -> None:
    """The showcase pages stand beside the product, so they do not change its routes or its security headers."""
    mine = scope["type"] == "http" and scope["path"].startswith("/showcase")
    await (_pages if mine else sahay)(scope, receive, send)
