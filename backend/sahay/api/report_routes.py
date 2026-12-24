"""Reports of an organisation: its template, and one report for one patient."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth import Principal
from ..reports.build import build_report
from ..reports.sections import SECTIONS
from ..reports.template import Template, chosen, default_for, title_for
from ..reports.words import LANGUAGES, READERS, WORDS
from ..store import sandbox
from ..tenancy import settings
from ..tenancy.catalog import ORGS
from ._handlers import _limit
from .org_routes import org_console

router = APIRouter(prefix="/v1/org/reports")


PATIENTS = {"U1001": "Ananya", "U1002": "Rahul", "U1003": "Fatima"}  # the synthetic demo families


class BuildIn(BaseModel):
    patient: Literal["U1001", "U1002", "U1003"]
    template: Template | None = None  # a choice that is not saved yet, for the preview


async def _account(req: Request, p: Principal, patient: str) -> str:
    """The visitor's own copy of a demo patient. The request names a demo family, never an account."""
    scope = settings.scope_of(p.sub)
    if scope is None:
        raise HTTPException(404, "This session has no demo patients.")
    return await sandbox.ensure_sandbox(req.app.state.agent.deps.sql, patient, scope, p.org)


@router.get("")
async def get_reports(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    """The report this organisation uses now, and what it can choose."""
    sql, kind = req.app.state.agent.deps.sql, ORGS[p.org].kind
    org = await settings.turn_context(sql, p.sub, p.org)
    assert org is not None  # org_console refuses the default organisation
    saved = await settings.report_template(sql, p.sub)
    return {
        "title": WORDS["en"][title_for(kind)], "template": chosen(kind, saved), "default": default_for(kind), "customised": saved is not None,
        "sections": [{"id": s.id, "title": WORDS["en"][s.id], "summary": s.summary, "available": any(t in org["tools"] for t in s.tools)}
                     for s in SECTIONS.values()],
        "languages": LANGUAGES, "readers": READERS,
        "patients": [{"id": u, "name": n} for u, n in PATIENTS.items()],
        "locked": ["Patient name", "Date", "Sources", "Safety note"],
    }


@router.post("/template")
async def save_template(body: Template, req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    await _limit(req, p.sub)
    await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"report": body.model_dump(mode="json")})
    return {"template": body, "customised": True}


@router.delete("/template")
async def reset_template(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, {"report": None})
    return {"template": default_for(ORGS[p.org].kind), "customised": False}


@router.post("/build")
async def build(body: BuildIn, req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    await _limit(req, p.sub)
    deps, kind = req.app.state.agent.deps, ORGS[p.org].kind
    org = await settings.turn_context(deps.sql, p.sub, p.org)
    assert org is not None
    account = await _account(req, p, body.patient)
    template = body.template or chosen(kind, await settings.report_template(deps.sql, p.sub))

    async def call(tool: str, args: dict[str, Any]) -> Any:
        return await deps.hub.call(tool, args, user_id=account, thread_id="report", org=org)

    report = await build_report(call, org=org, title=title_for(kind), template=template, patient=PATIENTS[body.patient])
    return {**report, "data": "demo"}
