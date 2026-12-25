"""A question about how a visit works is answered from the organisation's documents, though a record was also read."""

from __future__ import annotations

import pytest

from sahay.agent.verify import asks_visit_rule, verify_draft

DOC = "greenleaf_vaccines#vaccination-days"
TOOL = "tool:get_vaccination_schedule"
CONTEXT = "Children's vaccines are given from Monday to Saturday between 10:00 and 13:00. No appointment is needed. next_due 2026-12-28"
RULE = {"answer": f"Yes, from Monday to Saturday between 10:00 and 13:00 without an appointment [{DOC}].", "citations": [DOC], "abstained": False}


@pytest.mark.parametrize("said", ["Can I bring my toddler for shots without booking?", "Do I need an appointment for a vaccine?",
                                  "Are walk-ins allowed for vaccines?", "What should I bring for the vaccination?"])
def test_a_visit_rule_question_is_known(said):
    assert asks_visit_rule(said)


@pytest.mark.parametrize("said", ["When is my child's next vaccine?", "Is any dose overdue, and do I need an appointment?", "Did he miss a dose? Can I walk in?",
                                  "Where is my order?", "When is my appointment?", "What is due, without booking?"])
def test_a_record_question_keeps_the_strict_check(said):
    assert not asks_visit_rule(said)


def test_a_document_answers_a_visit_rule():
    assert verify_draft(RULE, CONTEXT, [DOC, TOOL], True, visit_rule=True)["ok"]


def test_the_same_answer_to_a_record_question_is_still_refused():
    assert verify_draft(RULE, CONTEXT, [DOC, TOOL], True)["problems"] == ["live tool result was available but not used"]


@pytest.mark.parametrize("draft", [
    {"answer": "Yes, from 09:00.", "citations": [DOC], "abstained": False},
    {"answer": "Yes.", "citations": [], "abstained": False},
    {"answer": "Yes.", "citations": ["other#made-up"], "abstained": False},
])
def test_a_visit_rule_keeps_every_other_check(draft):
    assert not verify_draft(draft, CONTEXT, [DOC, TOOL], True, visit_rule=True)["ok"]
