"""Routes for medicine reminders. Every route first reads the person's medicine list through the same
tool as the chat, so a relative whose consent has ended can be neither read nor scheduled."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints

from .. import auth
from ..auth import Principal
from ..health import med_reminders

router = APIRouter(prefix="/v1/me/med-reminders")

Clock = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Member = Annotated[str, StringConstraints(max_length=40, pattern=r"^[A-Za-z][A-Za-z .'-]*$")]


class ReminderIn(BaseModel):
    member: Member = "self"
    medicine: str = Field(min_length=1, max_length=120)
    times: list[Clock] = Field(min_length=1, max_length=6)
    refill_on: date | None = None
    confirm: Literal[True]  # nothing is scheduled without the person's yes


class DoseIn(BaseModel):
    time: Clock
    status: Literal["taken", "skipped"]


async def _current(req: Request, user_id: str, member: str) -> set[str]:
    result = await req.app.state.agent.deps.hub.call(
        "get_medication_list", {} if member == "self" else {"member": member}, user_id=user_id, thread_id="ui-health")
    if result.result is None:
        raise HTTPException(403, result.error or "These records are not open to you.")
    return {m["name"] for m in result.result["medications"]}


@router.get("")
async def list_reminders(req: Request, member: Annotated[Member, Query()] = "self",
                         p: Principal = Depends(auth.member)) -> dict[str, Any]:
    current = await _current(req, p.sub, member)
    return {"reminders": await med_reminders.for_member(req.app.state.agent.deps.sql, p.sub, member, current)}


@router.post("")
async def set_reminder(req: Request, body: ReminderIn, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    if body.medicine not in await _current(req, p.sub, body.member):
        raise HTTPException(404, "That medicine is not on the current list.")
    today = med_reminders.now().date()
    if body.refill_on and not today <= body.refill_on <= today + timedelta(days=366):
        raise HTTPException(422, "Choose a refill date within the next year.")
    return {"id": await med_reminders.create(req.app.state.agent.deps.sql, p.sub, body.member, body.medicine,
                                             body.times, body.refill_on)}


@router.post("/{schedule_id}/doses")
async def log_dose(req: Request, schedule_id: str, body: DoseIn, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    sql = req.app.state.agent.deps.sql
    row = await med_reminders.get(sql, p.sub, schedule_id)
    if not row or body.time not in row["times"]:
        raise HTTPException(404, "No such reminder.")
    await _current(req, p.sub, row["member"])  # consent may have ended since it was set
    await med_reminders.log_dose(sql, p.sub, schedule_id, body.time, body.status)
    return {"logged": body.status}


@router.delete("/{schedule_id}")
async def delete_reminder(req: Request, schedule_id: str, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    if not await med_reminders.delete(req.app.state.agent.deps.sql, p.sub, schedule_id):
        raise HTTPException(404, "No such reminder.")
    return {"deleted": True}
