import pytest

from evals.feedback_drafts import drafts_from_feedback
from evals.judge import JudgeResult, judge_answer
from sahay.agent.shadow import calibration_report, feedback_case_draft, run_shadow


@pytest.mark.asyncio
async def test_m8_shadow_output_never_reaches_user() -> None:
    stored = []
    async def candidate(query):
        return "shadow answer"
    visible = await run_shadow("current answer", "query", candidate, stored.append)
    assert visible == "current answer"
    assert stored[0]["output"] == "shadow answer"


@pytest.mark.asyncio
async def test_m8_shadow_failure_does_not_fail_turn() -> None:
    async def broken(query):
        raise RuntimeError("offline")
    stored = []
    assert await run_shadow("current answer", "query", broken, stored.append) == "current answer"
    assert stored[0]["error"] == "RuntimeError"


def test_m8_calibration_report_has_abstention_rate() -> None:
    report = calibration_report([{"confidence": 0.2, "correct": False, "abstained": True},
                                 {"confidence": 0.9, "correct": True, "abstained": False}])
    assert report["abstention_rate"] == 0.5


def test_m8_feedback_to_case_draft_is_marked_needs_review() -> None:
    draft = feedback_case_draft("need a person", "human_agent", rating=1)
    assert draft["needs_review"] is True
    assert draft["id"].startswith("feedback-draft-")


@pytest.mark.asyncio
async def test_m8_judge_is_behind_mockable_interface() -> None:
    class StubJudge:
        async def evaluate(self, query: str, answer: str) -> JudgeResult:
            return JudgeResult(score=0.8, rationale="grounded", abstained=False)

    result = await judge_answer(StubJudge(), "query", "answer")
    assert result.score == 0.8
    assert result.rationale == "grounded"


def test_m8_feedback_drafts_only_negative_feedback_and_marks_review() -> None:
    drafts = drafts_from_feedback([
        {"text": "bad answer", "intent": "other", "rating": 1},
        {"text": "good answer", "intent": "other", "rating": 5},
    ])
    assert len(drafts) == 1
    assert drafts[0]["needs_review"] is True
