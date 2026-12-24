"""A live client's own record system gives the facts for a chat answer and for a report."""

import asyncio
import json
import time

import httpx
import pytest

from sahay.connections import fhir
from sahay.connections.outbound import Outbound, OutboundError, set_outbound
from sahay.connections.store import Connection
from sahay.health.fhir_rows import appointment_rows, lab_rows, medicine_rows
from tests.fhir_server import BASE, CONFIG, PEM, TOKEN, FhirFake, lab, medicine, visit
from tests.test_client_connections import connect, say
from tests.test_live_people import add, new_client, sign_in
from tests.test_live_people import client as client  # noqa: F401 - fixture


@pytest.fixture
def hospital():
    fake = FhirFake()
    set_outbound(Outbound(lambda host, port: ("93.184.216.34",), httpx.MockTransport(fake)))
    fhir._tokens.clear()
    yield fake
    set_outbound(None)


def linked(client, name, number="MRN-1"):  # noqa: F811
    """A client with its record system, one confirmed patient, and that patient's own sign-in."""
    short = name.split()[0].lower()
    org_id, owner = new_client(client, name, f"o@{short}.test")
    made = connect(client, owner, "fhir", PEM, **CONFIG)
    assert made["last4"] == "" and made["has_key"] is True  # a private key is saved without a visible ending
    found = client.post("/v1/org/patients/find", headers=owner, json={"number": number}).json()["matches"]
    made = client.post("/v1/org/patients", headers=owner, json={"record_ref": found[0]["record_ref"], "confirm": True}).json()
    link = client.post(f"/v1/org/patients/{made['patient_id']}/invitation", headers=owner, json={"email": f"p@{short}.test"}).json()
    patient = sign_in(client, f"p@{short}.test")
    assert client.post("/v1/join", headers=patient, json={"token": link["token"]}).status_code == 200
    assert client.get("/v1/org", headers=patient).json()["role"] == "patient"  # the web opens the patient's page by this name
    return org_id, owner, patient, made["patient_id"]


def test_a_chat_answer_and_a_report_come_from_the_hospital_with_source_and_time(client, hospital):  # noqa: F811
    check_records(client, "Record Hospital")


def check_records(client, name):  # noqa: F811 - also run on a locked PostgreSQL
    _, owner, patient, patient_id = linked(client, name)
    answer = say(client, patient, "What medicines am I taking?")["answer"]
    assert "Plavix 75 mg tablet" in answer and "Warfarin" not in answer and "records.test" in answer
    report = client.post("/v1/org/reports/build", headers=owner, json={"patient": patient_id}).json()
    assert (report["patient"], report["data"], report["complete"]) == ("Suresh Iyer", "live", True)
    sections = {s["id"]: s for s in report["sections"]}
    assert {i["label"] for i in sections["medicines"]["items"]} == {"Omeprazole 20 mg capsule", "Plavix 75 mg tablet"}
    assert all(s["read_from"][0].startswith("records.test, ") for s in report["sections"] if s["state"] == "ready")
    assert sections["appointment"]["items"][0]["value"] == "5 Jan 2099, 10:00"  # UTC in the record, India time on the page


def test_without_a_medicine_source_nothing_is_called_checked(client, hospital):  # noqa: F811
    _, owner, patient, patient_id = linked(client, "Plain Hospital")
    overview = client.get("/v1/health/overview", headers=patient).json()["medications"]
    assert overview["interactions"] == [] and overview["interaction_coverage"] == "unknown"
    assert "No medicine source is connected" in overview["note"]  # the demo table knows this pair; a client must not get it
    report = client.post("/v1/org/reports/build", headers=owner, json={"patient": patient_id}).json()
    interactions = next(s for s in report["sections"] if s["id"] == "interactions")
    assert "does not mean" in interactions["message"] and any("unknown" in n for n in interactions["notes"])


def test_a_dead_record_system_is_shown_as_unread_and_not_as_empty(client, hospital):  # noqa: F811
    _, owner, patient, patient_id = linked(client, "Dead Hospital")
    hospital.down = True
    overview = client.get("/v1/health/overview", headers=patient).json()
    assert "did not answer" in overview["medications"]["error"] and "private words" not in json.dumps(overview)
    report = client.post("/v1/org/reports/build", headers=owner, json={"patient": patient_id}).json()
    assert report["complete"] is False
    assert {s["state"] for s in report["sections"]} == {"unavailable"}
    hub = client.app.state.agent.deps.hub
    assert hub._breakers["health_records"].state == "closed"  # the other clients keep their tools


@pytest.mark.parametrize("text", ["What medicines am I taking?", "Show my HbA1c over time", "Show my appointments"])
def test_one_turn_asks_a_dead_system_once(client, hospital, text):  # noqa: F811
    """Each read of a dead system can take 8 seconds, so a second read in the same turn doubles the wait."""
    _, _, patient, _ = linked(client, f"Once{len(text)} Hospital")
    fhir._tokens.clear()
    hospital.asked.clear()
    hospital.down = True
    assert "did not answer" in say(client, patient, text)["answer"]
    assert len(hospital.asked) == 1


def test_one_client_cannot_take_all_the_call_places(client):  # noqa: F811
    from sahay.mcp_servers.hub import CLIENT_CALLS
    from sahay.store.tenant import org_scope
    hub = client.app.state.agent.deps.hub

    class Slow:
        running = most = 0

        async def call_tool(self, *_, **__):
            Slow.running += 1
            Slow.most = max(Slow.most, Slow.running)
            try:
                await asyncio.sleep(0.05)
            finally:
                Slow.running -= 1

    async def run():
        real, hub.clients = hub.clients, {"health_records": Slow()}
        try:
            with org_scope("c-slow"):
                _, own = hub._guards("health_records")
                await asyncio.gather(*(hub._send("health_records", "t", {}, own) for _ in range(40)))
        finally:
            hub.clients = real

    client.portal.call(run)
    assert Slow.most == CLIENT_CALLS


def test_a_record_of_another_person_is_not_shown(client, hospital):  # noqa: F811
    _, _, patient, _ = linked(client, "Leak Hospital")
    hospital.leak = [medicine("m9", "Digoxin 0.25 mg", patient="p2")]
    found = client.get("/v1/health/overview", headers=patient).json()["medications"]
    assert "Digoxin" not in json.dumps(found) and found["record_source"]["complete"] is False


def test_one_client_cannot_use_the_patients_of_another(client, hospital):  # noqa: F811
    _, _, _, patient_id = linked(client, "Mine Hospital")
    _, other, other_patient, _ = linked(client, "Other Hospital", "MRN-2")
    assert client.post("/v1/org/reports/build", headers=other, json={"patient": patient_id}).status_code == 404
    assert client.post(f"/v1/org/patients/{patient_id}/invitation", headers=other, json={"email": "x@y.test"}).status_code == 404
    assert client.delete(f"/v1/org/patients/{patient_id}", headers=other).status_code == 404
    assert "Warfarin" in json.dumps(client.get("/v1/health/overview", headers=other_patient).json()["medications"])


def test_a_patient_is_found_by_number_only_and_each_look_is_recorded(client, hospital):  # noqa: F811
    _, owner, patient, patient_id = linked(client, "Match Hospital")
    assert client.post("/v1/org/patients/find", headers=owner, json={"number": "Suresh Iyer"}).status_code == 422
    assert client.post("/v1/org/patients/find", headers=owner, json={"number": "MRN-9"}).json() == {"matches": []}
    assert client.post("/v1/org/patients", headers=owner, json={"record_ref": "p1"}).status_code == 422  # not confirmed
    assert client.post("/v1/org/patients/find", headers=patient, json={"number": "MRN-1"}).status_code in {403, 404}
    assert client.post("/v1/org/reports/build", headers=patient, json={"patient": patient_id}).status_code in {403, 404}
    client.post("/v1/org/reports/build", headers=owner, json={"patient": patient_id})
    rows = asyncio.run(client.app.state.agent.deps.sql.fetch("domain", "SELECT action FROM access_audit"))
    assert {"patient.find", "patient.link", "report.open"} <= {r["action"] for r in rows}


def test_a_new_key_for_the_same_system_keeps_the_patients(client, hospital):  # noqa: F811
    _, owner, patient, _ = linked(client, "Rotate Hospital")
    old = client.get("/v1/org/connections", headers=owner).json()["connections"][0]["id"]
    connect(client, owner, "fhir", PEM, **CONFIG)
    client.delete(f"/v1/org/connections/{old}", headers=owner)
    assert "medications" in client.get("/v1/health/overview", headers=patient).json()["medications"]


def test_removing_the_patient_ends_the_sign_in(client, hospital):  # noqa: F811
    _, owner, patient, patient_id = linked(client, "Gone Hospital")
    assert client.delete(f"/v1/org/patients/{patient_id}", headers=owner).status_code == 200
    assert client.get("/v1/health/overview", headers=patient).status_code in {401, 403, 404}


def test_a_refill_request_reaches_the_staff_with_the_patient_name(client, hospital):  # noqa: F811
    org_id, owner, patient, _ = linked(client, "Refill Hospital")
    staff = add(client, owner, "s@refill.test", "staff")
    asked = say(client, patient, "Please refill my Plavix 75 mg tablet")
    assert asked["status"] == "needs_confirmation"
    done = client.post("/v1/chat/confirm", headers=patient, json={"thread_id": "t", "approved": True}).json()
    queue = client.get("/v1/org/queue", headers=staff).json()["refills"]
    assert queue and queue[0]["patient"] == "Suresh Iyer", (asked["answer"], done["answer"])
    url = f"/v1/org/queue/refills/{queue[0]['request_id']}"
    assert client.post(url, headers=staff, json={"decision": "supplied"}).json()["status"] == "supplied"
    assert client.post(url, headers=staff, json={"decision": "supplied"}).status_code == 404


def test_a_live_patient_cannot_upload_or_open_a_public_link(client, hospital):  # noqa: F811
    _, _, patient, _ = linked(client, "Closed Hospital")
    assert client.post("/v1/me/briefs", headers=patient, json={"days": 1, "confirm": True}).status_code == 403
    assert client.get("/v1/me/fhir", headers=patient).status_code == 403
    assert client.post("/v1/health/documents/draft", headers=patient, files={"file": ("a.pdf", b"%PDF-1.4")}).status_code == 403


@pytest.mark.parametrize("change", [{"base_url": "http://records.test"}, {"base_url": "https://records.test?x=1"}, {"token_url": ""},
                                    {"client_id": "a b"}, {"scopes": "write"}])
def test_a_wrong_form_is_refused_without_repeating_the_key(client, hospital, change):  # noqa: F811
    _, owner = new_client(client, "Form Hospital", f"o{abs(hash(str(change)))}@form.test")
    r = client.post("/v1/org/connections", headers=owner, json={"provider": "fhir", "secret": PEM, "config": {**CONFIG, **change}})
    assert r.status_code == 422 and "PRIVATE KEY" not in r.text
    r = client.post("/v1/org/connections", headers=owner, json={"provider": "fhir", "secret": "not a key", "config": CONFIG})
    assert r.status_code == 422 and "private key" in r.json()["detail"]


# ------------------------------------------------------------------ the reader and the rows
def server(handler, seconds=5.0):
    fhir._tokens.clear()
    conn = Connection("CN-1", "c-1", "records", "fhir", CONFIG, "", "", True, 1, "passed", "", None, 0.0)
    return fhir.FhirServer(conn, PEM, Outbound(lambda h, p: ("93.184.216.34",), httpx.MockTransport(handler)), time.monotonic() + seconds)


@pytest.mark.parametrize("url", ["https://evil.test/r4/x?page=2", "https://records.test/other?page=2", "https://records.test/r4/../x",
                                 "http://records.test/r4/x"])
def test_the_token_never_follows_a_next_page_to_another_place(url):
    fake, hosts = FhirFake(), []

    def handler(request):
        hosts.append(request.headers["host"])
        reply = fake(request)
        if "MedicationRequest" in request.url.path:
            return httpx.Response(200, json={**json.loads(reply.content), "link": [{"relation": "next", "url": url}]})
        return reply

    with pytest.raises(OutboundError):
        server(handler).medicines("p1")
    assert set(hosts) == {"sign-in.test", "records.test"}


def test_pages_are_followed_and_a_cut_list_is_marked():
    fake = FhirFake()

    def handler(request):
        reply = fake(request)
        if "MedicationRequest" not in request.url.path:
            return reply
        return httpx.Response(200, json={**json.loads(reply.content), "link": [{"relation": "next", "url": f"{BASE}/MedicationRequest?patient=p1&page=2"}]})

    found = server(handler).medicines("p1")
    assert found.complete is False and len(found.resources) == 2 * fhir.MAX_PAGES
    assert fake.tokens == 1 and fake.asked[0] == f"POST {TOKEN.removeprefix('https://')}"


def test_a_medicine_that_must_not_be_given_is_not_listed_and_a_held_one_is_marked():
    rows, check = medicine_rows([
        medicine("1", "A"), medicine("2", "B", doNotPerform=True), medicine("3", "C", status="on-hold"), medicine("4", "D", status="stopped"),
        medicine("5", "E", status="entered-in-error"), medicine("6", "F", intent="proposal"), medicine("7", "G", modifierExtension=[{"url": "x"}]),
        medicine("8", "A", authoredOn="2026-01-01"),
        {**medicine("9", ""), "medicationCodeableConcept": None, "medicationReference": {"reference": "Medication/x"}},
        {"resourceType": "Medication", "id": "x", "code": {"text": "H"}},
        {**medicine("10", ""), "medicationCodeableConcept": None}])
    assert {r["name"]: r["status"] for r in rows} == {"A": "active", "D": "stopped", "H": "active", "A medicine without a readable name": "active"}
    assert next(r for r in rows if r["name"] == "A")["started_on"] == "2026-01-01"  # a renewal is one line
    assert check == ["C (on hold)", "G (status not known)"]


def test_a_result_that_is_not_certain_is_shown_as_written_and_not_compared():
    rows, other = lab_rows([
        lab("1", "4548-4", 53, "mmol/mol", "2026-01-01", high=39), lab("2", "2345-7", 180, "mg/dL", "2026-01-02"),  # any glucose, not fasting
        lab("3", "3016-3", 0.01, "mIU/L", "2026-01-03", valueQuantity={"value": 0.01, "unit": "mIU/L", "comparator": "<"}),
        lab("4", "2160-0", 1.1, "mg/dL", "2026-01-04", status="preliminary"), lab("5", "4548-4", 7, "furlongs", "2026-01-05"),
        lab("6", "4548-4", 9, "%", "2026-01-06", status="entered-in-error"), lab("7", "3016-3", 3.1, "m[IU]/L", "2026-01-07")])
    assert [(r["analyte"], r["value"]) for r in rows] == [("hba1c", 53.0), ("tsh", 3.1)]
    assert rows[0]["ref_high"] == pytest.approx(5.7, abs=0.1)  # the range is moved to the same unit as the trend
    assert [o["value"] for o in other] == ["7 furlongs", "1.1 mg/dL (not final)", "<0.01 mIU/L", "180 mg/dL"]


def test_a_result_without_a_range_is_not_called_normal():
    from sahay.health.labs import trend
    rows, _ = lab_rows([lab("1", "4548-4", 11.0, "%", "2026-01-01")])
    assert trend("hba1c", rows)["latest_flag"] == "no_range"


def test_only_coming_visits_are_listed():
    rows = appointment_rows([visit("1", "2099-01-05T10:00:00+05:30"), visit("2", "2099-01-01T10:00:00+05:30", status="cancelled")])
    assert [(r["doctor"], r["time"], r["mode"]) for r in rows] == [("Dr Rao", "2099-01-05 10:00", "Block B")]
