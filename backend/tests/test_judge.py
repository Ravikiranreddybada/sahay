"""The faithfulness judge: off by default, rejects what it flags, never blocks when unavailable."""

from pathlib import Path

import yaml

from sahay.agent.judge import Verdict, judge
from sahay.agent.nodes import write
from sahay.config import Settings


def test_it_is_off_by_default():
    assert Settings().faithfulness_judge is False


async def test_the_offline_engine_cannot_judge(agent):
    assert await judge(agent.deps.router, "context", "answer") is None


async def test_a_flagged_answer_is_withheld(agent, monkeypatch):
    async def no(router, context, answer):
        return Verdict(unsupported=["says the opposite"], supported=False)

    monkeypatch.setattr(write, "judge", no)
    monkeypatch.setattr(agent.deps.settings, "faithfulness_judge", True)
    result = await agent.run_turn(user_id="U1001", thread_id="judge-1", message="Can I return insulin after delivery?")
    assert result["abstained"]


async def test_an_unavailable_judge_leaves_the_answer(agent, monkeypatch):
    async def none(router, context, answer):
        return None

    monkeypatch.setattr(write, "judge", none)
    monkeypatch.setattr(agent.deps.settings, "faithfulness_judge", True)
    result = await agent.run_turn(user_id="U1001", thread_id="judge-2", message="Can I return insulin after delivery?")
    assert not result["abstained"]


def test_every_calibration_pair_has_both_answers_and_a_unique_id():
    pairs = yaml.safe_load((Path(__file__).parents[1] / "evals/faithfulness.yaml").read_text())
    assert len({p["id"] for p in pairs}) == len(pairs) >= 30
    assert all(p["context"] and p["faithful"] and p["wrong"] for p in pairs)
