"""Medicine reminders: set only with a yes, only under consent, own reminders only, in export and erasure."""

import tempfile

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from sahay.health import med_reminders
from tests.test_phase_e_access import login

URL = "/v1/me/med-reminders"


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-med-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    mp.setenv("SAHAY_RATE_LIMIT_PER_MIN", "1000")
    mp.setenv("SAHAY_IP_RATE_LIMIT_PER_MIN", "1000")
    get_settings.cache_clear()
    from sahay.main import create_app

    with TestClient(create_app(get_settings())) as c:
        yield c
    mp.undo()
    get_settings.cache_clear()


def member(client, persona="U1001"):
    return login(client, persona)[1]


def medicine(client, headers, who=None):
    shown = client.get("/v1/health/overview", headers=headers, params={"member": who} if who else {}).json()
    return shown["medications"]["medications"][0]["name"]


def test_a_reminder_needs_a_yes_and_a_listed_medicine(client):
    h = member(client)
    name = medicine(client, h, "father")
    body = {"member": "father", "medicine": name, "times": ["08:00"]}
    assert client.post(URL, headers=h, json=body).status_code == 422
    assert client.post(URL, headers=h, json={**body, "confirm": False}).status_code == 422
    assert client.post(URL, headers=h, json={**body, "medicine": "Nothingol", "confirm": True}).status_code == 404
    assert client.post(URL, headers=h, json={**body, "times": ["25:00"], "confirm": True}).status_code == 422
    assert client.post(URL, headers=h, json={**body, "refill_on": "2001-01-01", "confirm": True}).status_code == 422
    assert client.get(URL, headers=h, params={"member": "father"}).json()["reminders"] == []


def test_set_log_refill_and_remove(client):
    h = member(client)
    name = medicine(client, h, "father")
    soon = med_reminders.now().date().isoformat()
    body = {"member": "father", "medicine": name, "times": ["20:00", "00:00"], "refill_on": soon, "confirm": True}
    first = client.post(URL, headers=h, json=body).json()["id"]
    again = client.post(URL, headers=h, json={**body, "times": ["00:00", "23:59"]}).json()["id"]
    [row] = client.get(URL, headers=h, params={"member": "father"}).json()["reminders"]
    assert row["id"] == again != first and row["refill_due"] and [d["time"] for d in row["today"]] == ["00:00", "23:59"]
    assert row["today"][0]["status"] == "due"
    assert client.post(f"{URL}/{again}/doses", headers=h, json={"time": "12:00", "status": "taken"}).status_code == 404
    for status in ("skipped", "taken"):  # the last answer counts
        assert client.post(f"{URL}/{again}/doses", headers=h, json={"time": "00:00", "status": status}).status_code == 200
    assert client.get(URL, headers=h, params={"member": "father"}).json()["reminders"][0]["today"][0]["status"] == "taken"

    other = member(client, "U1002")
    assert client.post(f"{URL}/{again}/doses", headers=other, json={"time": "00:00", "status": "skipped"}).status_code == 404
    assert client.delete(f"{URL}/{again}", headers=other).status_code == 404
    assert client.delete(f"{URL}/{again}", headers=h).status_code == 200


def test_expired_consent_closes_reading_and_setting(client):
    h = member(client, "U1003")
    assert client.get(URL, headers=h, params={"member": "mother"}).status_code == 403
    body = {"member": "mother", "medicine": "Metformin", "times": ["08:00"], "confirm": True}
    assert client.post(URL, headers=h, json=body).status_code == 403


def test_reminders_are_exported_and_erased(client):
    h = member(client)
    name = medicine(client, h, "father")
    body = {"member": "father", "medicine": name, "times": ["09:00"], "confirm": True}
    assert client.post(URL, headers=h, json=body).status_code == 200
    assert client.get("/v1/me/data", headers=h).json()["stores"]["medicine_reminders"]["schedules"][0]["medicine"] == name
    assert client.delete("/v1/me/history", headers=h).status_code == 200
    assert client.get(URL, headers=h, params={"member": "father"}).json()["reminders"] == []
