"""Thumbs-down turns reach a review queue; an approved one becomes an eval case with personal data removed."""

import yaml

from evals.feedback_drafts import CASES, add_cases
from tests.test_phase_e_access import KEY, ask, login
from tests.test_phase_e_access import client as client  # noqa: F401  (the demo-mode app fixture)

OPS = {"x-ops-key": KEY}


def rate_down(client, h, message="Where is my order ORD-1042? Call me on 9876543210", thread="fb1"):
    turn = ask(client, h, message, thread)
    assert client.post("/v1/feedback", headers=h, json={"trace_id": turn["trace_id"], "rating": -1}).status_code == 200
    return turn["trace_id"]


def test_a_visitor_sees_only_their_own_and_cannot_decide(client):
    _, mine = login(client, "U1001")
    trace_id = rate_down(client, mine)
    client.cookies.clear()
    _, other = login(client, "U1002")
    _, viewer = login(client, "ops")
    assert trace_id not in [r["trace_id"] for r in client.get("/v1/feedback/review", headers=viewer).json()]
    assert client.post(f"/v1/feedback/review/{trace_id}", headers=viewer, json={"decision": "rejected"}).status_code == 403
    assert client.get("/v1/feedback/cases", headers=viewer).status_code == 403
    assert client.get("/v1/feedback/review", headers=other).status_code in (401, 403)


def test_approving_builds_a_case_without_the_phone_number_and_empties_the_queue(client, tmp_path):
    _, h = login(client, "U1001")
    trace_id = rate_down(client, h)
    [row] = [r for r in client.get("/v1/feedback/review", headers=OPS).json() if r["trace_id"] == trace_id]
    assert row["answer"] and "9876543210" not in str(row)
    url = f"/v1/feedback/review/{trace_id}"
    assert client.post(url, headers=OPS, json={"decision": "approved", "message": "hello"}).status_code == 422
    case = client.post(url, headers=OPS, json={"decision": "approved", "message": row["message"] + " 9876543210",
                                               "intent": "order_status", "must_contain": ["ORD-1042"]}).json()["case"]
    assert "9876543210" not in case["turns"][0] and case["expect"] == {"intent": "order_status", "must_contain": ["ORD-1042"]}
    assert case in client.get("/v1/feedback/cases", headers=OPS).json()
    assert trace_id not in [r["trace_id"] for r in client.get("/v1/feedback/review", headers=OPS).json()]

    path = tmp_path / "cases.yaml"
    path.write_text(CASES.read_text())
    assert add_cases([case], path) == 1 and add_cases([case], path) == 0
    assert yaml.safe_load(path.read_text())[-1] == case


def test_pull_asks_the_api_with_the_key_and_appends(monkeypatch, tmp_path, capsys):
    import sys

    import httpx

    import evals.feedback_drafts as drafts

    case = {"id": "feedback-abc", "user": "U1001", "turns": ["where is my order"], "expect": {"intent": "order_status"}}
    path = tmp_path / "cases.yaml"
    path.write_text("# header\n[]\n")

    def get(url, headers, timeout):
        assert url == "http://api/v1/feedback/cases" and headers == {"x-ops-key": "k"}
        return httpx.Response(200, json=[case], request=httpx.Request("GET", url))

    monkeypatch.setattr(drafts.httpx, "get", get)
    monkeypatch.setattr(drafts, "add_cases", lambda new, real=drafts.add_cases: real(new, path))
    monkeypatch.setattr(sys, "argv", ["feedback_drafts", "--pull", "http://api/"])
    monkeypatch.setenv("SAHAY_OPS_KEY", "k")
    drafts.main()
    assert "added 1 case(s)" in capsys.readouterr().out and yaml.safe_load(path.read_text()) == [case]
