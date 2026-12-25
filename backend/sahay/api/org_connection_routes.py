"""The outside services of an organisation.

A demo session can look at the list; it can never store a key. On a live client the owner adds, tests, switches
and deletes connections, after a recent sign-in with a second factor. No route returns a saved key.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

from ..auth import Principal
from ..config import Settings
from ..connections import check, store
from ..connections.catalog import catalogue
from ..connections.forms import MAX_SECRET, FormError, clean
from ..connections.vault import VaultError
from ..tenancy import live
from ._handlers import _limit
from .org_routes import org_console

router = APIRouter(prefix="/v1/org/connections")


def app_redirect(s: Settings) -> str:
    """Where an app sends a staff member back. The owner enters this address in the OAuth app."""
    return f"{s.web_public_url.rstrip('/')}/connected"


NO_KEYS_HERE = "The demo has no login, so it never takes a key. Nothing was saved."


class ConnectionIn(BaseModel):
    provider: str = Field(min_length=2, max_length=20)
    secret: SecretStr = Field(SecretStr(""), max_length=MAX_SECRET)
    config: dict[str, str] = Field(default_factory=dict, max_length=10)


async def owner(req: Request, p: Principal = Depends(org_console)) -> Principal:
    if not live.is_live(p.org):
        raise HTTPException(403, NO_KEYS_HERE)
    if p.role != "owner":
        raise HTTPException(403, "Only an owner of your organisation can change connections.")
    if p.auth_time is None or time.time() - p.auth_time > req.app.state.settings.reauth_max_age_s:
        raise HTTPException(403, "Please sign in again to confirm it is you.", headers={"X-Reauth-Required": "1"})
    if not p.mfa:
        raise HTTPException(403, "Sign in with a second factor to change connections.")
    await _limit(req, p.sub)
    return p


async def _find(req: Request, p: Principal, connection_id: str) -> store.Connection:
    conn = await store.by_id(req.app.state.agent.deps.sql, p.org, connection_id)
    if conn is None:
        raise HTTPException(404, "No such connection.")
    return conn


async def _test(req: Request, p: Principal, conn: store.Connection) -> store.Connection:
    deps = req.app.state.agent.deps
    try:
        secret = deps.clients.vault.open(p.org, conn.connection_id, conn.sealed) if conn.sealed else ""
        outcome = await check.run(conn, secret, deps.clients.http, app_redirect(req.app.state.settings))
    except VaultError:
        outcome = check.Outcome(False, "The saved key cannot be opened. Delete this connection and add it again.")
    await store.record_test(deps.sql, conn, p.sub, "passed" if outcome.passed else "failed", outcome.detail)
    deps.clients.forget(conn)
    return await _find(req, p, conn.connection_id)


@router.get("")
async def list_connections(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    deps = req.app.state.agent.deps
    if live.is_live(p.org):
        saved = await store.everything(deps.sql, p.org)
        return {"mode": "live", "engine": next((c.public()["name"] for c in saved if c.kind == "ai" and c.enabled), "offline engine"),
                "groups": catalogue(), "connections": [c.public() for c in saved], "can_change": p.role == "owner",
                "redirect": app_redirect(req.app.state.settings)}
    engine = "offline engine" if (mode := deps.router.mode) == "offline" else mode
    return {"mode": "demo", "engine": engine, "groups": catalogue(), "connections": [], "can_change": False}


@router.post("", status_code=201)
async def add_connection(body: ConnectionIn, req: Request, p: Principal = Depends(owner)) -> dict[str, Any]:
    """Save a connection, switched off, and test it at once."""
    deps = req.app.state.agent.deps
    try:
        config, secret = clean(body.provider, body.config, body.secret.get_secret_value())
        conn = await store.add(deps.sql, deps.clients.vault, org_id=p.org, actor=p.sub, provider=body.provider, config=config, secret=secret)
    except FormError as exc:
        raise HTTPException(422, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return (await _test(req, p, conn)).public()


@router.post("/{connection_id}/test")
async def test_connection(connection_id: str, req: Request, p: Principal = Depends(owner)) -> dict[str, Any]:
    return (await _test(req, p, await _find(req, p, connection_id))).public()


@router.post("/{connection_id}/on")
async def switch_on(connection_id: str, req: Request, p: Principal = Depends(owner)) -> dict[str, Any]:
    conn = await _find(req, p, connection_id)
    if conn.test_status != "passed":
        raise HTTPException(409, "Test this connection first. Only a connection that works can be switched on.")
    await store.switch(req.app.state.agent.deps.sql, conn, p.sub, True)
    return (await _find(req, p, connection_id)).public()


@router.post("/{connection_id}/off")
async def switch_off(connection_id: str, req: Request, p: Principal = Depends(owner)) -> dict[str, Any]:
    await store.switch(req.app.state.agent.deps.sql, await _find(req, p, connection_id), p.sub, False)
    return (await _find(req, p, connection_id)).public()


@router.delete("/{connection_id}")
async def delete_connection(connection_id: str, req: Request, p: Principal = Depends(owner)) -> dict[str, bool]:
    conn = await _find(req, p, connection_id)
    await store.delete(req.app.state.agent.deps.sql, conn, p.sub)
    req.app.state.agent.deps.clients.forget(conn)
    return {"removed": True}
