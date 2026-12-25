"""WhatsApp, the outbox and reminders."""

from __future__ import annotations

import asyncio
import hmac
import json
import uuid
from typing import Any

from fastapi import BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

from .. import auth
from ..auth import Principal
from ..channels import whatsapp as wa
from ..config import Settings
from ..store import sandbox
from ..store.sql import store_call
from ._handlers import SimulateIn, _agent, app
from .client_ip import public_rate_limit, webhook_rate_limit
from .ops_routes import _next_page, _page_size, _visible_to_viewer


@app.get("/v1/channels/whatsapp/webhook", dependencies=[Depends(public_rate_limit)])
async def wa_verify(req: Request) -> Response:
    """Meta's one-time subscription handshake."""
    q = req.query_params
    if q.get("hub.mode") == "subscribe" and hmac.compare_digest(
        (q.get("hub.verify_token") or "").encode(), req.app.state.settings.whatsapp_verify_token.encode()
    ):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "verification failed")


@app.post("/v1/channels/whatsapp/webhook", dependencies=[Depends(webhook_rate_limit)])
async def wa_webhook(req: Request, background: BackgroundTasks) -> dict[str, str]:
    s: Settings = req.app.state.settings
    raw = await req.body()
    if s.whatsapp_app_secret:
        if not wa.verify_signature(s.whatsapp_app_secret, raw, req.headers.get("x-hub-signature-256")):
            raise HTTPException(401, "bad signature")
    elif s.env != "dev":
        raise HTTPException(503, "SAHAY_WHATSAPP_APP_SECRET is not configured")
    try:
        msgs = wa.parse(json.loads(raw))
    except (json.JSONDecodeError, AttributeError) as e:
        raise HTTPException(400, "malformed payload") from e
    if s.env not in {"dev", "demo"}:
        # Commit intake before returning 200. A crash or rollout after this point
        # leaves the message available to a separately deployed worker.
        accepted = await req.app.state.inbound_jobs.enqueue(msgs)
        return {"status": "accepted", "messages": str(accepted)}
    channel = req.app.state.channels.whatsapp

    async def work() -> None:
        for m in msgs:
            await channel.handle(m)

    # Meta wants a 200 within seconds and retries otherwise: acknowledge now, answer after.
    background.add_task(work)
    return {"status": "accepted", "messages": str(len(msgs))}


_DEMO_NUMBERS = (("919800000001", "Ananya", "U1001"), ("919800000002", "Rahul", "U1002"),
                 ("919800000003", "Fatima", "U1003"))


def _spare_number(p: Principal) -> str:
    """One unlinked number per visitor, so linking can be tried in the simulator."""
    return sandbox.sandbox_phone(f"spare-{p.sub.removeprefix('viewer-')}")


async def _viewer_numbers(req: Request, p: Principal) -> list[tuple[str, str, str]]:
    """(phone, name, account) for the visitor's own copies of the demo families, creating any missing."""
    visitor, sql = p.sub.removeprefix("viewer-"), _agent(req).deps.sql
    out = []
    for _, name, persona in _DEMO_NUMBERS:
        account = await sandbox.ensure_sandbox(sql, persona, visitor)
        out.append((sandbox.sandbox_phone(account), name, account))
    return out


@app.get("/v1/channels/whatsapp/numbers")
async def wa_numbers(req: Request, p: Principal = Depends(auth.ops_view)) -> list[dict[str, str]]:
    """Numbers the simulator may send from."""
    if p.role == "viewer":
        mine = [{"phone": phone, "who": f"{name} (your copy)"} for phone, name, _ in await _viewer_numbers(req, p)]
        return [*mine, {"phone": _spare_number(p), "who": "Spare number (not linked)"}]
    shared = [{"phone": phone, "who": f"{name} ({account})"} for phone, name, account in _DEMO_NUMBERS]
    return [*shared, {"phone": "911111111111", "who": "Unlinked number"}]


@app.post("/v1/channels/whatsapp/simulate")
async def wa_simulate(body: SimulateIn, req: Request, p: Principal = Depends(auth.ops_view)) -> dict[str, Any]:
    """Run one inbound WhatsApp message through the real channel code, synchronously."""
    if req.app.state.settings.env not in {"dev", "demo"}:
        # Outside dev and the synthetic demo this would let an operator speak as any member and confirm their writes.
        raise HTTPException(404, "Not found")
    if p.role == "viewer" and body.phone not in {_spare_number(p), *(n for n, _, _ in await _viewer_numbers(req, p))}:
        raise HTTPException(403, "In the public demo you can message only from your own demo numbers.")
    ch = req.app.state.channels
    ids = await ch.whatsapp.handle(wa.Inbound(msg_id=f"sim-{uuid.uuid4().hex[:10]}", phone=body.phone, text=body.text))
    outbox = {o["id"]: o for o in await store_call(ch.outbox.list, 100)}
    return {"replies": [outbox[i] for i in ids if i in outbox]}


@app.get("/v1/channels/outbox")
async def outbox(req: Request, response: Response, limit: int = 50, before: str | None = None,
                 p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    if p.role == "viewer":
        rows, _ = await store_call(req.app.state.channels.outbox.page, _page_size(200))
        own = set(_visible_to_viewer(p))
        spare = _spare_number(p)  # replies to it have no account until it is linked
        return [row for row in rows if row["user_id"] in own or row["recipient"] == spare][:_page_size(limit)]
    rows, cursor = await store_call(req.app.state.channels.outbox.page, _page_size(limit), before=before)
    _next_page(response, cursor)
    return rows


@app.get("/v1/channels/outbox/dead", dependencies=[Depends(auth.ops)])
async def outbox_dead(req: Request, response: Response, limit: int = 50,
                      before: str | None = None) -> list[dict[str, Any]]:
    """Messages that exhausted their delivery attempts and will not be sent."""
    rows, cursor = await store_call(req.app.state.channels.outbox.page, _page_size(limit), before=before, status="dead")
    _next_page(response, cursor)
    return rows


@app.get("/v1/reminders/due")
async def reminders_due(req: Request, p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    only = set(_visible_to_viewer(p)) if p.role == "viewer" else None
    due = await asyncio.to_thread(req.app.state.channels.reminders.due, None, only)
    return [{k: v for k, v in r.items() if k != "phone"} for r in due]


@app.get("/v1/me/reminders/due")
async def my_reminders_due(req: Request, p: Principal = Depends(auth.member)) -> list[dict[str, Any]]:
    """The signed-in person's own reminders. The staff list above covers every account."""
    due = await asyncio.to_thread(req.app.state.channels.reminders.due, None, {p.sub})
    return [{k: v for k, v in r.items() if k != "phone"} for r in due]


@app.post("/v1/reminders/run")
async def reminders_run(req: Request, p: Principal = Depends(auth.ops_view)) -> dict[str, Any]:
    only = set(_visible_to_viewer(p)) if p.role == "viewer" else None
    return await req.app.state.channels.reminders.sweep(only=only)


# ------------------------------------------------------------------------------- platform
