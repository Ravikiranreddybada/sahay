"""End a turn: a care request, small talk, or the final reply with its trace."""

from __future__ import annotations

import json
import re
from typing import Any

from ...health.catalog import UNKNOWN_ADVICE
from ...llm.offline_llm import (
    NOT_FOUND_TEXT,
)
from ...llm.router import BudgetExceeded
from ...llm.structured import StructuredOutputError, structured
from ...obs import metrics
from ...obs.tracing import current_trace, trace_call
from ...safety.pii import redact
from ...safety.triage import (
    HELPLINES,
    with_helplines,
)
from ...tenancy import routing as org_routing
from ...tenancy.catalog import DEFAULT_ORG
from .. import appointments
from ..deps import Deps, cache_tenant, coverage_gap
from ..routes import GREETING
from ..schemas import SmallTalkOut
from ..state import AgentState
from ..texts import ABSTAIN_TEXT, BUSY_TEXT, DEMO_NO_STAFF, REFUSAL_TEXT


def both_parts(first: dict[str, Any], second: dict[str, Any], question: str) -> dict[str, Any]:
    """The record answer, then the document answer. A part without an answer is named, never dropped."""
    rest = f"I could not find an answer to the other part: “{question}”" if second.get("abstained") else second["answer"]
    return {**second, "answer": f"{first['answer']}\n{rest}", "abstained": bool(first.get("abstained")) and bool(second.get("abstained")),
            "citations": [*dict.fromkeys([*first.get("citations", []), *([] if second.get("abstained") else second.get("citations", []))])]}


async def handoff(deps: Deps, state: AgentState) -> dict[str, Any]:
    s = deps.settings
    ticket = await trace_call(deps.handoffs.create,
        thread_id=state["thread_id"], user_id=state["user_id"], priority="P2", reason="user_requested",
        packet={"last_message": state["query"], "previous_intent": state.get("previous_intent"), "entities": state.get("entities", {}),
                "summary": state.get("summary"), "history": state.get("messages", [])[-8:]},
    )
    metrics.ESCALATIONS.labels("human_requested").inc()
    msg = f"I recorded a care request (ticket {ticket}). Any reply will appear under Care requests in this chat."
    if s.env == "demo":
        msg += DEMO_NO_STAFF["handoff"]
    msg += " " + HELPLINES
    return {"draft": {"answer": msg, "citations": [], "abstained": False, "follow_up": None, "handoff_ticket": ticket},
            "verify": {"ok": True, "problems": [], "deterministic": True}, "route": "finalize"}


async def smalltalk(deps: Deps, state: AgentState) -> dict[str, Any]:
    router, P = deps.router, deps.prompts
    org = state.get("org")
    if state.get("read_only"):
        reply = SmallTalkOut(answer=REFUSAL_TEXT, abstained=True)
    elif org and GREETING.fullmatch(state["query"].strip()):
        reply = SmallTalkOut(answer=org_routing.introduction(org), abstained=False)
    else:
        try:
            reply = await structured(router, SmallTalkOut, tier="fast", system=P["system"] + ("\n\n" + org_routing.persona(org) if org else ""),
                                     hints={"introduction": org_routing.introduction(org)} if org else None,
                                     messages=[{"role": "user", "content": state["query"]}],
                                     task="smalltalk", max_tokens=250)
        except BudgetExceeded:
            reply = SmallTalkOut(answer="I’ve reached today’s AI assistance limit for this account. Please try again tomorrow or contact care support.",
                                 abstained=True)
        except StructuredOutputError:
            reply = SmallTalkOut(answer=ABSTAIN_TEXT, abstained=True)
    return {"draft": {**reply.model_dump(), "citations": [], "follow_up": None},
            "verify": {"ok": True, "problems": []}, "route": "finalize"}


async def finalize(deps: Deps, state: AgentState) -> dict[str, Any]:
    s = deps.settings
    draft = dict(state.get("draft", {}))
    intent = state.get("intent", "")
    cited = set(draft.get("citations", []))
    stale = [e["id"] for e in state.get("evidence", []) if e.get("stale") and e["id"] in cited]
    if first := state.get("first_part"):
        draft = both_parts(first, draft, state.get("open_part") or "")
    text = draft.get("answer", "")
    if stale and not draft.get("abstained") and "confirm the latest" not in text:
        text += " (This policy is due for review — please confirm the latest terms in the app.)"
    # Deterministic: whatever the model wrote, a coverage gap is always stated.
    if coverage_gap(state.get("tool_results", [])) and not re.search(r"ask (your|the) pharmacist", text, re.I):
        text += " " + UNKNOWN_ADVICE
    grounded = bool(state.get("verify", {}).get("ok"))
    trace = current_trace()
    degraded = bool(trace and trace.meta.get("degraded"))
    if degraded and text in {NOT_FOUND_TEXT, ABSTAIN_TEXT}:
        text = BUSY_TEXT
    if intent != "emergency":
        text = with_helplines(text, asked_about=(state.get("triage") or {}).get("asked_about"), unchecked=bool(state.get("urgency_unchecked")))
    # never cache: per-user tool data, suspected injections, or answers from the degraded engine
    if (not state.get("tool_results") and not state.get("saved_notes") and not state.get("cache_hit") and state.get("verify", {}).get("ok")
            and not draft.get("abstained") and not draft.get("private") and not state.get("read_only") and not degraded
            and intent not in {"emergency", "chitchat", "human_agent", "medical_advice"}):
        org_id = (state.get("org") or {}).get("id", DEFAULT_ORG)
        await deps.cache.put(state["search_query"], intent, s.prompt_version, deps.kb_version_for(org_id),
                       {"draft": draft, "evidence": state.get("evidence", [])}, shared=True,
                             tenant=cache_tenant(state.get("org")))
    offer = appointments.next_offer(state.get("offer"), state.get("tool_results", []), abstained=bool(draft.get("abstained")))
    final = {
        "answer": text, "choices": appointments.choices(offer), "citations": sorted(cited), "intent": intent, "confidence": state.get("confidence"),
        "abstained": bool(draft.get("abstained")), "follow_up": draft.get("follow_up"), "grounded": grounded,
        "cache_hit": bool(state.get("cache_hit")), "stale_sources": stale, "handoff_ticket": draft.get("handoff_ticket"),
        "verifier_problems": state.get("verify", {}).get("problems", []),
        "scorecard": state.get("verify", {}).get("scorecard"),
        "tools": [{"tool": r["tool"], "args": r["args"], "ok": r.get("error") is None} for r in state.get("tool_results", [])],
        "evidence": [{"id": e["id"], "score": e.get("score"), "stale": e.get("stale")} for e in state.get("evidence", [])],
        "pii_redacted": state.get("pii_found", {}), "read_only": state.get("read_only", False), "degraded": degraded,
    }
    msgs = state.get("messages", [])
    new_msgs = [{"role": "user", "content": state["query"]}, {"role": "assistant", "content": text}]
    summary = state.get("summary")
    if len(msgs) + 2 > 8:
        # rolling summary: keep the facts later turns depend on (intents + entities), not prose
        summary = f"Earlier topics: {state.get('previous_intent')}, {intent}. Known entities: {json.dumps(state.get('entities', {}))}."
    if trace:
        trace.meta.update(intent=intent, org=(state.get("org") or {}).get("id", DEFAULT_ORG), grounded=grounded, cache_hit=final["cache_hit"], abstained=final["abstained"],
                          answer=redact(text).text[:800])  # so a reviewer can judge a thumbs-down
    return {"final": final, "messages": new_msgs, "previous_intent": intent if intent not in {"chitchat", "emergency"} else state.get("previous_intent"),
            "summary": summary, "offer": offer, "route": "end"}
