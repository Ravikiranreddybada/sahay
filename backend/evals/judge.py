"""Provider-neutral interface for evaluating open-ended answers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class JudgeResult:
    score: float
    rationale: str
    abstained: bool


class AnswerJudge(Protocol):
    async def evaluate(self, query: str, answer: str) -> JudgeResult: ...


async def judge_answer(judge: AnswerJudge, query: str, answer: str) -> JudgeResult:
    """Evaluate an answer through an injectable judge; reject malformed scores."""
    result = await judge.evaluate(query, answer)
    if not 0.0 <= result.score <= 1.0:
        raise ValueError("judge score must be between 0 and 1")
    return result
