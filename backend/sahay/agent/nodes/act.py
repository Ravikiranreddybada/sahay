"""Read records, and stop for a yes before a change."""

from __future__ import annotations

import functools
import json
from typing import Any

from langgraph.types import interrupt

from ...llm.offline_llm import (
    extract_entities,
)
from ...llm.router import BudgetExceeded
from ...mcp_servers.client_records import NO_ANSWER
from ...mcp_servers.hub import INTENT_TOOLS
from ...obs.tracing import span
from ...tenancy import routing as org_routing
from .. import appointments
from ..deps import Deps
from ..routes import asked, direct_for, fast_path, with_subject
from ..state import AgentState
from .write import system_for


async def _exec(deps: Deps, state: AgentState, name: str, args: dict[str, Any]) -> dict[str, Any]:
    hub = deps.hub
    tr = await hub.call(name, args, user_id=state["user_id"], thread_id=state["thread_id"], org=state.get("org"))
    return tr.to_dict()


def not_offered(state: AgentState, tools: list[str]) -> dict[str, Any]:
    return {"draft": {"answer": org_routing.not_offered(state["org"] or {}, tools), "citations": [], "abstained": True,
                      "follow_up": "Connect me to a person"},
            "verify": {"ok": True, "problems": [], "deterministic": True}, "route": "finalize"}


async def plan_tools(deps: Deps, state: AgentState) -> dict[str, Any]:
    s, router, hub = deps.settings, deps.router, deps.hub
    steps = state.get("tool_steps", 0)
    results = list(state.get("tool_results", []))
    intent = state["intent"]
    org = state.get("org")
    allowed = hub.tools_for(intent, read_only=state.get("read_only", False), org=org)
    allowed_names = {t.name for t in allowed}
    if org and not state.get("read_only") and not allowed:
        return not_offered(state, INTENT_TOOLS.get(intent, []))
    no_answer = any(r.get("error") == NO_ANSWER for r in results)
    if steps >= s.max_tool_steps or not allowed or no_answer:
        return {"route": "retrieve"}

    query = state["query"]
    direct = direct_for(state, extract_entities(query)) if steps == 0 and not state.get("read_only") else None
    if org and direct and direct[1] not in allowed_names:
        return not_offered(state, [direct[1]])
    if (org and direct is None and steps == 0 and intent == "consult_booking" and appointments.SEARCH not in allowed_names
            and state.get("entities", {}).get("specialty") and not state.get("read_only")):
        return not_offered(state, [appointments.SEARCH])
    if steps == 0 and direct is None:
        planned = fast_path(intent, state.get("entities", {}), state["query"])
        fp = [(n, a) for n, a in planned if n in allowed_names]
        if org and planned and not fp and not state.get("read_only"):
            return not_offered(state, [n for n, _ in planned])
        if fp:
            with span("plan.fast_path", kind="node", calls=[n for n, _ in fp]):
                pass
            for n, a in fp:
                results.append(await _exec(deps, state, n, a))
                if results[-1].get("error") == NO_ANSWER:  # the next read of the same system would wait again
                    break
            return {"tool_results": results, "tool_steps": steps + len(fp), "route": "retrieve"}

    if direct is not None:
        _, name, args = direct
    else:
        done = [{"tool": r["tool"], "args": r["args"], "result": r.get("result"), "error": r.get("error")} for r in results]
        content = (
            f"USER MESSAGE: {query}\nINTENT: {intent}\nENTITIES: {json.dumps(state.get('entities', {}))}\n"
            f"MEMBER PROFILE: {json.dumps(state.get('profile') or {})}\n"
            f"OFFERED TO CHOOSE FROM: {json.dumps((state.get('offer') or {}).get('items') or [])}\n"
            f"RESULTS SO FAR THIS TURN: {json.dumps(done, default=str)[:3000]}"
        )
        try:
            resp = await router.generate(
                tier="smart", system=system_for(deps, intent, "plan", org), messages=[{"role": "user", "content": content}],
                task="plan_tools", tools=allowed, max_tokens=400,
                hints={"intent": intent, "entities": state.get("entities", {}), "called_tools": [r["tool"] for r in results],
                       "query": query, "profile": state.get("profile") or {}},
            )
        except BudgetExceeded:
            return {"route": "retrieve"}
        if not resp.tool_calls:
            return {"route": "retrieve"}
        name, args = resp.tool_calls[0].name, resp.tool_calls[0].args
    if name not in allowed_names:
        with span("plan.blocked_tool", kind="guard", tool=name, allowed=sorted(allowed_names)):
            pass
        return {"route": "retrieve"}
    args = with_subject(hub.tools[name].input_schema.get("properties", {}), args, query, state.get("entities", {}))
    if any(r["tool"] == name and r["args"] == args for r in results):
        return {"route": "retrieve"}  # loop guard: same call twice
    if hub.tools[name].writes:
        pending = {"tool": name, "args": args, "server": hub.tools[name].server}
        if name == "book_consultation":
            subject = extract_entities(query)
            if subject.get("member", "self") != "self" or subject.get("child_name"):
                return {"draft": {"answer": "This booking flow supports the signed-in patient. The patient can book from their own account.",
                                  "citations": [], "abstained": True}, "route": "finalize"}
            if direct is None and not appointments.chosen(query, appointments.typed_slot(query), state.get("offer"), results, args.get("slot_id")):
                return {"route": "retrieve"}
        if name in appointments.WRITES:
            if direct is None and name != "book_consultation":
                args = appointments.trusted(query, state.get("offer"), args)
            card = await appointments.prepare(functools.partial(_exec, deps, state), name, args, query)
            if isinstance(card, appointments.Reply):
                return asked(card)
            pending = {**pending, "args": card.args, "summary": card.summary}
        return {"pending_action": pending, "route": "confirm"}
    results.append(await _exec(deps, state, name, args))
    return {"tool_results": results, "tool_steps": steps + 1, "route": "retrieve" if direct else "plan_tools"}


async def confirm(deps: Deps, state: AgentState) -> dict[str, Any]:
    pa = state["pending_action"] or {}
    decision = interrupt({"type": "confirm", "tool": pa.get("tool"), "args": pa.get("args"),
                          "summary": pa.get("summary") or describe_action(pa)})
    if pa.get("tool") in appointments.WRITES and not pa.get("summary"):  # a card always says what will change
        return {"pending_action": None, "draft": {"answer": "To review a new booking, ask me for the open times and choose one.",
                                                   "citations": [], "abstained": True}, "route": "finalize"}
    approved = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
    results = list(state.get("tool_results", []))
    if approved:
        results.append(await _exec(deps, state, pa["tool"], pa["args"]))
    else:
        results.append({"tool": pa["tool"], "server": pa.get("server"), "args": pa["args"], "error": None, "latency_ms": 0.0,
                        "result": {"status": "not_performed", "reason": "user declined"}, "ref": f"tool:{pa['tool']}"})
    with span("hitl.decision", kind="guard", tool=pa.get("tool"), approved=approved):
        pass
    return {"tool_results": results, "pending_action": None, "tool_steps": state.get("tool_steps", 0) + 1, "route": "retrieve"}


def describe_action(pa: dict[str, Any]) -> str:
    a = pa.get("args", {})
    if pa.get("tool") == "cancel_order":
        return f"Cancel order {a.get('order_id')}?"
    if pa.get("tool") == "book_consultation":
        return "Select the consultation slot again to review the booking details."
    if pa.get("tool") == "request_refill":
        return f"Send a refill request for {a.get('medicine')}? A pharmacist must review it before anything is supplied."
    if pa.get("tool") == "revoke_care_access":
        m = str(a.get("member", ""))
        who = f"your {m}" if m.lower() in {"father", "mother"} else m
        return f"Stop seeing {who}'s health records on this account? They can share access again later."
    if pa.get("tool") == "set_vaccination_reminder":
        who = f" for {a['child_name']}" if a.get("child_name") else ""
        return f"Turn on vaccine reminders{who} on {a.get('channel', 'whatsapp')} (7 days and 1 day before each dose)?"
    return f"Run {pa.get('tool')} with {json.dumps(a)}?"
