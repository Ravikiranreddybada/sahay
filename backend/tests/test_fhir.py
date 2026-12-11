"""FHIR R4: a person's own records go out, medicines and lab values come back in only after review."""

import json
import tempfile

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from sahay.health.fhir import parse_bundle
from tests.test_phase_e_access import login

BUNDLE = {"resourceType": "Bundle", "type": "collection", "entry": [
    {"resource": {"resourceType": "MedicationStatement", "status": "active", "subject": {"reference": "Patient/1"},
                  "medicationCodeableConcept": {"coding": [{"display": "Dolo 650"}]}, "dosage": [{"text": "twice a day"}]}},
    {"resource": {"resourceType": "MedicationStatement", "status": "stopped", "medicationCodeableConcept": {"text": "Old one"}}},
    {"resource": {"resourceType": "Observation", "status": "final", "code": {"text": "HbA1c"}, "effectiveDateTime": "2026-05-01T09:00:00Z",
                  "valueQuantity": {"value": 6.1, "unit": "%"}, "referenceRange": [{"low": {"value": 4}, "high": {"value": 5.7}}]}},
    {"resource": {"resourceType": "Observation", "status": "final", "code": {"text": "Broken"}, "valueQuantity": {"value": "high"}}},
    {"resource": {"resourceType": "Patient", "name": [{"text": "Someone"}]}},
]}


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-fhir-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    mp.setenv("SAHAY_RATE_LIMIT_PER_MIN", "1000")
    mp.setenv("SAHAY_IP_RATE_LIMIT_PER_MIN", "1000")
    get_settings.cache_clear()
    from sahay.main import create_app

    with TestClient(create_app(get_settings())) as c:
        yield c
    mp.undo()
    get_settings.cache_clear()


def upload(client, headers, data, kind="application/fhir+json"):
    return client.post("/v1/health/documents/draft", headers=headers, files={"file": ("records.json", data, kind)})


def test_parsing_keeps_current_medicines_and_numeric_results():
    found = parse_bundle(json.dumps(BUNDLE).encode())
    assert [(m.name, m.frequency) for m in found.medicines] == [("Dolo 650", "twice a day")]
    [lab] = found.results
    assert (lab.test, lab.value, lab.unit, lab.ref_high, lab.date) == ("HbA1c", 6.1, "%", 5.7, "2026-05-01")


@pytest.mark.parametrize("data", [b"not json", b"[]", b'{"resourceType": "Patient"}', b'{"resourceType": "Bundle", "entry": []}',
                                  b'{"resourceType":"Bundle","entry":' + b"[" * 100_000])
def test_anything_else_is_refused(data):
    with pytest.raises(ValueError):
        parse_bundle(data)


def test_export_holds_own_records_and_children_but_not_relatives(client):
    _, h = login(client, "U1001")
    bundle = client.get("/v1/me/fhir", headers=h)
    assert bundle.status_code == 200 and "attachment" in bundle.headers["content-disposition"]
    text = bundle.text
    assert bundle.json()["resourceType"] == "Bundle" and "Aarav" in text and "Venkat" not in text and "Ecosprin" not in text


def test_a_bundle_is_reviewed_before_it_is_saved_and_then_comes_back_out(client):
    _, h = login(client, "U1002")
    draft = upload(client, h, json.dumps(BUNDLE))
    assert draft.status_code == 200, draft.text
    rows = draft.json()["rows"]
    assert "Dolo 650" not in client.get("/v1/me/fhir", headers=h).text  # nothing saved yet
    done = client.post("/v1/health/documents/confirm", headers=h,
                       json={"document_id": draft.json()["id"], "medicines": rows["medicines"], "results": rows["results"]})
    assert done.status_code == 200 and done.json()["medicines_saved"] == 1
    again = parse_bundle(client.get("/v1/me/fhir", headers=h).content)
    assert "Dolo 650" in [m.name for m in again.medicines] and 6.1 in [r.value for r in again.results]
    assert upload(client, h, b'{"hello": "world"}', "application/json").status_code == 400
