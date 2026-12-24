"""The organisation behind a session: profile, settings, doctors, knowledge, work queue and analytics.

The organisation always comes from the signed token. No route here accepts an organisation id for
a tenant's data; the public catalogue is the only list of them.
"""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from .. import auth
from ..auth import Principal
from ..obs.tracing import trace_call
from ..store import sandbox
from ..tenancy import analytics, knowledge, live, people, settings
from ..tenancy.catalog import ACCENTS, AGENTS, DEFAULT_ORG, ORGS, org_slots
from ._handlers import DEMO_PERSONAS, _limit

router = APIRouter(prefix="/v1")


class SettingsIn(BaseModel):
    accent: Literal["teal", "blue", "clay", "plum", "slate", "olive", "brick", "forest"] | None = None
    greeting: str | None = Field(None, min_length=3, max_length=settings.MAX_GREETING)
    agents: list[Annotated[str, Field(max_length=20)]] | None = Field(None, max_length=len(AGENTS))

    @field_validator("greeting")
    @classmethod
    def _one_line(cls, value: str | None) -> str | None:
        return " ".join(value.split()) if value else value

    @field_validator("agents")
    @classmethod
    def _known(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if unknown := set(value) - set(AGENTS):
            raise ValueError(f"unknown agent: {', '.join(sorted(unknown))}")
        return [a for a in AGENTS if a in value and not AGENTS[a].locked]


async def org_session(req: Request) -> Principal:
    """Any signed session that belongs to an organisation: a member or the console viewer."""
    token = auth._bearer(req)
    if not token:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    p = await asyncio.to_thread(auth.verify_principal, req.app.state.settings, token)
    await auth.check_session(getattr(req.app.state, "redis", None), p, req.app.state.agent.deps.sql)
    p = await people.place(req.app.state.settings, req.app.state.agent.deps.sql, p)
    if p.org == DEFAULT_ORG:
        raise HTTPException(404, "This session has no organisation.")
    return p


async def org_console(p: Principal = Depends(org_session)) -> Principal:
    """The console: a demo viewer, or any staff member of a live client."""
    if p.role not in {"viewer", "ops", *people.STAFF}:
        raise HTTPException(403, "This page is for the organisation's console.")
    return p


async def org_admin(p: Principal = Depends(org_console)) -> Principal:
    """Settings and templates. A demo viewer changes only their own copy."""
    if p.role == "staff":
        raise HTTPException(403, "Ask an owner or an admin of your organisation to change this.")
    return p


async def org_accounts(req: Request, p: Principal) -> list[str]:
    """The patient accounts behind this console: the demo copies, or the client's own patients."""
    if not live.is_live(p.org):
        return _accounts(p)
    return [person.sub for person in await people.everyone(req.app.state.agent.deps.sql, p.org) if person.role == "patient"]


def _accounts(p: Principal) -> list[str]:
    """The demo patients of this visitor in this organisation."""
    scope = settings.scope_of(p.sub) or ""
    return [sandbox.sandbox_id(persona, scope) for persona in sorted(DEMO_PERSONAS)]


@router.get("/orgs")
async def list_orgs() -> dict[str, Any]:
    """The fictional organisations of the public demo."""
    return {"organisations": [settings.public_profile(o) for o in ORGS], "accents": ACCENTS, "fictional": True}


@router.get("/org")
async def get_org(req: Request, p: Principal = Depends(org_session)) -> dict[str, Any]:
    org = await settings.load(req.app.state.agent.deps.sql, p.sub, p.org)
    # Inside the engine a patient is a "member"; the web opens the patient's page for the name in the invitation.
    return {**org, "role": "patient" if org.get("live") and p.role == "member" else p.role}


@router.post("/org/settings")
async def save_settings(body: SettingsIn, req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    """Change the look, the greeting and the running agents, for this visitor's copy only."""
    await _limit(req, p.sub)
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(422, "Nothing to change.")
    return await settings.save(req.app.state.agent.deps.sql, p.sub, p.org, changes)


@router.delete("/org/settings")
async def reset_settings(req: Request, p: Principal = Depends(org_admin)) -> dict[str, Any]:
    sql = req.app.state.agent.deps.sql
    await settings.reset(sql, p.sub, p.org)
    return await settings.load(sql, p.sub, p.org)


@router.get("/org/doctors")
async def list_doctors(req: Request, p: Principal = Depends(org_session)) -> dict[str, Any]:
    org = await settings.organisation(req.app.state.agent.deps.sql, p.org)
    slots = org_slots(org)
    return {"doctors": [{"name": d.name, "specialty": d.specialty, "fee": d.fee,
                         "slots": [{k: s[k] for k in ("slot_id", "time", "mode")} for s in slots if s["doctor"] == d.name]}
                        for d in org.doctors]}


@router.get("/org/knowledge")
async def list_knowledge(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    deps = req.app.state.agent.deps
    if live.is_live(p.org):
        saved = [d for d in await deps.documents.everything(p.org) if d["status"] == "approved"]
        today = date.today().isoformat()
        return {"version": str(len(saved)), "chunks": len(saved), "documents": [
            {"doc_id": d["doc_id"], "title": d["title"], "version": str(d["version"]), "review_by": d["review_by"], "stale": d["review_by"] < today,
             "shared": False, "sections": [{"id": d["doc_id"], "heading": d["title"], "text": d["body"]}]} for d in saved]}
    index = deps.index_for(p.org)
    return {"documents": knowledge.documents(index), "version": index.kb_version, "chunks": len(index.chunks)}


@router.get("/org/knowledge/search")
async def search_knowledge(req: Request, q: str = Query(min_length=2, max_length=200),
                           p: Principal = Depends(org_console)) -> dict[str, Any]:
    """What the retriever returns for a question, with the rank from each side of the hybrid search."""
    hits = await req.app.state.agent.deps.search(p.org, q, top_k=5)
    return {"hits": [{"id": h.chunk.id, "title": h.chunk.title, "heading": h.chunk.heading_path, "text": h.chunk.text,
                      "score": h.score, "keyword_rank": h.bm25_rank, "vector_rank": h.dense_rank} for h in hits]}


@router.get("/org/queue")
async def work_queue(req: Request, p: Principal = Depends(org_console)) -> dict[str, Any]:
    """Refill and care requests that wait for a person. Nobody staffs the demo."""
    deps, accounts = req.app.state.agent.deps, await org_accounts(req, p)
    if not accounts:
        return {"refills": [], "care_requests": []}
    marks = ",".join("?" for _ in accounts)
    refills = await deps.sql.fetch(
        "domain", f"SELECT request_id, user_id, medicine, status, created_at FROM refill_requests WHERE user_id IN ({marks}) "
        "ORDER BY created_at DESC LIMIT 50", accounts)
    tickets = [t for account in accounts for t in await trace_call(deps.handoffs.for_user, account, 20)]
    names = {x.sub: x.name for x in await people.everyone(deps.sql, p.org)} if live.is_live(p.org) else {}
    return {"refills": [{**{k: r[k] for k in ("request_id", "medicine", "status", "created_at")},
                         **({"patient": names[r["user_id"]]} if r["user_id"] in names else {})} for r in refills], "care_requests": [
        {"ticket_id": t["ticket_id"], "priority": t["priority"], "reason": t["reason"], "status": t["status"], "created_at": t["created_at"]}
        for t in sorted(tickets, key=lambda t: t["created_at"], reverse=True)]}


@router.get("/org/analytics")
async def get_analytics(req: Request, days: Annotated[int, Query(ge=1, le=30)] = 7,
                        source: Literal["live", "sample"] = "live", p: Principal = Depends(org_console)) -> dict[str, Any]:
    if source == "sample" and not live.is_live(p.org):
        return analytics.sample(p.org, days)
    return await analytics.live(req.app.state.agent.deps, await org_accounts(req, p), days)
