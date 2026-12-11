"""Visit-brief links: made only with a yes and under consent; they expire, can be revoked, and every open is recorded."""

import tempfile

import pytest
from fastapi.testclient import TestClient

from sahay.api import brief_share_routes
from sahay.config import get_settings
from tests.test_phase_e_access import login

URL = "/v1/me/briefs"


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-brief-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    mp.setenv("SAHAY_RATE_LIMIT_PER_MIN", "1000")
    mp.setenv("SAHAY_IP_RATE_LIMIT_PER_MIN", "1000")
    get_settings.cache_clear()
    from sahay.main import create_app

    with TestClient(create_app(get_settings())) as c:
        yield c
    mp.undo()
    get_settings.cache_clear()


def make(client, headers, member="father", days=1):
    return client.post(URL, headers=headers, json={"member": member, "days": days, "confirm": True})


def opened(client, token):
    return client.post("/v1/briefs/open", json={"token": token})


def test_a_link_opens_without_sign_in_and_is_recorded(client):
    _, h = login(client, "U1001")
    assert client.post(URL, headers=h, json={"member": "father"}).status_code == 422
    assert make(client, h, days=30).status_code == 422
    link = make(client, h).json()
    shown = opened(client, link["token"])
    assert shown.status_code == 200 and shown.json()["brief"]["relation"] == "father" and shown.json()["brief"]["medications"]
    assert client.get(URL, headers=h).json()["links"][0]["opened"] == 1
    export = client.get("/v1/me/data", headers=h).json()["stores"]
    assert "brief_opened" in str(export["access_audit"]) and export["brief_links"][0]["member"] == "father"
    assert link["token"] not in str(export)
    assert opened(client, "x" * 40).status_code == 404


def test_only_the_owner_revokes_and_a_revoked_or_expired_link_is_gone(client, monkeypatch):
    _, h = login(client, "U1001")
    _, other = login(client, "U1002")
    link = make(client, h).json()
    assert client.delete(f"{URL}/{link['id']}", headers=other).status_code == 404
    assert client.delete(f"{URL}/{link['id']}", headers=h).status_code == 200
    assert opened(client, link["token"]).status_code == 404
    short = make(client, h).json()
    real = brief_share_routes.time.time
    monkeypatch.setattr(brief_share_routes.time, "time", lambda: real() + 2 * 86400)
    assert opened(client, short["token"]).status_code == 404


def test_no_link_without_consent_and_a_link_dies_with_it(client):
    _, expired = login(client, "U1003")
    assert make(client, expired, member="mother").status_code == 403
    _, h = login(client, "U1001")
    link = make(client, h).json()
    consents = client.get("/v1/consents", headers=h).json()
    [member_id] = [m["member_id"] for m in consents["members"] if m["relation"] == "father"]
    father = next(c for c in consents["consents"] if c["member_id"] == member_id and not c["revoked"])
    done = client.post(f"/v1/consents/{father['consent_id']}/revoke", headers=h)
    assert done.status_code == 200, done.text
    assert opened(client, link["token"]).status_code == 404


def test_erasure_removes_the_links(client):
    _, h = login(client, "U1002")
    link = make(client, h, member="self").json()
    assert client.delete("/v1/me/history", headers=h).status_code == 200
    assert opened(client, link["token"]).status_code == 404
