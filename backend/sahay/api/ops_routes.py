"""Traces, safety rules, hand-offs, knowledge base and eval reports."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Query, Request
from fastapi.responses import Response

from .. import auth
from ..auth import Principal
from ..config import Settings
from ..obs.cost import conversation_cost
from ..obs.otel import to_otlp
from ..obs.tracing import trace_call
from ..safety.injection import rules_catalog
from ..store import sandbox
from ..store.sql import store_call
from ..tenancy.catalog import DEFAULT_ORG, ORGS
from ..tenancy.settings import scope_key
from ._handlers import DEMO_PERSONAS, ReplyIn, ResolveIn, _agent, app


def _page_size(limit: int) -> int:
    return max(1, min(limit, 200))


def _next_page(response: Response, cursor: str | None) -> None:
    """The list stays a plain array; the cursor for the next page travels in a header."""
    if cursor:
        response.headers["X-Next-Cursor"] = cursor


def _visible_to_viewer(p: Principal) -> list[str]:
    """The accounts a read-only demo visitor may see: their own copies of the demo families."""
    visitor = p.sub.removeprefix("viewer-")
    return [sandbox.sandbox_id(persona, visitor) for persona in sorted(DEMO_PERSONAS)]


def _traced_accounts(p: Principal) -> list[str]:
    """The same visitor's chats, also the ones on /demo: one copy of each demo person for each demo organisation."""
    visitor = p.sub.removeprefix("viewer-")
    if p.org != DEFAULT_ORG:
        return _visible_to_viewer(p)  # the console of one organisation stays with that organisation
    scopes = [visitor, *(scope_key(visitor, org) for org in ORGS)]
    return [sandbox.sandbox_id(persona, scope) for scope in scopes for persona in sorted(DEMO_PERSONAS)]


@app.get("/v1/traces")
async def list_traces(req: Request, response: Response, limit: int = 50, before: str | None = None,
                      user_id: str | None = None, p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    traces, size = _agent(req).deps.traces, _page_size(limit)
    if p.role == "viewer":
        pages = await asyncio.gather(*(trace_call(traces.list, size, user_id=account) for account in _traced_accounts(p)))
        own = [row for page in pages for row in page]
        return sorted(own, key=lambda row: row["started_at"], reverse=True)[:size]
    rows = await trace_call(traces.list, size, before=before, user_id=user_id)
    _next_page(response, traces.cursor(rows[-1]) if len(rows) == size else None)
    return rows


@app.get("/v1/traces/{trace_id}")
async def get_trace(trace_id: str, req: Request) -> dict[str, Any]:
    # ops see every trace; a member may open the trace of their own turn (the chat side panel)
    s: Settings = req.app.state.settings
    tok = auth._bearer(req)
    if tok:
        principal = await asyncio.to_thread(auth.verify_principal, s, tok)
        await auth.check_session(getattr(req.app.state, "redis", None), principal,
                                 getattr(_agent(req).deps, "sql", None))  # signed-out tokens stay out
    else:
        principal = await auth.ops_view(req)  # ops key, or 401
    t = await trace_call(_agent(req).deps.traces.get, trace_id)
    if not t or (principal.role == "member" and t["user_id"] != principal.sub) or (
            principal.role == "viewer" and t["user_id"] not in _traced_accounts(principal)):
        raise HTTPException(404, "trace not found")
    return t


@app.get("/v1/traces/{trace_id}/otlp")
async def get_trace_otlp(trace_id: str, req: Request) -> dict[str, Any]:
    """The trace as OTLP/JSON (GenAI semantic conventions, privacy allow-list): POST it to any collector."""
    t = await get_trace(trace_id, req)
    mode = _agent(req).deps.router.mode
    return to_otlp(t, service_version=app.version, provider="sahay.offline" if mode == "offline" else mode)


@app.get("/v1/traces/{trace_id}/cost")
async def get_trace_cost(trace_id: str, req: Request) -> dict[str, Any]:
    return conversation_cost(await get_trace(trace_id, req))


@app.get("/v1/safety/rules", dependencies=[Depends(auth.ops_view)])
async def safety_rules() -> dict[str, Any]:
    return rules_catalog()


@app.get("/v1/handoffs")
async def handoffs(req: Request, response: Response, limit: int = 50, before: str | None = None,
                   p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    if p.role == "viewer":
        rows, _ = await store_call(_agent(req).deps.handoffs.page, _page_size(200))
        own = set(_visible_to_viewer(p))
        return [row for row in rows if row["user_id"] in own][:_page_size(limit)]
    rows, cursor = await store_call(_agent(req).deps.handoffs.page, _page_size(limit), before=before)
    _next_page(response, cursor)
    return rows


@app.post("/v1/handoffs/{ticket_id}/resolve", dependencies=[Depends(auth.ops)])
async def resolve_handoff(ticket_id: str, body: ResolveIn, req: Request) -> dict[str, Any]:
    if not await trace_call(_agent(req).deps.handoffs.resolve, ticket_id, body.note):
        raise HTTPException(404, "No open ticket with that id.")
    return {"ticket_id": ticket_id, "status": "resolved"}


@app.post("/v1/handoffs/{ticket_id}/reply", dependencies=[Depends(auth.ops)])
async def reply_handoff(ticket_id: str, body: ReplyIn, req: Request) -> dict[str, Any]:
    if not await trace_call(_agent(req).deps.handoffs.reply, ticket_id, body.message, body.close):
        raise HTTPException(404, "No open ticket with that id.")
    return {"ticket_id": ticket_id, "status": "resolved" if body.close else "open"}


@app.get("/v1/me/handoffs")
async def my_handoffs(req: Request, p: Principal = Depends(auth.member)) -> list[dict[str, Any]]:
    """The member's own requests: status and replies only, never the packet or the internal note."""
    rows = await store_call(_agent(req).deps.handoffs.for_user, p.sub)
    return [{"ticket_id": r["ticket_id"], "status": r["status"], "urgent": r["reason"].startswith("emergency:"),
             "created_at": r["created_at"], "replies": r["packet"].get("replies", [])} for r in rows]


@app.get("/v1/kb", dependencies=[Depends(auth.ops_view)])
async def kb(req: Request) -> dict[str, Any]:
    deps = _agent(req).deps
    docs: dict[str, dict[str, Any]] = {}
    for c in deps.index.chunks:
        d = docs.setdefault(c.doc_id, {"doc_id": c.doc_id, "title": c.title, "version": c.doc_version, "review_by": c.review_by,
                                       "effective_date": c.effective_date, "stale": c.is_stale(), "chunks": 0, "sections": [], "passages": []})
        d["chunks"] += 1
        d["sections"].append(c.heading_path)
        d["passages"].append({"id": c.id, "section": c.heading_path, "text": c.text})
    files = sorted(p.name for p in deps.settings.kb_dir.glob("*.md"))
    return {"kb_version": deps.kb_version, "embedder": deps.index.embedder.id, "files": files, "indexed_docs": list(docs.values()),
            "scheduled": deps.index.scheduled}


@app.post("/v1/kb/reindex", dependencies=[Depends(auth.ops)])
async def kb_reindex(req: Request) -> dict[str, Any]:
    deps = _agent(req).deps
    out = await asyncio.to_thread(deps.index.load_dir, deps.settings.kb_dir)
    return {**out, "kb_version": deps.kb_version}


@app.get("/v1/evals/latest", dependencies=[Depends(auth.ops_view)])
async def evals_latest(set: str = Query("golden", pattern="^(golden|heldout)$")) -> dict[str, Any]:  # noqa: A002
    eval_dir = Path(__file__).resolve().parents[2] / "evals"
    published = eval_dir / "published" / f"{set}.json"
    snapshot = json.loads(published.read_text()) if published.is_file() else None
    for p in sorted((eval_dir / "reports").glob("*.json"), reverse=True):
        rep = json.loads(p.read_text())
        if rep.get("set", "golden") == set and rep["metrics"]["cases"] > 10:  # skip --only debug runs
            if snapshot is None or rep["timestamp"] > snapshot["timestamp"]:
                return rep
            break
    if snapshot is not None:
        return snapshot
    raise HTTPException(404, "This evaluation report is unavailable.")


# ------------------------------------------------------------------------------- channels
