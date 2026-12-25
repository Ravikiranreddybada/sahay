"""Alerts for staff, webhooks for the client's own systems, and the chat on the client's website."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field, field_validator

from ..auth import Principal
from ..connections.outbound import OutboundError
from ..store.tenant import org_scope
from ..tenancy import events, live, widget
from ._handlers import _ensure_accepting, _limit
from .client_ip import client_ip, public_rate_limit
from .org_connection_routes import owner
from .people_routes import live_admin, live_staff

router = APIRouter(prefix="/v1")
Key = Annotated[str, Path(pattern=r"^wk_[A-Za-z0-9_-]{20,40}$")]


class AlertIn(BaseModel):
    level: Literal["off", "urgent", "all"]


class HookIn(BaseModel):
    url: str = Field(min_length=10, max_length=500)


class WidgetIn(BaseModel):
    origins: list[Annotated[str, Field(max_length=300)]] = Field(max_length=widget.MAX_ORIGINS)
    enabled: bool
    daily_limit: int = Field(widget.DAILY_LIMIT, ge=1, le=20_000)

    @field_validator("origins")
    @classmethod
    def _clean(cls, values: list[str]) -> list[str]:
        try:
            return list(dict.fromkeys(widget.clean_origin(v) for v in values if v.strip()))
        except ValueError:
            raise ValueError("Write each website as https://www.example.com, without a path.") from None


class WidgetAsk(BaseModel):
    message: str = Field(min_length=1, max_length=600)


@router.get("/org/alerts")
async def my_alerts(req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    return {"level": await events.alert_level(req.app.state.agent.deps.sql, p.org, p.sub), "email_ready": req.app.state.channels.email.ready}


@router.post("/org/alerts")
async def set_my_alerts(req: Request, body: AlertIn, p: Principal = Depends(live_staff)) -> dict[str, str]:
    await _limit(req, p.sub)
    if body.level != "off" and not req.app.state.channels.email.ready:
        raise HTTPException(409, "This server cannot send e-mail yet, so an alert would not reach you.")
    await events.set_alerts(req.app.state.agent.deps.sql, p.org, p.sub, body.level)
    return {"level": body.level}


@router.get("/org/webhooks")
async def list_webhooks(req: Request, p: Principal = Depends(live_admin)) -> dict[str, Any]:
    return {"webhooks": await events.hooks_of(req.app.state.agent.deps.sql, p.org), "kinds": list(events.KINDS), "can_change": p.role == "owner"}


@router.post("/org/webhooks", status_code=201)
async def add_webhook(req: Request, body: HookIn, p: Principal = Depends(owner)) -> dict[str, str]:
    """Returns the signing secret once."""
    deps = req.app.state.agent.deps
    try:
        return await events.add_hook(deps.sql, deps.clients.vault, p.org, p.sub, body.url)
    except OutboundError:
        raise HTTPException(422, "Use a public HTTPS address without a user name, a question mark or a # sign.") from None
    except events.TooMany:
        raise HTTPException(409, f"You can have {events.MAX_HOOKS} webhooks. Delete one first.") from None


@router.post("/org/webhooks/{hook_id}/test")
async def test_webhook(req: Request, hook_id: str, p: Principal = Depends(owner)) -> dict[str, Any]:
    deps = req.app.state.agent.deps
    problem = await events.test_message(deps.sql, deps.clients.vault, p.org, hook_id)
    if problem is None:
        raise HTTPException(404, "No such webhook.")
    return {"passed": not problem, "detail": events.SAID.get(problem, "The address took the test message.")}


@router.delete("/org/webhooks/{hook_id}")
async def delete_webhook(req: Request, hook_id: str, p: Principal = Depends(owner)) -> dict[str, bool]:
    if not await events.remove_hook(req.app.state.agent.deps.sql, p.org, hook_id):
        raise HTTPException(404, "No such webhook.")
    return {"deleted": True}


async def _widget(req: Request, org_id: str) -> dict[str, Any]:
    return {"widget": await widget.get(req.app.state.agent.deps.sql, org_id), "address": req.app.state.settings.web_public_url.rstrip("/")}


@router.get("/org/widget")
async def read_widget(req: Request, p: Principal = Depends(live_admin)) -> dict[str, Any]:
    return await _widget(req, p.org)


@router.post("/org/widget")
async def save_widget(req: Request, body: WidgetIn, p: Principal = Depends(live_admin)) -> dict[str, Any]:
    await _limit(req, p.sub)
    if body.enabled and not body.origins:
        raise HTTPException(422, "Add the address of your website first.")
    await widget.save(req.app.state.agent.deps.sql, p.org, p.sub, body.origins, body.enabled, body.daily_limit)
    return await _widget(req, p.org)


# ---------------------------------------------------------------- for everybody, without a sign-in
async def _client_of(req: Request, key: str) -> tuple[str, list[str]]:
    deps = req.app.state.agent.deps
    found = await widget.by_key(deps.sql, key) if deps.clients is not None else None
    if found is None or not live.is_live(found[0]):
        raise HTTPException(404, "This chat is not available.")
    return found


@router.get("/widget/{key}", dependencies=[Depends(public_rate_limit)])
async def open_widget(req: Request, key: Key) -> dict[str, Any]:
    org_id, origins = await _client_of(req, key)
    with org_scope(org_id):
        return {**await widget.shown(req.app.state.agent.deps.sql, org_id), "origins": origins}


@router.post("/widget/{key}/ask")
async def ask_widget(req: Request, key: Key, body: WidgetAsk) -> dict[str, Any]:
    if danger := widget.urgent(body.message):
        return danger  # fixed rules, no read and no model: this answer comes before every limit
    await public_rate_limit(req)
    _ensure_accepting(req)
    org_id, _ = await _client_of(req, key)
    agent = req.app.state.agent
    # Keyed: a plain hash of an address can be turned back by trying every address.
    visitor = hmac.new(agent.deps.settings.auth_secret.encode(), client_ip(req).encode(), hashlib.sha256).hexdigest()[:16]
    with org_scope(org_id):
        async with agent.website_place(org_id) as allowed:
            if not allowed:
                raise HTTPException(429, "Many people are asking right now. Please try again in a moment.", headers={"Retry-After": "10"})
            try:
                async with asyncio.timeout(agent.deps.settings.turn_timeout_s):
                    return await widget.answer(agent.deps, org_id, visitor, body.message)
            except TimeoutError:
                return widget.said(widget.SLOW)
