"""People of a live client: who has access, invitations, and joining with an invitation."""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .. import auth
from ..auth import Principal
from ..tenancy import live, people
from ._handlers import _limit
from .mail import send_invitation
from .org_routes import org_console

router = APIRouter(prefix="/v1")


class InviteIn(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=2, max_length=80)
    role: Literal["owner", "admin", "staff"]
    send: bool = False  # also send the link by e-mail

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.casefold()


class AcceptIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


async def live_staff(p: Principal = Depends(org_console)) -> Principal:
    if not live.is_live(p.org):
        raise HTTPException(404, "The demo has no staff accounts.")
    return p


async def live_admin(p: Principal = Depends(live_staff)) -> Principal:
    if p.role not in {"owner", "admin"}:
        raise HTTPException(403, "Ask an owner or an admin of your organisation to change this.")
    return p


def _may_manage(p: Principal, role: str) -> None:
    if role in {"owner", "admin"} and p.role != "owner":
        raise HTTPException(403, "Only an owner can add or remove an owner or an admin.")


@router.get("/org/people")
async def list_people(req: Request, p: Principal = Depends(live_admin)) -> dict[str, Any]:
    sql = req.app.state.agent.deps.sql
    found = await people.everyone(sql, p.org)
    return {"people": [{"person_id": x.person_id, "name": x.name, "email": x.email, "role": x.role, "joined_at": x.joined_at,
                        "you": x.sub == p.sub} for x in found],
            "invitations": await people.invitations(sql, p.org), "email_ready": req.app.state.channels.email.ready}


@router.post("/org/people/invitations", status_code=201)
async def invite(body: InviteIn, req: Request, p: Principal = Depends(live_admin)) -> dict[str, Any]:
    """Returns the link token once. Sahay sends it by e-mail only when `send` is set."""
    await _limit(req, p.sub)
    _may_manage(p, body.role)
    made = await people.invite(req.app.state.agent.deps.sql, org_id=p.org, actor=p.sub, email=body.email, name=body.name,
                               role=body.role, patient_id=None, ttl_s=req.app.state.settings.invite_ttl_s)
    return {**made, "email": await send_invitation(req, p, made, body.email) if body.send else "off"}


@router.delete("/org/people/invitations/{invite_id}")
async def cancel_invitation(invite_id: str, req: Request, p: Principal = Depends(live_admin)) -> dict[str, bool]:
    if not await people.cancel_invitation(req.app.state.agent.deps.sql, p.org, p.sub, invite_id):
        raise HTTPException(404, "No such invitation.")
    return {"removed": True}


@router.delete("/org/people/{person_id}")
async def remove_person(person_id: str, req: Request, p: Principal = Depends(live_admin)) -> dict[str, bool]:
    sql = req.app.state.agent.deps.sql
    person = await people.by_id(sql, p.org, person_id)
    if person is None:
        raise HTTPException(404, "No such person.")
    _may_manage(p, person.role)
    if not await people.remove(sql, p.org, p.sub, person_id):
        raise HTTPException(409, "The last owner cannot be removed. Add another owner first.")
    return {"removed": True}


@router.post("/join")
async def join(body: AcceptIn, req: Request) -> dict[str, str]:
    """Join a client with an invitation. The sign-in proves the e-mail address; the link proves the invitation."""
    s, sql = req.app.state.settings, req.app.state.agent.deps.sql
    if not s.platform_live:
        raise HTTPException(404, "Not found")
    token = auth._bearer(req)
    if not token:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    p = await asyncio.to_thread(auth.verify_principal, s, token)
    await auth.check_session(getattr(req.app.state, "redis", None), p, sql)
    await _limit(req, f"join:{p.sub}")
    person = await people.accept(sql, token=body.token, sub=p.sub, email=p.email)
    return {"role": person.role, "organisation": person.org_id}
