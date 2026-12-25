"""First node: hide private data, look for an emergency, and refuse an attack. It also starts the reads early."""

from __future__ import annotations

import asyncio
from typing import Any

from ...obs import metrics
from ...obs.tracing import span, trace_call
from ...safety.guardrail import SAFE_REFUSAL, Guardrail
from ...safety.injection import injection_score
from ...safety.pii import redact
from ...safety.triage import (
    EMERGENCY_MESSAGES,
    UNSUPPORTED_LANGUAGE_MESSAGE,
    triage,
    unsupported_script,
)
from ...safety.urgency import UrgencyCheck, model_raises_urgency
from .. import memory_notes
from ..deps import Deps
from ..routes import fixed_route, is_plain_command
from ..state import TURN_RESET, AgentState
from ..texts import DEMO_NO_STAFF
from .understand import model_intent


async def _member_context(deps: Deps, state: AgentState) -> dict[str, Any]:
    """Saved notes and, once per thread, the member profile."""
    hub = deps.hub
    async def notes() -> dict[str, Any]:
        if deps.sql is None:
            return {}
        # read every turn, so a deleted note is gone from the next answer
        return {"saved_notes": [n["text"] for n in await memory_notes.list_for(deps.sql, state["user_id"])]}

    async def profile() -> dict[str, Any]:
        if state.get("profile"):
            return {}
        # Personalisation (city for doctor search, children's names, plan) comes from the
        # member profile, fetched through the same scoped MCP gateway.
        tr = await hub.call("get_member_profile", {}, user_id=state["user_id"], thread_id=state["thread_id"], org=state.get("org"))
        return {"profile": tr.result} if tr.result else {}

    saved, member = await asyncio.gather(notes(), profile())
    return {**saved, **member}


async def guard_in(deps: Deps, state: AgentState) -> dict[str, Any]:
    s = deps.settings
    raw = state.get("query", "")[:2000]
    red = redact(raw)
    inj, signals = injection_score(red.text)
    tri = triage(red.text)
    extra: dict[str, Any] = {}
    heard: AgentState = {**state, "query": red.text, "read_only": inj >= 0.5}
    plain = not heard["read_only"] and is_plain_command(heard)
    if not tri.emergency:
        # The reads run beside the model's urgency check but never hold up or break an emergency:
        # the check is awaited first, and an emergency drops the reads.
        reads = asyncio.create_task(_member_context(deps, state))
        by_model = not heard["read_only"] and not unsupported_script(red.text) and fixed_route(heard) is None
        reading = asyncio.create_task(model_intent(deps, heard)) if by_model and not s.guardrail_enabled else None
        try:
            check = await model_raises_urgency(deps.router, red.text) if s.emergency_model_check_enabled and not plain else UrgencyCheck()
            if check.category:
                tri = type(tri)(True, check.category, "model emergency check")
            else:
                extra = {**await reads, "urgency_unchecked": check.unavailable, "predicted": await reading if reading else None}
        finally:
            open_tasks = [t for t in (reads, reading) if t is not None]
            for task in open_tasks:
                task.cancel()  # does nothing to a finished one
            await asyncio.gather(*open_tasks, return_exceptions=True)
    with span("guard.checks", kind="guard", pii=red.found, injection=inj, signals=signals, triage=tri.__dict__):
        pass
    if not tri.emergency and unsupported_script(red.text):
        return {
            **TURN_RESET,
            "query": red.text,
            "pii_found": state.get("pii_found", {}) or red.found,
            "injection_score": inj,
            "read_only": True,
            "triage": tri.__dict__,
            "intent": "unsupported_language",
            "confidence": 1.0,
            "draft": {"answer": UNSUPPORTED_LANGUAGE_MESSAGE, "citations": [], "abstained": True,
                      "follow_up": None},
            "verify": {"ok": True, "problems": [], "deterministic": True},
            "route": "unsupported_language",
        }
    if not tri.emergency and s.guardrail_enabled:
        flagged = await Guardrail(s.guardrail_endpoint, timeout_s=s.guardrail_timeout_s,
                                  fail_closed=s.guardrail_fail_closed).flagged(red.text)
        if flagged:
            return {
                **TURN_RESET,
                "query": red.text,
                "pii_found": state.get("pii_found", {}) or red.found,
                "injection_score": inj,
                "read_only": True,
                "triage": tri.__dict__,
                "intent": "safety_refusal",
                "confidence": 1.0,
                "draft": {"answer": SAFE_REFUSAL, "citations": [], "abstained": True,
                          "follow_up": "Connect me to a care specialist"},
                "verify": {"ok": True, "problems": [], "deterministic": True},
                "route": "guardrail_refusal",
            }
    return {
        **TURN_RESET,
        **extra,
        "query": red.text,
        "pii_found": state.get("pii_found", {}) or red.found,
        "injection_score": inj,
        "read_only": inj >= 0.5,
        "triage": tri.__dict__,
        "route": "emergency" if tri.emergency else "classify",
    }


async def emergency(deps: Deps, state: AgentState) -> dict[str, Any]:
    s = deps.settings
    cat = state["triage"].get("category") or "default"
    msg = EMERGENCY_MESSAGES.get(cat, EMERGENCY_MESSAGES["default"])
    if s.env == "demo":
        msg += DEMO_NO_STAFF["emergency"]
    ticket = await trace_call(deps.handoffs.create,
        thread_id=state["thread_id"], user_id=state["user_id"], priority="P1", reason=f"emergency:{cat}",
        packet={"message": state["query"], "matched": state["triage"].get("matched"), "history": state.get("messages", [])[-6:]},
    )
    metrics.ESCALATIONS.labels(f"emergency_{cat}").inc()
    return {
        "intent": "emergency", "confidence": 1.0,
        "draft": {"answer": msg, "citations": [], "abstained": False, "follow_up": None, "handoff_ticket": ticket},
        "verify": {"ok": True, "problems": [], "deterministic": True},
        "route": "finalize",
    }
