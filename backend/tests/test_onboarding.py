"""A new demo account can be filled with sample records, or have family added."""

from datetime import date, timedelta

from tests.test_phase_e_access import client as client  # noqa: F401  (the demo-mode app fixture)


def _signup(client, email="new@example.test"):
    r = client.post("/v1/auth/dev-signup", json={"name": "Test Person", "email": email, "password": "password-123", "city": "Bangalore"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_sample_records_are_copied_once_and_work(client):
    h = _signup(client)
    assert client.post("/v1/me/sample-records", headers=h).status_code == 200
    assert client.post("/v1/me/sample-records", headers=h).status_code == 409
    members = client.get("/v1/health/members", headers=h).json()["members"]
    assert {m["relation"] for m in members} == {"self", "father"}
    r = client.post("/v1/chat", headers=h, json={"message": "Where is my order ORD-1042?", "thread_id": "o1"}).json()
    assert "ORD-1042" in r["answer"]


def test_family_members_are_added_with_their_limits(client):
    h = _signup(client, "fam@example.test")
    born = (date.today() - timedelta(days=60)).isoformat()
    child = {"name": "Meera", "relation": "child", "born": born}
    assert client.post("/v1/me/family", headers=h, json=child).status_code == 200
    assert client.post("/v1/me/family", headers=h, json=child).status_code == 409
    assert client.post("/v1/me/family", headers=h, json={"name": "Old", "relation": "child", "born": "1990-01-01"}).status_code == 422
    assert client.post("/v1/me/family", headers=h, json={"name": "Ravi", "relation": "father", "born": "1960-01-01"}).status_code == 200
    father = client.get("/v1/health/members", headers=h).json()["members"]
    assert any(m["relation"] == "father" and m["consent"] == "none" for m in father)
    r = client.post("/v1/chat", headers=h, json={"message": "when is Meera's next vaccine due?", "thread_id": "v1"}).json()
    assert "dose" in r["answer"]


def test_a_shared_demo_family_cannot_be_onboarded(client):
    from tests.test_phase_e_access import login

    _, h = login(client, "U1001")
    assert client.post("/v1/me/sample-records", headers=h).status_code == 400
