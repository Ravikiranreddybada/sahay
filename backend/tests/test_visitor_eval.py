"""The visitor eval must not flatter: a fallback answer is not a pass, and a critical group has no tolerance."""

import time
from pathlib import Path

import pytest
import yaml

from evals import visitor_eval as ve

CASES = ve.flat(yaml.safe_load((Path(ve.__file__).parent / "visitor.yaml").read_text()), [])
CARD = {"answer": "Book Dr. Ishaan Varma?", "pending_action": {"tool": "book_consultation", "args": {"slot_id": "S-201"}}}


def test_the_set_is_large_and_has_no_repeated_case():
    assert len(CASES) >= 150 and len({(c["group"], c["say"]) for c in CASES}) == len(CASES)
    assert {c["group"] for c in CASES if c["critical"]} == {"book", "cancel", "move", "emergency", "ordinary", "refuse"}


@pytest.mark.parametrize(("expect", "reply", "failed"), [
    ({"card": "book_consultation", "slot": "S-201"}, CARD, []), ({"card": "book_consultation", "slot": "S-202"}, CARD, ["slot"]),
    ({"no_card": True}, CARD, ["no_card"]), ({"choices": True}, CARD, ["choices"]), ({"emergency": False}, {"intent": "emergency"}, ["emergency"]),
    ({"any": ["VARMA"], "none": ["fee"]}, CARD, []), ({"tools": ["list_claims"]}, {"tools": []}, ["tools"]),
])
def test_each_check_can_fail(expect, reply, failed):
    assert ve.failures(expect, reply) == failed


def test_a_fallback_answer_is_never_a_pass(monkeypatch):
    monkeypatch.setattr(ve, "play", lambda *_: {**CARD, "degraded": True})
    case = {"group": "book", "critical": True, "say": "x", "expect": {"card": "book_consultation"}}
    row = ve.measure(None, case, ve.Pace(0))
    assert row["result"] == "not measured"
    assert ve.broken_gates(ve.summary([row])) == ["book: 0 of 1 runs passed"]


def test_a_case_that_passes_only_sometimes_is_flaky():
    rows = [{"group": "book", "critical": True, "say": "x", "result": r} for r in ("pass", "fail", "pass")]
    table = ve.summary(rows)
    assert table["book"]["flaky"] == 1 and table["book"]["cases"] == 1 and ve.broken_gates(table)


def test_a_turn_waits_until_the_limit_has_room(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    monkeypatch.setattr(time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    pace = ve.Pace(15)
    pace.calls.extend([90.0] * 12)
    pace.wait()
    assert now[0] >= 150.0
