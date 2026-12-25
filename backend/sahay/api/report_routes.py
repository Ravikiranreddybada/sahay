"""Reports of an organisation: its template, and one report for one patient."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..auth import Principal
from ..health.fhir_rows import NOT_RECORDED
from ..reports import letterhead as heads
from ..reports.build import build_report
from ..reports.letterhead import Letterhead
from ..reports.sections import SECTIONS
from ..reports.template import Template, chosen, default_for, title_for
from ..reports.words import LANGUAGES, READERS, WORDS
from ..store import access_audit, sandbox
from ..tenancy import live, patients, settings
from ._handlers import _limit
from .org_routes import org_admin, org_console
from .patient_routes import _ask

router = APIRouter(prefix="/v1/org/reports")


PATIENTS = {"U1001": "Ananya", "U1002": "Rahul", "U1003": "Fatima"}  # the synthetic demo families
INDIA = ZoneInfo("Asia/Kolkata")
SAMPLE = "SAMPLE"


def report_number(org_name: str) -> str:
    """For example CH-20261225-7F3A2C1B. It is stored with the access record, so a printed report can be traced."""
    initials = "".join(word[0] for word in re.findall(r"[A-Za-z]+", org_name))[:3].upper() or "R"
    return f"{initials}-{datetime.now(INDIA):%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"


class BuildIn(BaseModel):
    patient: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9-]+$")
    template: Template | None = None  # a choice that is not saved yet, for the preview


async def _patient(req: Request, p: Principal, patient: str, number: str) -> tuple[str, str, str]:
    """The record to read, the name to print and the id in the record system. The request names a patient of this organisation only."""
    sql = req.app.state.agent.deps.sql
    if live.is_live(p.org):
        found = await patients.by_id(sql, p.org, patient)
        if found is None:
            raise HTTPException(404, "No such patient.")
        # Written before anything is read: if the audit cannot be stored, there is no report.
        await sql.execute("domain", access_audit.INSERT, access_audit.event(
            actor=p.sub, subject=found.patient_id, action="report.open", scope="report", outcome="allowed", reason=f"{p.role} {number}"))
        return found.patient_id, found.name, found.record_ref
    scope = settings.scope_of(p.sub)
    if scope is None or patient not in PATIENTS:
        raise HTTPException(404, "No such demo patient.")
    account = await sandbox.ensure_sandbox(sql, patient, scope, p.org)
    rows = await sql.fetch("domain", "SELECT name FROM members WHERE account_user_id=? AND relation='self'", (account,))
    return account, rows[0]["name"] if rows else PATIENTS[patient], patient


async def read_identity(req: Request, p: Principal, account: str, record_id: str) -> dict[str, Any]:
    """What tells two people with one name apart. It is read here and not by a tool, so no model sees it."""
    if live.is_live(p.org):
        try:
            person, _ = await _ask(req, p, lambda server: server.patient(record_id))
        except HTTPException:
            return {"id": record_id, "birth_date": "", "sex": "", "read": False}
        return {"id": person["hospital_number"] or record_id, "read": True, **{k: "" if person[k] == NOT_RECORDED else person[k] for k in ("birth_date", "sex")}}
    rows = await req.app.state.agent.deps.sql.fetch(
        "domain", "SELECT dob FROM members WHERE account_user_id=? AND relation='self'", (account,))
    return {"id": record_id, "birth_date": rows[0]["dob"] if rows else "", "sex": "", "read": True}


async def _choices(req: Request, p: Principal) -> list[dict[str, str]]:
    if live.is_live(p.org):
        return [{"id": x.patient_id, "name": x.name} for x in await patients.everyone(req.app.state.agent.deps.sql, p.org)]
    return [{"id": u, "name": n} for u, n in PATIENTS.items()]


@router.get("")
async def get_reports(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    """The report this organisation uses now, and what it can choose."""
    sql = req.app.state.agent.deps.sql
    org = await settings.turn_context(sql, p.sub, p.org)
    assert org is not None  # org_console refuses the default organisation
    kind, saved = org["kind"], await settings.report_template(sql, p.sub, p.org)
    usable = live.LIVE_TOOLS if live.is_live(p.org) else None
    return {
        "title": WORDS["en"][title_for(kind)], "template": chosen(kind, saved, usable), "default": default_for(kind, usable), "customised": saved is not None,
        "sections": [{"id": s.id, "title": WORDS["en"][s.id], "summary": s.summary, "available": any(t in org["tools"] for t in s.tools),
                      "has_source": usable is None or any(t in usable for t in s.tools)}
                     for s in SECTIONS.values()],
        "languages": LANGUAGES, "readers": READERS,
        "patients": await _choices(req, p),
        "locked": ["Patient name and ID", "Report number", "Date", "Sources", "Sign-off line", "Safety note"],
        "letterhead": heads.read(await settings.letterhead(sql, p.sub, p.org)),
    }


@router.post("/template")
async def save_template(body: Template, req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    await _limit(req, p.sub)
    await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"report": body.model_dump(mode="json")})
    return {"template": body, "customised": True}


@router.delete("/template")
async def reset_template(req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    saved = await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"report": None})
    return {"template": default_for(saved["kind"], live.LIVE_TOOLS if saved["live"] else None), "customised": False}


@router.post("/letterhead")
async def save_letterhead(body: Letterhead, req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    """The address, the registration, the person who signs and the logo. Sahay prints them and does not check them."""
    await _limit(req, p.sub)
    await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"letterhead": body.model_dump(exclude_defaults=True) or None})
    return {"letterhead": body}


async def current_template(req: Request, p: Principal, kind: str) -> Template:
    saved = await settings.report_template(req.app.state.agent.deps.sql, p.sub, p.org)
    return chosen(kind, saved, live.LIVE_TOOLS if live.is_live(p.org) else None)


async def make_report(req: Request, p: Principal, *, account: str, name: str, identity: dict[str, Any], template: Template,
                      org: dict[str, Any], number: str) -> dict[str, Any]:
    """Read the records and lay out one report. The caller has checked the patient and written the access record."""
    deps = req.app.state.agent.deps

    async def call(tool: str, args: dict[str, Any]) -> Any:
        return await deps.hub.call(tool, args, user_id=account, thread_id="report", org=org)

    head = await settings.letterhead(deps.sql, p.sub, p.org)
    report = await build_report(call, org=org, title=title_for(org["kind"]), template=template, patient=name, identity=identity, number=number)
    return {**report, "letterhead": heads.read(head), "data": "live" if live.is_live(p.org) else "demo"}


@router.post("/build")
async def build(body: BuildIn, req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    await _limit(req, p.sub)
    org = await settings.turn_context(req.app.state.agent.deps.sql, p.sub, p.org)
    assert org is not None
    number = report_number(org["name"]) if live.is_live(p.org) else SAMPLE  # a demo report is stored nowhere, so it has no number
    account, name, record_id = await _patient(req, p, body.patient, number)
    return await make_report(req, p, account=account, name=name, identity=await read_identity(req, p, account, record_id),
                             template=body.template or await current_template(req, p, org["kind"]), org=org, number=number)
