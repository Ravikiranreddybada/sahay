"""A node is a function of (deps, state): these run one node without the graph."""

from sahay.agent.nodes.close import finalize
from sahay.agent.nodes.understand import classify
from sahay.agent.nodes.write import answer
from sahay.agent.texts import ABSTAIN_TEXT, REFUSAL_TEXT


async def test_classify_routes_a_greeting_without_a_model(agent, monkeypatch):
    async def no_model(**kwargs):
        raise AssertionError("no model is needed for a greeting")

    monkeypatch.setattr(agent.deps.router, "generate", no_model)
    assert (await classify(agent.deps, {"query": "hello"}))["route"] == "smalltalk"


async def test_answer_without_evidence_does_not_call_a_model(agent):
    state = {"query": "How tall is the hospital?", "intent": "policy_faq"}
    assert (await answer(agent.deps, state))["draft"]["answer"] == ABSTAIN_TEXT
    assert (await answer(agent.deps, {**state, "read_only": True}))["draft"]["answer"] == REFUSAL_TEXT


async def test_finalize_shows_the_helplines_when_the_urgency_check_failed(agent):
    state = {"query": "I feel odd", "intent": "chitchat", "draft": {"answer": "Hello."}, "verify": {"ok": True}, "urgency_unchecked": True}
    final = (await finalize(agent.deps, state))["final"]
    assert final["answer"].startswith("Hello.") and "112" in final["answer"]
