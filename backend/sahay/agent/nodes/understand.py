"""What the person wants: a fixed route when there is one, else the model."""

from __future__ import annotations

import json
from typing import Any

from ...llm.offline_llm import (
    INTENT_PRIORITY,
    extract_entities,
    needs_live_data,
    score_intents,
)
from ...llm.router import BudgetExceeded
from ...llm.structured import StructuredOutputError, structured
from ...mcp_servers.hub import INTENT_TOOLS
from ..deps import Deps, history_text
from ..routes import fixed_route, pin_subject
from ..schemas import IntentResult
from ..state import AgentState


async def model_intent(deps: Deps, state: AgentState) -> dict[str, Any]:
    """What the model reads in the message. A model that fails is replaced by the keyword scores, never by an error."""
    s, router, P, classifier = deps.settings, deps.router, deps.prompts, deps.classifier
    query = state["query"]
    carried = dict(state.get("entities") or {})
    hints = {"query": query, "history_text": history_text(state), "previous_intent": state.get("previous_intent"), "carried_entities": carried}
    msgs = [{"role": "user", "content": f"CONVERSATION SO FAR:\n{history_text(state) or '(none)'}\n\nKNOWN ENTITIES: {json.dumps(carried)}\n\nLATEST MESSAGE:\n{query}"}]
    prediction = classifier.predict(query) if classifier else None
    if prediction and prediction[1] >= s.distilled_classifier_threshold:
        intent, conf = prediction
        ents, sq = extract_entities(query), query
        live = needs_live_data(query, ents)
    else:
        try:
            res = await structured(router, IntentResult, tier="fast", system=P["system"] + "\n\n" + P["classify"], messages=msgs, task="classify", hints=hints)
            intent, conf, ents, sq = res.intent, res.confidence, res.entities.model_dump(exclude_none=True), res.search_query
            live = res.needs_live_data
        except (BudgetExceeded, StructuredOutputError):
            scores = score_intents(query)
            intent = sorted(scores, key=lambda i: (-scores[i], INTENT_PRIORITY.index(i)))[0] if scores else "policy_faq"
            conf, ents, sq = 0.4, extract_entities(query), query
            live = needs_live_data(query, ents)
    return {"intent": intent, "confidence": conf, "entities": ents, "search_query": sq, "live": live}


async def classify(deps: Deps, state: AgentState) -> dict[str, Any]:
    query = state["query"]
    carried = dict(state.get("entities") or {})
    if not state.get("read_only") and (fixed := fixed_route(state)):
        return fixed
    predicted = state.get("predicted") or await model_intent(deps, state)
    intent, conf, ents, sq, live = (predicted[k] for k in ("intent", "confidence", "entities", "search_query", "live"))
    entities = pin_subject(query, {**carried, **{k: v for k, v in ents.items() if v}}, ents)
    if intent == "human_agent" and state.get("read_only") and "human_agent" not in score_intents(query):
        route = "smalltalk"  # a suspected injection that asks for no person is refused, not ticketed
    elif intent == "human_agent":
        route = "handoff"
    elif intent == "chitchat":
        route = "smalltalk"
    elif intent in INTENT_TOOLS and (live or (intent == "consult_booking" and state.get("offer"))):
        # a question about the times on the screen ("what does the 4:30 one cost?") is about live data, whatever the model says
        route = "plan_tools"
    else:
        route = "retrieve"
    return {"intent": intent, "confidence": conf, "entities": entities, "search_query": sq, "route": route}
