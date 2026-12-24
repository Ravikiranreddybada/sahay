"""The outside services of an organisation. A demo session can look at the list; it can never store a key."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from ..auth import Principal
from ..connections.catalog import catalogue
from .org_routes import org_console

router = APIRouter(prefix="/v1/org/connections")
NO_KEYS_HERE = "The demo has no login, so it never takes a key. Nothing was saved."


@router.get("")
async def list_connections(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    engine = "offline engine" if (mode := req.app.state.agent.deps.router.mode) == "offline" else mode
    return {"mode": "demo", "engine": engine, "groups": catalogue()}


@router.post("")
async def add_connection(p: Principal = Depends(org_console)) -> None:
    # The body is not declared, so it is not parsed, logged or echoed.
    raise HTTPException(403, NO_KEYS_HERE)
