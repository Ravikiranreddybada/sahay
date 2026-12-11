"""Specialists: every record-reading intent has one, it changes only the instructions, and it is off by default."""

from sahay.agent.graph import load_prompts
from sahay.agent.specialists import SPECIALISTS, specialist_for
from sahay.config import Settings
from sahay.mcp_servers.hub import INTENT_TOOLS


def test_every_intent_with_tools_has_exactly_one_specialist_with_a_prompt():
    routed = [intent for intents in SPECIALISTS.values() for intent in intents]
    assert sorted(routed) == sorted(INTENT_TOOLS) and len(routed) == len(set(routed))
    assert all(f"specialist_{name}" in load_prompts() for name in SPECIALISTS)
    assert specialist_for("policy_question") is None and Settings().specialists is False


async def _systems(agent, monkeypatch, on: bool, thread: str) -> list[str]:
    seen: list[str] = []
    real = agent.deps.router.generate

    async def spy(**kw):
        if kw["task"] in ("plan_tools", "answer"):
            seen.append(kw["system"])
        return await real(**kw)

    monkeypatch.setattr(agent.deps.router, "generate", spy)
    monkeypatch.setattr(agent.deps.settings, "specialists", on)
    result = await agent.run_turn(user_id="U1001", thread_id=thread, message="What is the status of claim CLM-55020?")
    assert "CLM-55020" in result["answer"]
    return seen


async def test_a_claim_question_gets_the_claims_instructions_only_when_on(agent, monkeypatch):
    marker = "insurance claims specialist"
    assert all(marker not in system for system in await _systems(agent, monkeypatch, False, "sp-off"))
    systems = await _systems(agent, monkeypatch, True, "sp-on")
    assert systems and all(marker in system for system in systems)
