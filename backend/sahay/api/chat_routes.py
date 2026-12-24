"""Chat, threads and feedback."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import auth
from ..agent.runner import Agent
from ..auth import Principal
from ..obs.logging import set_context, user_hash
from ..obs.tracing import trace_call
from ..safety.pii import redact
from ..tenancy.live import is_live
from ._handlers import ChatIn, ConfirmIn, FeedbackIn, _agent, _ensure_accepting, _limit, _sse, _sse_replay, app
from .ops_routes import _visible_to_viewer


@app.post("/v1/chat")
async def chat(body: ChatIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    _ensure_accepting(req)
    await _limit(req, p.sub)
    set_context(thread_id=body.thread_id or "", user_hash=user_hash(p.sub))
    return await _agent(req).run_turn(user_id=p.sub, thread_id=body.thread_id or f"t-{uuid.uuid4().hex[:10]}",
                                      message=body.message, org_id=p.org)


@app.post("/v1/chat/stream")
async def chat_stream(body: ChatIn, req: Request, p: Principal = Depends(auth.member)) -> StreamingResponse:
    _ensure_accepting(req)
    await _limit(req, p.sub)
    thread_id = body.thread_id or f"t-{uuid.uuid4().hex[:10]}"
    set_context(thread_id=thread_id, user_hash=user_hash(p.sub))

    async def gen() -> AsyncIterator[bytes]:
        async for chunk in _sse_replay.stream(
            _agent(req).thread_key(p.sub, thread_id),
            lambda: _agent(req).stream_turn(user_id=p.sub, thread_id=thread_id, message=body.message, org_id=p.org),
            last_event_id=req.headers.get("last-event-id"),
        ):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _pending_agent(
    body: ConfirmIn,
    req: Request,
    p: Principal = Depends(auth.member),
) -> Agent:
    agent = _agent(req)
    if not await agent.has_pending(p.sub, body.thread_id):
        raise HTTPException(409, "Nothing is waiting for confirmation on this thread.")
    return agent


@app.post("/v1/chat/confirm")
async def chat_confirm(
    body: ConfirmIn,
    p: Principal = Depends(auth.member),
    agent: Agent = Depends(_pending_agent),
) -> dict[str, Any]:
    return await agent.run_turn(user_id=p.sub, thread_id=body.thread_id, resume={"approved": body.approved}, org_id=p.org)


@app.post("/v1/chat/confirm/stream")
async def chat_confirm_stream(
    body: ConfirmIn,
    p: Principal = Depends(auth.member),
    agent: Agent = Depends(_pending_agent),
) -> StreamingResponse:
    async def gen() -> AsyncIterator[bytes]:
        async for ev in agent.stream_turn(user_id=p.sub, thread_id=body.thread_id, resume={"approved": body.approved}, org_id=p.org):
            yield _sse(ev)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/v1/chat/sources")
async def chat_source(req: Request, passage_id: Annotated[str, Query(alias="id", max_length=200, pattern=r"^[A-Za-z0-9_-]+#[A-Za-z0-9_-]+$")],
                      p: Principal = Depends(auth.member)) -> dict[str, Any]:
    """The text behind a citation. The session chooses the organisation, so a caller cannot read another one's documents."""
    await _limit(req, p.sub)
    deps = _agent(req).deps
    if is_live(p.org):
        found = await deps.documents.passage(p.org, passage_id)
    else:
        found = next((c for c in deps.index_for(p.org).chunks if c.id == passage_id), None)
    if found is None:
        raise HTTPException(404, "This passage is no longer available.")
    return {**found.to_evidence(), "review_by": found.review_by}


@app.get("/v1/threads/{thread_id}")
async def get_thread(thread_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    return await _agent(req).thread(p.sub, thread_id)


@app.post("/v1/feedback")
async def feedback(body: FeedbackIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, str]:
    traces = _agent(req).deps.traces
    if await trace_call(traces.owner, body.trace_id) != p.sub:
        raise HTTPException(404, "trace not found")
    await trace_call(traces.add_feedback, body.trace_id, body.rating, body.comment)
    _agent(req).event_exporter.emit({"type": "feedback", "user_id": p.sub, "rating": body.rating})
    return {"status": "ok"}


@app.get("/v1/feedback/review")
async def feedback_queue(req: Request, p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    """Thumbs-down turns waiting for a decision. A demo viewer sees only their own."""
    mine = _visible_to_viewer(p) if p.role == "viewer" else None
    rows = await trace_call(_agent(req).deps.traces.unreviewed, 50, user_ids=mine)
    return [{"trace_id": r["trace_id"], "message": r["body"]["query"], "intent": r["body"]["meta"].get("intent"),
             "answer": r["body"]["meta"].get("answer", ""), "comment": redact(r["comment"] or "").text,
             "tools": [s["name"] for s in r["body"]["spans"] if s["kind"] == "tool"]} for r in rows]


class FeedbackDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    message: str = Field("", max_length=1000)
    persona: Literal["U1001", "U1002", "U1003"] = "U1001"  # eval cases run on seed data only
    intent: str = Field("", max_length=40, pattern=r"^[a-z_]*$")
    must_contain: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=5)
    must_not_contain: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=5)


@app.post("/v1/feedback/review/{trace_id}")
async def feedback_decide(trace_id: str, body: FeedbackDecision, req: Request, p: Principal = Depends(auth.ops)) -> dict[str, Any]:
    traces = _agent(req).deps.traces
    if not await trace_call(traces.get, trace_id):
        raise HTTPException(404, "trace not found")
    case = None
    if body.decision == "approved":
        expect: dict[str, Any] = {k: v for k, v in (("intent", body.intent), ("must_contain", body.must_contain),
                                                    ("must_not_contain", body.must_not_contain)) if v}
        message = redact(body.message.strip()).text
        if not message or not expect:
            raise HTTPException(422, "An eval case needs the message and at least one expectation.")
        case = {"id": f"feedback-{trace_id[:12]}", "user": body.persona, "turns": [message], "expect": expect}
    await trace_call(traces.decide_feedback, trace_id, body.decision, case)
    return {"decision": body.decision, "case": case}


@app.get("/v1/feedback/cases")
async def feedback_cases(req: Request, p: Principal = Depends(auth.ops)) -> list[dict[str, Any]]:
    """Approved cases, for `python -m evals.feedback_drafts --pull` to add to the gate."""
    return await trace_call(_agent(req).deps.traces.eval_cases)


# ------------------------------------------------------------- outside MCP clients (read-only)
