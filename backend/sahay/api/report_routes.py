"""Reports of an organisation: its template, and one report for one patient."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..auth import Principal
from ..reports.build import build_report
from ..reports.sections import SECTIONS
from ..reports.template import Template, chosen, default_for, title_for
from ..reports.words import LANGUAGES, READERS, WORDS
from ..store import access_audit, sandbox
from ..tenancy import live, patients, settings
from ._handlers import _limit
from .org_routes import org_admin, org_console

router = APIRouter(prefix="/v1/org/reports")


PATIENTS = {"U1001": "Ananya", "U1002": "Rahul", "U1003": "Fatima"}  # the synthetic demo families


class BuildIn(BaseModel):
    patient: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9-]+$")
    template: Template | None = None  # a choice that is not saved yet, for the preview


async def _patient(req: Request, p: Principal, patient: str) -> tuple[str, str]:
    """The record to read, and the name to print. The request names a patient of this organisation only."""
    sql = req.app.state.agent.deps.sql
    if live.is_live(p.org):
        found = await patients.by_id(sql, p.org, patient)
        if found is None:
            raise HTTPException(404, "No such patient.")
        # Written before anything is read: if the audit cannot be stored, there is no report.
        await sql.execute("domain", access_audit.INSERT, access_audit.event(
            actor=p.sub, subject=found.patient_id, action="report.open", scope="report", outcome="allowed", reason=p.role))
        return found.patient_id, found.name
    scope = settings.scope_of(p.sub)
    if scope is None or patient not in PATIENTS:
        raise HTTPException(404, "No such demo patient.")
    return await sandbox.ensure_sandbox(sql, patient, scope, p.org), PATIENTS[patient]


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
    return {
        "title": WORDS["en"][title_for(kind)], "template": chosen(kind, saved), "default": default_for(kind), "customised": saved is not None,
        "sections": [{"id": s.id, "title": WORDS["en"][s.id], "summary": s.summary, "available": any(t in org["tools"] for t in s.tools)}
                     for s in SECTIONS.values()],
        "languages": LANGUAGES, "readers": READERS,
        "patients": await _choices(req, p),
        "locked": ["Patient name", "Date", "Sources", "Safety note"],
    }


@router.post("/template")
async def save_template(body: Template, req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    await _limit(req, p.sub)
    await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"report": body.model_dump(mode="json")})
    return {"template": body, "customised": True}


@router.delete("/template")
async def reset_template(req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    saved = await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"report": None})
    return {"template": default_for(saved["kind"]), "customised": False}


@router.post("/build")
async def build(body: BuildIn, req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    await _limit(req, p.sub)
    deps = req.app.state.agent.deps
    org = await settings.turn_context(deps.sql, p.sub, p.org)
    assert org is not None
    kind = org["kind"]
    account, name = await _patient(req, p, body.patient)
    template = body.template or chosen(kind, await settings.report_template(deps.sql, p.sub, p.org))

    async def call(tool: str, args: dict[str, Any]) -> Any:
        return await deps.hub.call(tool, args, user_id=account, thread_id="report", org=org)

    report = await build_report(call, org=org, title=title_for(kind), template=template, patient=name)
    return {**report, "data": "live" if live.is_live(p.org) else "demo"}
