"""Send a report as a link. Staff make and remove links; the person with the link and the birth date opens it."""

from __future__ import annotations

import hmac
import re
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from ..auth import Principal
from ..channels.email import ADDRESS, report_ready
from ..reports import links
from ..reports.template import Template
from ..store.tenant import org_scope
from ..tenancy import live, patients, settings
from ._handlers import _limit
from .client_ip import public_rate_limit
from .mail import send_or_say
from .people_routes import live_staff
from .report_routes import current_template, make_report, read_identity, report_number

router = APIRouter(prefix="/v1")
GONE = "This link does not work any more. Ask the hospital for a new one."
FULL_DATE = re.compile(r"\d{4}-\d\d-\d\d")


class ReportLinkIn(BaseModel):
    patient: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9-]+$")
    email: str = Field(min_length=6, max_length=200)
    template: Template | None = None
    confirm: Literal[True]  # the screen shows the patient and the address first

    @field_validator("email")
    @classmethod
    def _one_address(cls, value: str) -> str:
        if not ADDRESS.fullmatch(value.strip()):
            raise ValueError("give one e-mail address")
        return value.strip().casefold()


class ReportOpenIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    birth_date: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")


@router.get("/org/reports/links")
async def list_links(req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    found = await links.everything(req.app.state.agent.deps.sql, p.org)
    return {"links": [{**x, "locked": bool(x["locked"])} for x in found], "email_ready": req.app.state.channels.email.ready}


@router.post("/org/reports/links", status_code=201)
async def send_link(body: ReportLinkIn, req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    await _limit(req, p.sub)
    sql, s = req.app.state.agent.deps.sql, req.app.state.settings
    patient, org = await patients.by_id(sql, p.org, body.patient), await live.get(sql, p.org)
    if patient is None or org is None:
        raise HTTPException(404, "No such patient.")
    identity = await read_identity(req, p, patient.patient_id, patient.record_ref)
    if not identity["read"]:
        raise HTTPException(502, "The record system did not answer. Try again.")
    if not FULL_DATE.fullmatch(identity["birth_date"]):
        raise HTTPException(409, "The record has no full birth date, and the birth date protects the link. Print the report instead.")
    made = await links.make(sql, org_id=p.org, actor=p.sub, patient_id=patient.patient_id, sent_to=body.email, ttl_s=s.report_link_ttl_s,
                            template=body.template or await current_template(req, p, org.kind))
    letter = report_ready(org.name, f"{s.web_public_url.rstrip('/')}/report#{made['token']}", max(1, s.report_link_ttl_s // 86_400))
    return {**made, "email": await send_or_say(req, body.email, letter, kind="report_link", user_id=p.sub, key=f"report:{made['link_id']}")}


@router.delete("/org/reports/links/{link_id}")
async def remove_link(link_id: str, req: Request, p: Principal = Depends(live_staff)) -> dict[str, bool]:
    if not await links.remove(req.app.state.agent.deps.sql, p.org, p.sub, link_id):
        raise HTTPException(404, "No such link.")
    return {"removed": True}


@router.post("/report-links/open", dependencies=[Depends(public_rate_limit)])
async def open_link(body: ReportOpenIn, req: Request) -> dict[str, Any]:
    """No sign-in. The token is in the body, so it never stands in an access log. The report is read now, not stored."""
    sql = req.app.state.agent.deps.sql
    link = await links.use_one_try(sql, body.token)
    if link is None:
        raise HTTPException(404, GONE)
    maker = Principal(sub=link.created_by, role="staff", org=link.org_id)
    with org_scope(link.org_id):
        # Written before the record is read. If the access record cannot be stored, nothing opens.
        await sql.execute("domain", *links.audit(maker.sub, link.patient_id, "report.link_try", link.link_id))
        patient, org = await patients.by_id(sql, link.org_id, link.patient_id), await settings.turn_context(sql, maker.sub, link.org_id)
        if patient is None or org is None:
            raise HTTPException(404, GONE)
        identity = await read_identity(req, maker, patient.patient_id, patient.record_ref)
        if not identity["read"]:
            await links.give_back(sql, link)
            raise HTTPException(502, "The hospital's record system did not answer. Try again in a few minutes.")
        if not hmac.compare_digest(identity["birth_date"], body.birth_date):
            raise HTTPException(403, "This is not the birth date in the record. The link stops after five wrong tries.")
        number = report_number(org["name"])
        await sql.execute("domain", *links.audit(maker.sub, link.patient_id, "report.open", f"{link.link_id} {number}"))
        report = await make_report(req, maker, account=patient.patient_id, name=patient.name, identity=identity, org=org, number=number,
                                   template=Template.model_validate_json(link.template))
        await links.opened(sql, link)
    return {**report, "expires_at": link.expires_at}
