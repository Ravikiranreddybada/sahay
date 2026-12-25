"""Reports about the organisation's own work: make one, read the history, download the numbers, and send it on a schedule."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from ..auth import Principal
from ..reports import organisation
from ..tenancy import analytics, live, schedules
from ..tenancy.catalog import ORGS
from ..tenancy.clock import last_complete
from ._handlers import _limit
from .org_routes import org_admin, org_console
from .people_routes import live_admin

router = APIRouter(prefix="/v1/org/work-reports")
SAMPLE = "sample"


class WorkReportIn(BaseModel):
    every: Literal["week", "month"]


class ReportScheduleIn(BaseModel):
    every: Literal["week", "month"]
    who: Literal["me", "managers"] = "me"


def _public(s: schedules.Schedule) -> dict[str, Any]:
    return {"id": s.schedule_id, "every": s.every, "who": s.who, "ran_at": s.ran_at}


def _sample(org_id: str) -> dict[str, Any]:
    """The demo shows the layout with made-up numbers, and says so."""
    period = last_complete("week")
    return organisation.layout(
        name=ORGS[org_id].name, every="week", period=period, sample=True, turns=analytics.sample_turns(org_id, period),
        before=analytics.sample_turns(org_id, period.before("week")), notes=["These are sample numbers. No real person is counted."],
        work={"refills_asked": 12, "refills_waiting_now": 3, "patients_with_access": 140, "documents_approved": 9})


@router.get("")
async def list_work_reports(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    deps = req.app.state.agent.deps
    if not live.is_live(p.org):
        s = _sample(p.org)
        return {"reports": [{"report_id": SAMPLE, "every": "week", "first_day": s["first_day"], "last_day": s["last_day"], "created_at": None}],
                "schedules": [], "email_ready": False}
    mine = await schedules.mine(deps.sql, p.org, p.sub, "report")
    return {"reports": await organisation.history(deps.sql, p.org), "schedules": [_public(s) for s in mine],
            "email_ready": req.app.state.channels.email.ready}


@router.post("", status_code=201)
async def make_work_report(req: Request, body: WorkReportIn, p: Principal = Depends(live_admin)) -> dict[str, str]:
    """For the last whole week or month. The same period again replaces the report."""
    await _limit(req, p.sub)
    deps = req.app.state.agent.deps
    org = await live.get(deps.sql, p.org)
    assert org is not None  # the session belongs to it
    made = await organisation.build(deps, p.org, org.name, body.every, last_complete(body.every), req.app.state.settings.retention_traces_days)
    return {"report_id": await organisation.save(deps.sql, p.org, p.sub, made)}


async def _one(req: Request, p: Principal, report_id: str) -> dict[str, Any]:
    if not live.is_live(p.org):
        if report_id == SAMPLE:
            return _sample(p.org)
        raise HTTPException(404, "No such report.")
    report = await organisation.by_id(req.app.state.agent.deps.sql, p.org, report_id)
    if report is None:
        raise HTTPException(404, "No such report.")
    return report


@router.post("/schedules", status_code=201)
async def schedule_work_report(req: Request, body: ReportScheduleIn, p: Principal = Depends(live_admin)) -> dict[str, str]:
    await _limit(req, p.sub)
    if not req.app.state.channels.email.ready:
        raise HTTPException(409, "This server cannot send e-mail yet, so a schedule would reach nobody.")
    deps = req.app.state.agent.deps
    try:
        return {"id": await schedules.add(deps.sql, deps.clients.vault, org_id=p.org, sub=p.sub, kind="report", every=body.every, who=body.who)}
    except schedules.TooMany:
        raise HTTPException(409, f"You can have {schedules.MAX_FOR_ONE} schedules. Delete one first.") from None


@router.delete("/schedules/{schedule_id}")
async def stop_work_report(req: Request, schedule_id: str, p: Principal = Depends(org_admin)) -> dict[str, bool]:
    if not await schedules.remove(req.app.state.agent.deps.sql, p.org, p.sub, schedule_id):
        raise HTTPException(404, "No such schedule.")
    return {"deleted": True}


@router.get("/{report_id}")
async def read_work_report(req: Request, report_id: str, p: Principal = Depends(org_console)) -> dict[str, Any]:
    return await _one(req, p, report_id)


@router.get("/{report_id}/csv")
async def download_work_report(req: Request, report_id: str, p: Principal = Depends(org_console)) -> Response:
    report = await _one(req, p, report_id)
    name = f"sahay-report-{report['first_day']}-to-{report['last_day']}.csv"
    return Response(organisation.to_csv(report), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
