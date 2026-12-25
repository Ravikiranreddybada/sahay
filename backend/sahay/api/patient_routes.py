"""Patients of a live client: staff find one record by its hospital number, compare it, and confirm the match.

There is no search by name. The record is read again when staff confirm it, so the saved name comes from the
hospital's system and not from the browser.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from ..auth import Principal
from ..connections import store
from ..connections.check import SERVICE_REASONS
from ..connections.fhir import FhirServer, system_id
from ..connections.outbound import OutboundError, outbound
from ..connections.vault import VaultError
from ..store import access_audit
from ..tenancy import patients, people
from ._handlers import _limit
from .mail import send_invitation
from .people_routes import live_admin, live_staff

router = APIRouter(prefix="/v1/org")
READ_S = 10.0


class FindIn(BaseModel):
    number: str = Field(min_length=2, max_length=120, pattern=r"^[A-Za-z0-9:/._\-|]+$")  # "123" or "system|123"


class LinkIn(BaseModel):
    record_ref: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9.\-]+$")
    confirm: Literal[True]


class PatientInviteIn(BaseModel):
    send: bool = False
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.casefold()


class RefillIn(BaseModel):
    decision: Literal["supplied", "declined"]


async def _ask(req: Request, p: Principal, what: Callable[[FhirServer], Any]) -> tuple[Any, store.Connection]:
    deps = req.app.state.agent.deps
    conn = await store.active(deps.sql, p.org, "records")
    if conn is None:
        raise HTTPException(409, "Connect your hospital record system first.")
    try:
        secret = deps.clients.vault.open(p.org, conn.connection_id, conn.sealed)
        return await asyncio.to_thread(lambda: what(FhirServer(conn, secret, outbound(), time.monotonic() + READ_S))), conn
    except VaultError:
        raise HTTPException(502, "The saved key cannot be opened. Delete the connection and add it again.") from None
    except OutboundError as exc:
        if exc.kind == "missing":
            raise HTTPException(404, "The record system has no such patient.") from None
        raise HTTPException(502, SERVICE_REASONS[exc.kind]) from None


@router.get("/patients")
async def list_patients(req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    sql = req.app.state.agent.deps.sql
    joined = {x.patient_id for x in await people.everyone(sql, p.org) if x.patient_id}
    invited = {x["patient_id"] for x in await people.invitations(sql, p.org) if x["patient_id"]}
    return {"patients": [{"patient_id": x.patient_id, "name": x.name, "record_ref": x.record_ref,
                          "access": "joined" if x.patient_id in joined else "invited" if x.patient_id in invited else "none"}
                         for x in await patients.everyone(sql, p.org)], "email_ready": req.app.state.channels.email.ready}


@router.post("/patients/find")
async def find_patient(body: FindIn, req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    """The records with exactly this number. The access record is written before the hospital is asked."""
    await _limit(req, p.sub)
    await req.app.state.agent.deps.sql.execute("domain", access_audit.INSERT, access_audit.event(
        actor=p.sub, subject=None, action="patient.find", scope="patients", outcome="allowed", reason=p.role))
    found, _ = await _ask(req, p, lambda server: server.by_number(body.number))
    return {"matches": found}


@router.post("/patients", status_code=201)
async def link_patient(body: LinkIn, req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    await _limit(req, p.sub)
    record, conn = await _ask(req, p, lambda server: server.patient(body.record_ref))
    made = await patients.link(req.app.state.agent.deps.sql, org_id=p.org, actor=p.sub, name=record["name"],
                               record_ref=body.record_ref, system_id=system_id(conn))
    return {"patient_id": made.patient_id, "name": made.name, "record_ref": made.record_ref}


@router.delete("/patients/{patient_id}")
async def unlink_patient(patient_id: str, req: Request, p: Principal = Depends(live_admin)) -> dict[str, bool]:
    if not await patients.unlink(req.app.state.agent.deps.sql, p.org, p.sub, patient_id):
        raise HTTPException(404, "No such patient.")
    return {"removed": True}


@router.post("/patients/{patient_id}/invitation", status_code=201)
async def invite_patient(patient_id: str, body: PatientInviteIn, req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    """A link for this patient's own sign-in. Sahay sends it by e-mail only when `send` is set."""
    await _limit(req, p.sub)
    sql = req.app.state.agent.deps.sql
    found = await patients.by_id(sql, p.org, patient_id)
    if found is None:
        raise HTTPException(404, "No such patient.")
    if any(x.patient_id == patient_id for x in await people.everyone(sql, p.org)):
        raise HTTPException(409, "This patient has a sign-in already.")
    made = await people.invite(sql, org_id=p.org, actor=p.sub, email=body.email, name=found.name, role="patient",
                               patient_id=patient_id, ttl_s=req.app.state.settings.invite_ttl_s)
    return {**made, "email": await send_invitation(req, p, made, body.email) if body.send else "off"}


@router.post("/queue/refills/{request_id}")
async def close_refill(request_id: str, body: RefillIn, req: Request, p: Principal = Depends(live_staff)) -> dict[str, str]:
    """Staff record what happened with a refill request. Sahay itself supplies nothing."""
    changed = await req.app.state.agent.deps.sql.transaction("domain", [
        ("UPDATE refill_requests SET status=? WHERE request_id=? AND status='waiting_for_pharmacist' AND user_id IN "
         "(SELECT sub FROM org_people WHERE org_id=? AND role='patient')", (body.decision, request_id, p.org)),
        (access_audit.INSERT, access_audit.event(actor=p.sub, subject=request_id, action="refill.close", scope="refills",
                                                 outcome="allowed", reason=body.decision)),
    ])
    if not changed[0]:
        raise HTTPException(404, "No such open request.")
    return {"request_id": request_id, "status": body.decision}
