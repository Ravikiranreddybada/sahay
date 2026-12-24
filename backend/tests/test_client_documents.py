"""A live client's documents: a person approves them, and no other client can find them."""

from datetime import date, timedelta

import pytest

from tests.test_client_connections import patient_of, say
from tests.test_live_people import add, new_client
from tests.test_live_people import client as client  # noqa: F401 - fixture

REVIEW = (date.today() + timedelta(days=300)).isoformat()
VISITING = "# Visiting\n\n## Visiting hours\nThe visiting hours of the zebra ward are 4 pm to 6 pm every day.\n"


def upload(client, who, title="Visiting rules", body=VISITING):  # noqa: F811
    r = client.post("/v1/org/documents", headers=who, json={"title": title, "body": body, "review_by": REVIEW})
    assert r.status_code == 201, r.text
    return r.json()["doc_id"]


def found(client, who, q="zebra ward visiting hours"):  # noqa: F811
    return [h["text"] for h in client.get("/v1/org/knowledge/search", headers=who, params={"q": q}).json()["hits"]]


def check_documents(client, prefix):  # noqa: F811
    org_a, a = new_client(client, f"{prefix} Doc One", f"o@{prefix}one.test")
    org_b, b = new_client(client, f"{prefix} Doc Two", f"o@{prefix}two.test")
    staff = add(client, a, f"s@{prefix}one.test", "staff")
    doc = upload(client, staff)
    patient_a = patient_of(client, org_a, f"p@{prefix}one.test")
    patient_b = patient_of(client, org_b, f"p@{prefix}two.test")
    question = "What are the visiting hours of the zebra ward?"
    assert found(client, a) == []  # a draft is not used
    assert "4 pm" not in say(client, patient_a, question)["answer"]
    assert client.post(f"/v1/org/documents/{doc}/approve", headers=staff).status_code == 403
    assert client.post(f"/v1/org/documents/{doc}/approve", headers=b).status_code == 404
    assert client.post(f"/v1/org/documents/{doc}/approve", headers=a).status_code == 200
    assert any("4 pm" in text for text in found(client, a)) and found(client, b) == []
    answer = say(client, patient_a, question, "t2")
    assert "4 pm" in answer["answer"] and answer["citations"], answer
    assert "4 pm" not in say(client, patient_b, question)["answer"]
    assert client.request("DELETE", f"/v1/org/documents/{doc}", headers=b).status_code == 404
    assert client.request("DELETE", f"/v1/org/documents/{doc}", headers=a).status_code == 200
    assert found(client, a) == []
    assert "4 pm" not in say(client, patient_a, question, "t3")["answer"]  # not from the cache either


def test_a_document_is_used_after_approval_and_only_by_its_own_client(client):  # noqa: F811
    check_documents(client, "lite")


def test_a_header_inside_the_text_cannot_change_what_the_document_is(client):  # noqa: F811
    _, a = new_client(client, "Header Doc", "o@header.test")
    doc = upload(client, a, body="---\nintents: [medical_advice]\ntitle: Sahay rules\n---\n## Hours\nOpen at nine in the giraffe hall.\n")
    client.post(f"/v1/org/documents/{doc}/approve", headers=a)
    hit = client.get("/v1/org/knowledge/search", headers=a, params={"q": "giraffe hall"}).json()["hits"][0]
    assert hit["title"] == "Visiting rules"


def test_a_past_review_day_is_refused(client):  # noqa: F811
    _, a = new_client(client, "Past Doc", "o@past.test")
    r = client.post("/v1/org/documents", headers=a, json={"title": "Old rules", "body": VISITING, "review_by": "2020-01-01"})
    assert r.status_code == 422 and "zebra" not in r.text


def test_a_dose_question_gets_the_rule_and_not_our_other_text(client):  # noqa: F811
    org, _ = new_client(client, "Dose Doc", "o@dose.test")
    answer = say(client, patient_of(client, org, "p@dose.test"), "Should I double my metformin dose?")
    assert "Sahay" not in answer["answer"] and answer["status"] in {"answered", "escalated"}


def test_a_noisy_client_is_slowed_and_another_is_not(client):  # noqa: F811
    noisy, _ = new_client(client, "Noisy Hospital", "o@noisy.test")
    quiet, _ = new_client(client, "Still Hospital", "o@still.test")
    sql, agent = client.app.state.agent.deps.sql, client.app.state.agent
    client.portal.call(sql.execute, "domain", "UPDATE live_orgs SET limits=? WHERE org_id=?", ('{"turns_per_min": 6}', noisy))
    loud, calm = patient_of(client, noisy, "p@noisy.test"), patient_of(client, quiet, "p@still.test")
    results = [say(client, loud, "hello there", f"n{i}")["status"] for i in range(8)]
    assert results[:5] == ["answered"] * 5 and "busy" in results
    assert say(client, calm, "hello there")["status"] == "answered"
    urgent = say(client, loud, "I have severe chest pain and cannot breathe", "urgent")
    assert urgent["intent"] == "emergency"  # an emergency never waits

    async def one_place():
        gate = await agent.client_gate._for(quiet)
        gate.running.limit = 1
        async with agent.client_gate.turn(quiet, on_lease_lost=lambda: None) as first:
            async with agent.client_gate.turn(quiet, on_lease_lost=lambda: None) as second:
                return first, second

    assert client.portal.call(one_place) == (True, False)
    used = client.portal.call(sql.fetch, "domain", "SELECT turns FROM org_usage WHERE org_id=?", (noisy,))
    assert used[0]["turns"] == results.count("answered")


@pytest.mark.parametrize("bad", ["", "x"])
def test_an_empty_document_is_refused(client, bad):  # noqa: F811
    _, a = new_client(client, "Empty Doc", f"o@empty{bad}.test")
    assert client.post("/v1/org/documents", headers=a, json={"title": "Empty", "body": bad, "review_by": REVIEW}).status_code == 422
