"""Share the visit brief with a doctor: a link that expires, can be revoked, and records every open.

The link holds a random token (stored hashed). Opening it runs the same consent-checked tool as the
chat on behalf of the person who made it, so a link stops working when their access to a relative ends."""

from __future__ import annotations

import hashlib
import secrets
import time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints

from .. import auth
from ..auth import Principal
from ..store import access_audit
from .client_ip import public_rate_limit

router = APIRouter()
GONE = "This link is no longer available."
Member = Annotated[str, StringConstraints(max_length=40, pattern=r"^[A-Za-z][A-Za-z .'-]*$")]


class ShareIn(BaseModel):
    member: Member = "self"
    days: int = Field(default=1, ge=1, le=7)
    confirm: Literal[True]


class OpenIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _brief(req: Request, user_id: str, member: str) -> dict[str, Any] | None:
    result = await req.app.state.agent.deps.hub.call(
        "get_visit_brief", {} if member == "self" else {"member": member}, user_id=user_id, thread_id="brief-share")
    return result.result


@router.get("/v1/me/briefs")
async def list_shares(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    rows = await req.app.state.agent.deps.sql.fetch(
        "domain", "SELECT share_id AS id, member, created_at, expires_at, opened FROM brief_shares "
        "WHERE user_id=? AND expires_at>? ORDER BY created_at DESC", (p.sub, time.time()))
    return {"links": rows}


@router.post("/v1/me/briefs")
async def create_share(req: Request, body: ShareIn, p: Principal = Depends(auth.demo_member)) -> dict[str, Any]:
    if await _brief(req, p.sub, body.member) is None:
        raise HTTPException(403, "These records are not open to you.")
    token, share_id, now = secrets.token_urlsafe(32), secrets.token_urlsafe(9), time.time()
    expires = now + body.days * 86400
    await req.app.state.agent.deps.sql.execute(
        "domain", "INSERT INTO brief_shares VALUES (?,?,?,?,?,?,0)",
        (share_id, _hash(token), p.sub, body.member, now, expires))
    return {"id": share_id, "token": token, "expires_at": expires}


@router.delete("/v1/me/briefs/{share_id}")
async def revoke_share(req: Request, share_id: str, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    count = await req.app.state.agent.deps.sql.execute(
        "domain", "DELETE FROM brief_shares WHERE share_id=? AND user_id=?", (share_id, p.sub))
    if not count:
        raise HTTPException(404, "No such link.")
    return {"revoked": True}


@router.post("/v1/briefs/open", dependencies=[Depends(public_rate_limit)])
async def open_share(req: Request, body: OpenIn) -> dict[str, Any]:
    """For the doctor holding the link: no sign-in. The token is in the body, so it never reaches an access log."""
    sql = req.app.state.agent.deps.sql
    rows = await sql.fetch("domain", "SELECT * FROM brief_shares WHERE token_hash=? AND expires_at>?",
                           (_hash(body.token), time.time()))
    if not rows:
        raise HTTPException(404, GONE)
    share = rows[0]
    brief = await _brief(req, share["user_id"], share["member"])
    await sql.execute("domain", access_audit.INSERT, access_audit.event(
        actor=share["user_id"], subject=share["user_id"], action="brief_opened", scope="medications",
        outcome="allowed" if brief else "denied", reason=f"link:{share['share_id']}"))
    if brief is None:
        raise HTTPException(404, GONE)
    await sql.execute("domain", "UPDATE brief_shares SET opened=opened+1 WHERE share_id=?", (share["share_id"],))
    return {"brief": brief, "expires_at": share["expires_at"]}
