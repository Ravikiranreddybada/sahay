"""Find the document parts, or show a record directly when no writing is needed."""

from __future__ import annotations

import asyncio
from typing import Any

from ...context.budget import assemble
from ...llm.offline_llm import (
    extract_entities,
    render_tool_result,
)
from ...obs.tracing import span
from ...rag.fuse import fuse, variants
from ...tenancy.catalog import DEFAULT_ORG
from .. import appointments
from ..deps import PINNED_CHUNKS, Deps, cache_tenant, coverage_gap
from ..parts import left_over, parts_of
from ..routes import LATEST_ORDER, direct_for
from ..state import AgentState
from ..texts import ABSTAIN_TEXT
from ..verify import verify_draft

# What was changed is told in fixed words. A model must not describe a booking.
FIXED_REPLY = appointments.WRITES | {"request_refill"}


async def find_evidence(deps: Deps, org_id: str, queries: list[str], intent: str | None, wider: int = 1) -> list[dict[str, Any]]:
    s = deps.settings
    top_k = s.retrieval_top_k * wider
    found = await asyncio.gather(*(deps.search(org_id, q, top_k=top_k, candidates=s.retrieval_candidates * wider, intent=intent) for q in queries))
    return [{**h.chunk.to_evidence(), "score": h.score} for h in fuse(found, top_k) if h.score >= s.min_retrieval_score]


def can_correct(deps: Deps, state: AgentState) -> bool:
    """One more search is for a question about documents only: never for a record, a fixed rule or a suspected attack."""
    s = deps.settings
    return (s.corrective_rag and not state.get("corrected") and not state.get("tool_results") and not state.get("read_only")
            and state["intent"] not in PINNED_CHUNKS)


async def retrieve(deps: Deps, state: AgentState) -> dict[str, Any]:
    s, hub = deps.settings, deps.hub
    intent = state["intent"]
    results = state.get("tool_results", [])
    search_query = state["search_query"]
    direct = direct_for(state, extract_entities(state["query"]))
    org_id = (state.get("org") or {}).get("id", DEFAULT_ORG)
    last_tool = results[-1]["tool"] if results else None
    direct_render = len(results) == 1 and (
        last_tool in {"check_medication_safety", "get_medication_list", "get_lab_trends", "get_visit_brief"}
        or (last_tool == "list_recent_orders" and LATEST_ORDER.fullmatch(state["query"].strip()))
        or (direct and last_tool == direct[1])
        or last_tool in FIXED_REPLY or (results[-1].get("result") or {}).get("status") == "not_performed"
    )
    if not state.get("read_only") and (direct_render or last_tool == "set_vaccination_reminder"):
        record = results[-1]
        data = record.get("result")
        refs = [record["ref"]] if data else []
        draft: dict[str, Any] = {"answer": render_tool_result(record), "citations": refs, "abstained": not refs}
        if last_tool == "set_vaccination_reminder" and data and data.get("status") == "active":
            if data["channel"] == "sms" or not (s.whatsapp_access_token and s.whatsapp_phone_number_id):
                draft["answer"] = draft["answer"] + " Messages are simulated in this setup."
            elif not s.whatsapp_reminder_template_id:
                draft["answer"] = draft["answer"] + " WhatsApp delivery needs an approved reminder template."
        ctx = assemble(query=search_query, budget=s.context_budget_tokens, tool_results=results, evidence=[],
                       profile=None, memory=[], summary=None, notes=[])
        had_write = bool(data and data.get("status") != "not_performed" and hub.tools[record["tool"]].writes)
        grounding = ctx.grounding if data else record.get("error") or ""
        verdict = verify_draft(draft, grounding, ctx.included, bool(data), had_write,
                               coverage_unknown=coverage_gap(results))
        if data and not verdict["ok"]:
            draft = {"answer": ABSTAIN_TEXT, "citations": [], "abstained": True}
        entities = state.get("entities", {})
        if record["tool"] == "list_recent_orders" and data and data.get("orders"):
            entities = {**entities, "order_id": data["orders"][0]["order_id"]}
        out = {"draft": draft, "verify": verdict, "route": "finalize", "entities": entities}
        if (rest := left_over(state["query"], intent)) and not had_write:
            if evidence := await find_evidence(deps, org_id, [rest], None):
                return {**out, "first_part": draft, "open_part": rest, "evidence": evidence, "route": "answer"}
        return out
    if s.query_normalizer_enabled:
        from ..rag.normalize import QueryNormalizer

        search_query = await QueryNormalizer(s.query_normalizer_endpoint).normalize(search_query)
    corrected = bool(state.get("corrected"))
    if not corrected and not state.get("tool_results") and not state.get("read_only") and not state.get("saved_notes"):
        hit = await deps.cache.get(search_query, intent, s.prompt_version, deps.kb_version_for(org_id), tenant=cache_tenant(state.get("org")))
        if hit:
            return {"draft": hit["draft"], "evidence": hit["evidence"], "cache_hit": True,
                    "verify": {"ok": True, "problems": [], "cached": True}, "route": "finalize"}
    words = variants(search_query, state["search_query"], state["query"])
    evidence = [] if corrected else await find_evidence(deps, org_id, words if s.multi_query else [search_query], intent)
    if len(parts := parts_of(state["query"])) > 1 and not corrected and intent not in PINNED_CHUNKS:
        known = {e["id"] for e in evidence}
        evidence += [e for e in await find_evidence(deps, org_id, parts, None) if e["id"] not in known]
    if can_correct(deps, state) and not evidence:
        corrected = True
    if corrected:
        seen = {e["id"] for e in state.get("evidence", [])}
        evidence = await find_evidence(deps, org_id, words, None, wider=2)
        with span("retrieval.corrective", kind="retrieval", new=len({e["id"] for e in evidence} - seen)):
            pass
        if seen and not {e["id"] for e in evidence} - seen:
            return {"corrected": True, "route": "verify"}  # nothing new to read: "I do not know" stands
    pinned_ids = PINNED_CHUNKS.get(intent, [])
    if pinned_ids:
        pinned = [{**c.to_evidence(), "score": 1.0, "pinned": True} for c in deps.rules_for(org_id, intent)]
        # an organisation's index also holds general health topics: a dose question gets the rule and nothing else
        evidence = pinned if org_id != DEFAULT_ORG else pinned + [e for e in evidence if e["id"] not in pinned_ids]
    return {"evidence": evidence, "corrected": corrected, "route": "answer"}
