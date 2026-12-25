"""A person can book in normal words, whatever the model writes. They still choose one exact time and say yes."""

from __future__ import annotations

import pytest

from sahay.agent.booking import ask_which, show_slots
from tests.test_hardening import turn

SLOTS = [{"slot_id": "S-201", "doctor": "Dr. Ishaan Varma", "time": "2026-12-26 10:00", "fee": 900, "mode": "in_clinic"},
         {"slot_id": "S-202", "doctor": "Dr. Ishaan Varma", "time": "2026-12-26 16:30", "fee": 900, "mode": "video"}]
FOUND = [{"tool": "search_doctor_slots", "result": {"slots": SLOTS}}]
REPLY = [{"role": "assistant", "content": "The soonest is Dr. Varma. Open times: S-201 …, S-202 …"}]


def test_an_answer_without_slot_numbers_gets_them():
    draft = {"answer": "The soonest is Dr. Ishaan Varma [tool:search_doctor_slots].", "citations": ["tool:search_doctor_slots"], "abstained": False}
    shown = show_slots(draft, FOUND)
    assert "S-201 Dr. Ishaan Varma 2026-12-26 10:00" in shown["answer"] and "S-202" in shown["answer"]
    assert shown["citations"] == ["tool:search_doctor_slots"]
    assert "S-201" not in draft["answer"]


@pytest.mark.parametrize(("draft", "results"), [
    ({"answer": "Take S-201.", "citations": [], "abstained": False}, FOUND),
    ({"answer": "I do not know.", "citations": [], "abstained": True}, FOUND),
    ({"answer": "Hello.", "citations": [], "abstained": False}, [{"tool": "search_doctor_slots", "result": {"slots": []}}]),
    ({"answer": "Hello.", "citations": [], "abstained": False}, []),
])
def test_other_answers_stay_the_same(draft, results):
    assert show_slots(draft, results) == draft


@pytest.mark.parametrize("said", ["Yes, book that one for me", "book it", "OK, please book the first one", "reserve this one"])
def test_a_vague_yes_shows_the_times_again(said):
    answer = ask_which(said, REPLY)
    assert answer and "S-201" in answer and "S-202" in answer


@pytest.mark.parametrize(("said", "messages"), [
    ("Book slot S-201", REPLY), ("book a skin doctor", REPLY), ("What does it cost?", REPLY), ("book it", []),
    ("don't book it", REPLY), ("book it", [*REPLY, {"role": "user", "content": "visiting hours?"}, {"role": "assistant", "content": "17:00"}]),
])
def test_other_messages_go_the_normal_way(said, messages):
    assert ask_which(said, messages) is None


async def test_a_vague_yes_after_a_search_books_nothing_and_offers_the_same_times(agent):
    first = await turn(agent, "find me a cardiologist in bangalore", thread="vague")
    assert "S-" in first["answer"]
    second = await turn(agent, "yes, book that one for me", thread="vague")
    assert second["status"] == "answered" and "Which time" in second["answer"] and "S-" in second["answer"]
    assert not second["tools"]
