"""A promise of reminders is only true after the write, or when a reminder is already on record."""

import pytest

from sahay.agent.verify import verify_draft

REF = "vaccination_guide#how-the-journey-works"


def check(answer: str, refs: list[str] | None = None, had_write: bool = False) -> bool:
    refs = refs or [REF]
    draft = {"answer": f"{answer} [{refs[0]}]", "citations": refs}
    return verify_draft(draft, "reminders 7 days and 1 day before", refs, False, had_write)["scorecard"]["action_honesty"]


@pytest.mark.parametrize("answer", [
    # the first is what a local model wrote on 2026-12-11 without setting anything up
    "Fatima, for Zoya's vaccinations, we will send you SMS reminders 7 days and 1 day before her vaccine is due.",
    "I'll remind you the day before.",
])
def test_a_promise_without_a_write_is_rejected(answer):
    assert not check(answer)
    assert check(answer, had_write=True)
    assert check(answer, refs=["tool:list_reminders"])


@pytest.mark.parametrize("answer", [
    "We send reminders 7 days and 1 day before each dose, once you turn them on.",
    "I can set up reminders if you confirm.",
])
def test_describing_or_offering_reminders_is_fine(answer):
    assert check(answer)
