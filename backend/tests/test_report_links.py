"""A report goes out as a link. The link and the birth date open it together, and every open is recorded."""

import asyncio

import pytest

from sahay.connections.outbound import outbound
from sahay.reports import links
from tests.test_client_records import hospital as hospital  # noqa: F401 - fixture
from tests.test_client_records import linked
from tests.test_live_people import add, new_client
from tests.test_live_people import client as client  # noqa: F401 - fixture

BORN = "1960-02-03"


def send(client, headers, patient_id, **more):  # noqa: F811
    return client.post("/v1/org/reports/links", headers=headers, json={"patient": patient_id, "email": "p@home.test", "confirm": True, **more})


def open_it(client, token, born=BORN):  # noqa: F811
    return client.post("/v1/report-links/open", json={"token": token, "birth_date": born})


def test_the_link_and_the_birth_date_open_the_report(client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(client, "Link Hospital")
    made = send(client, owner, patient_id)
    assert made.status_code == 201 and made.json()["email"] == "simulated"  # no provider key in a test
    report = open_it(client, made.json()["token"]).json()
    assert report["patient"] == "Suresh Iyer" and report["data"] == "live" and report["number"].startswith("LH-")
    listed = client.get("/v1/org/reports/links", headers=owner).json()
    assert listed["links"][0]["opened"] == 1 and "token" not in str(listed)
    rows = asyncio.run(client.app.state.agent.deps.sql.fetch("domain", "SELECT action, reason FROM access_audit WHERE subject_id=?", (patient_id,)))
    assert any(r["action"] == "report.open" and report["number"] in r["reason"] and "link:RL-" in r["reason"] for r in rows)


def test_five_wrong_birth_dates_end_the_link(client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(client, "Guess Hospital")
    token = send(client, owner, patient_id).json()["token"]
    assert [open_it(client, token, f"1960-02-1{i}").status_code for i in range(5)] == [403] * 5
    assert open_it(client, token).status_code == 404
    assert client.get("/v1/org/reports/links", headers=owner).json()["links"][0]["locked"] is True


def test_a_dead_record_system_does_not_use_up_the_tries(client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(client, "Slow Hospital")
    token = send(client, owner, patient_id).json()["token"]
    hospital.down = True
    assert {open_it(client, token).status_code for _ in range(6)} == {502}
    hospital.down = False
    outbound()._breakers.clear()  # the pause after three failures is tested in test_outbound
    assert open_it(client, token).status_code == 200


def test_a_removed_link_and_a_link_of_a_person_who_left_do_not_open(client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(client, "Gone Hospital")
    made = send(client, owner, patient_id).json()
    assert client.delete(f"/v1/org/reports/links/{made['link_id']}", headers=owner).status_code == 200
    assert open_it(client, made["token"]).status_code == 404
    staff = add(client, owner, "s@gone.test", "staff")
    token = send(client, staff, patient_id).json()["token"]
    person = next(x for x in client.get("/v1/org/people", headers=owner).json()["people"] if x["role"] == "staff")
    client.delete(f"/v1/org/people/{person['person_id']}", headers=owner)
    assert open_it(client, token).status_code == 404


def test_another_client_cannot_send_see_or_remove_it(client, hospital):  # noqa: F811
    _, owner, patient, patient_id = linked(client, "Mine Hospital")
    made = send(client, owner, patient_id).json()
    _, other = new_client(client, "Other Hospital", "o@other-links.test")
    assert send(client, other, patient_id).status_code == 404
    assert client.get("/v1/org/reports/links", headers=other).json()["links"] == []
    assert client.delete(f"/v1/org/reports/links/{made['link_id']}", headers=other).status_code == 404
    assert send(client, patient, patient_id).status_code == 403  # a patient has no console


@pytest.mark.parametrize("change", [{"confirm": False}, {"email": "a@x.test,b@x.test"}])
def test_a_send_needs_a_confirmation_and_one_address(client, hospital, change):  # noqa: F811
    _, owner = new_client(client, "Form Hospital", f"o{len(str(change))}@form.test")
    assert send(client, owner, "PT-000", **change).status_code == 422


def test_without_a_full_birth_date_there_is_no_link(client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(client, "Year Hospital")
    hospital.data["Patient"][0]["birthDate"] = "1960"
    assert send(client, owner, patient_id).status_code == 409


def test_an_invitation_can_be_sent_by_email(client):  # noqa: F811
    _, owner = new_client(client, "Mail Hospital", "o@mail.test")
    person = {"email": "x@mail.test", "name": "X Y", "role": "staff"}
    assert client.post("/v1/org/people/invitations", headers=owner, json=person).json()["email"] == "off"
    made = client.post("/v1/org/people/invitations", headers=owner, json={**person, "send": True}).json()
    assert made["email"] == "simulated" and made["token"]
    assert client.get("/v1/org/people", headers=owner).json()["email_ready"] is False


def test_a_link_goes_away_with_the_patient_and_old_links_are_cleared(client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(client, "Unlink Hospital")
    token = send(client, owner, patient_id).json()["token"]
    sql = client.app.state.agent.deps.sql

    async def old_links():
        await sql.execute("domain", "INSERT INTO report_links (link_id, org_id, token_hash, patient_id, template, sent_to, created_by, created_at, expires_at) "
                                    "VALUES ('RL-old','c-x','h','p','{}','a','b',1,2)", ())
        return await links.purge_old(sql)
    assert asyncio.run(old_links()) == 1
    assert client.delete(f"/v1/org/patients/{patient_id}", headers=owner).status_code == 200
    assert open_it(client, token).status_code == 404
