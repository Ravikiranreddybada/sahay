"""The demo shows the services a client can connect and refuses every key."""

from __future__ import annotations

from test_tenancy import client, login  # noqa: F401 - `client` is a fixture

from sahay.connections.catalog import GROUPS, PROVIDERS

SECRET = "AIza-not-a-real-key-123456"


def test_the_catalogue_is_complete_and_honest():
    assert {p.kind for p in PROVIDERS.values()} == {g.kind for g in GROUPS}
    assert PROVIDERS["abdm"].state == "blocked" and PROVIDERS["abdm"].note


def test_every_group_shows_what_the_demo_uses(client):  # noqa: F811
    _, headers = login(client, "sunrise", "ops")
    body = client.get("/v1/org/connections", headers=headers).json()
    assert body["mode"] == "demo" and all(g["demo"] and g["options"] for g in body["groups"])


def test_a_demo_session_cannot_store_a_key(client):  # noqa: F811
    for persona, code in (("ops", 403), ("U1001", 403)):
        _, headers = login(client, "sunrise", persona)
        r = client.post("/v1/org/connections", headers=headers, json={"provider": "gemini", "secret": SECRET})
        assert r.status_code == code and SECRET not in r.text
    assert client.post("/v1/org/connections", json={"secret": SECRET}).status_code == 401
    rows = client.app.state.agent.deps.sql
    assert SECRET not in str(client.portal.call(rows.fetch, "domain", "SELECT body FROM org_settings", ()))
