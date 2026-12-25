"""The check after a deploy, and the time that a turn waits before the engine starts."""

from evals.smoke import problem, run
from tests.test_tenancy import client, login  # noqa: F401


def test_every_suggested_button_works_on_the_offline_engine(client):  # noqa: F811
    assert run(client) == []


def test_the_smoke_check_accepts_the_notice_first(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("SAHAY_FLAG_DISCLAIMER_GATE", "true")
    assert run(client) == []


def test_a_fallback_a_refusal_and_an_error_are_failures():
    good = {"status": "answered", "answer": "Yes."}
    assert problem(good) is None and problem({**good, "degraded": True}) and problem({**good, "abstained": True})
    assert problem({"status": "failed"}) and problem({**good, "answer": " "})


def test_a_reply_says_how_long_it_waited_before_the_engine(client):  # noqa: F811
    _, member = login(client, "sunrise")
    totals = client.post("/v1/chat", headers=member, json={"message": "hello", "thread_id": "wait"}).json()["totals"]
    assert 0 < totals["before_ms"] < 5000
