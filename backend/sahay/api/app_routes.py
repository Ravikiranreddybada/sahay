"""Slack, Gmail and Calendar for the staff of a live client: sign in, ask, and decide on a prepared send."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..auth import Principal
from ..connections import app_assistant, app_sign_in, store
from ..connections.app_assistant import NotReady
from ..connections.app_sign_in import SignInError
from ..connections.apps import APPS
from ..connections.outbound import OutboundError
from ..connections.vault import VaultError
from ..tenancy import schedules
from ._handlers import _limit
from .org_connection_routes import app_redirect
from .people_routes import live_staff

router = APIRouter(prefix="/v1/org/apps")


class AppCodeIn(BaseModel):
    code: str = Field(min_length=4, max_length=2000)
    state: str = Field(min_length=20, max_length=200)


class AppTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=4000)


class AppQuestionIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[AppTurn] = Field(default_factory=list, max_length=10)


class AppScheduleIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    every: Literal["day", "week"]


class AppDecisionIn(BaseModel):
    approve: bool


async def app_staff(req: Request, p: Principal = Depends(live_staff)) -> Principal:
    await _limit(req, p.sub)
    return p


async def _conn(req: Request, p: Principal, connection_id: str) -> store.Connection:
    conn = await store.by_id(req.app.state.agent.deps.sql, p.org, connection_id)
    if conn is None or not conn.enabled or conn.provider not in APPS:
        raise HTTPException(404, "Your organisation has not switched this app on.")
    return conn


@router.get("")
async def my_apps(req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    sql = req.app.state.agent.deps.sql
    mine = await app_sign_in.signed_in(sql, p.org, p.sub)
    return {"ai": await store.active(sql, p.org, "ai") is not None,
            "apps": [{"id": c.connection_id, "provider": c.provider, "name": APPS[c.provider].name, "signed_in": c.connection_id in mine,
                      "may_write": app_sign_in.may_write(c)} for c in await app_assistant.connections(sql, p.org)]}


@router.post("/{connection_id}/sign-in")
async def start_sign_in(req: Request, connection_id: str, p: Principal = Depends(app_staff)) -> dict[str, str]:
    deps, conn = req.app.state.agent.deps, await _conn(req, p, connection_id)
    return {"url": await app_sign_in.start(deps.sql, deps.clients.vault, conn, p.sub, app_redirect(req.app.state.settings))}


@router.delete("/{connection_id}/sign-in")
async def end_sign_in(req: Request, connection_id: str, p: Principal = Depends(app_staff)) -> dict[str, bool]:
    deps = req.app.state.agent.deps
    conn = await store.by_id(deps.sql, p.org, connection_id)
    if conn is None or conn.provider not in APPS:
        raise HTTPException(404, "No such app.")
    await app_sign_in.disconnect(deps.sql, deps.clients.vault, conn, p.sub)
    return {"signed_out": True}


@router.post("/finish")
async def finish_sign_in(req: Request, body: AppCodeIn, p: Principal = Depends(app_staff)) -> dict[str, str]:
    """The app sent the person back with a code. Only the person who started this sign-in can finish it."""
    deps = req.app.state.agent.deps
    try:
        connection_id, sealed = await app_sign_in.claim(deps.sql, p.org, p.sub, body.state)
        conn = await _conn(req, p, connection_id)
        await app_sign_in.finish(deps.sql, deps.clients.vault, conn, p.sub, sealed, body.code, app_redirect(req.app.state.settings))
    except SignInError as exc:
        raise HTTPException(400, str(exc)) from None
    except (OutboundError, VaultError):
        raise HTTPException(503, "The app did not answer. Start the sign-in again.") from None
    return {"name": APPS[conn.provider].name}


@router.post("/ask")
async def ask_apps(req: Request, body: AppQuestionIn, p: Principal = Depends(app_staff)) -> dict[str, Any]:
    try:
        return await app_assistant.ask(req.app.state.agent.deps, p.org, p.sub, body.message, [t.model_dump() for t in body.history])
    except NotReady as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/actions/{action_id}")
async def decide_action(req: Request, action_id: str, body: AppDecisionIn, p: Principal = Depends(app_staff)) -> dict[str, str]:
    try:
        return await app_assistant.decide(req.app.state.agent.deps, p.org, p.sub, action_id, body.approve)
    except NotReady as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/schedules")
async def my_questions(req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    """The person's own questions and the last answer of each. Nobody else can read them."""
    deps = req.app.state.agent.deps
    vault = deps.clients.vault

    def opened(s: schedules.Schedule) -> dict[str, Any]:
        try:
            question = vault.open(p.org, s.schedule_id, s.question)
            answer = vault.open(p.org, f"{s.schedule_id}:answer", s.answer) if s.answer else ""
        except VaultError:
            question, answer = "This question can no longer be read. Delete it and make it again.", ""
        return {"id": s.schedule_id, "every": s.every, "question": question, "answer": answer, "ran_at": s.ran_at}

    return {"schedules": [opened(s) for s in await schedules.mine(deps.sql, p.org, p.sub, "question")]}


@router.post("/schedules", status_code=201)
async def add_question(req: Request, body: AppScheduleIn, p: Principal = Depends(app_staff)) -> dict[str, str]:
    deps = req.app.state.agent.deps
    try:
        return {"id": await schedules.add(deps.sql, deps.clients.vault, org_id=p.org, sub=p.sub, kind="question", every=body.every, question=body.question)}
    except schedules.TooMany:
        raise HTTPException(409, f"You can have {schedules.MAX_FOR_ONE} questions. Delete one first.") from None


@router.delete("/schedules/{schedule_id}")
async def remove_question(req: Request, schedule_id: str, p: Principal = Depends(app_staff)) -> dict[str, bool]:
    if not await schedules.remove(req.app.state.agent.deps.sql, p.org, p.sub, schedule_id):
        raise HTTPException(404, "No such question.")
    return {"deleted": True}
