"""Outside apps connected over MCP."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from .. import auth
from ..auth import Principal
from ._handlers import _agent, app


def _mcp(req: Request) -> Any:
    if getattr(req.app.state, "mcp", None) is None:
        raise HTTPException(404, "Connecting outside apps is not turned on here.")
    return req.app.state.mcp


def _access_labels(scopes: list[str]) -> list[str]:
    from ..mcp_gateway import SERVER_LABELS

    return [SERVER_LABELS.get(scope.removesuffix(":read"), scope) for scope in scopes]


@app.get("/v1/me/connections")
async def my_connections(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    provider = getattr(req.app.state, "mcp", None)
    if provider is None:
        return {"url": None, "connections": []}
    rows = await provider.connections(p.sub)
    return {"url": provider.resource_url, "connections": [{**row, "access": _access_labels(row["scopes"])} for row in rows]}


@app.delete("/v1/me/connections/{grant_id}")
async def remove_connection(grant_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, int]:
    removed = await _mcp(req).disconnect(p.sub, grant_id)
    if not removed:
        raise HTTPException(404, "No such connection.")
    return {"removed": removed}


@app.get("/v1/me/connections/requests/{request_id}")
async def connection_request(request_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    found = await _mcp(req).request(request_id)
    if not found:
        raise HTTPException(404, "This connection request has expired. Start again from the other app.")
    client, params = found
    return {"client": client.client_name or "Unnamed client", "returns_to": params.redirect_uri.host or str(params.redirect_uri),
            "access": _access_labels(params.scopes or [])}


class ConnectionDecision(BaseModel):
    approve: bool


@app.post("/v1/me/connections/requests/{request_id}")
async def decide_connection(request_id: str, body: ConnectionDecision, req: Request,
                            p: Principal = Depends(auth.member)) -> dict[str, str]:
    gate = getattr(_agent(req), "consent_gate", None)
    if body.approve and gate is not None and await gate.blocks(p.sub):
        raise HTTPException(403, "Please accept Sahay's notice in the chat first.")
    redirect = await _mcp(req).decide(request_id, p.sub, body.approve)
    if redirect is None:
        raise HTTPException(404, "This connection request has expired. Start again from the other app.")
    return {"redirect_url": redirect}
