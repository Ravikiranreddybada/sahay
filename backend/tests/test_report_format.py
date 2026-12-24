"""The standard format of a report: letterhead, patient identity, number, tables and the sign-off line."""

import argparse
import asyncio
import base64
import re

import pytest
from test_reports import EXPECTED, _report, build, part
from test_tenancy import client, login  # noqa: F401 - `client` is a fixture

from sahay.reports.letterhead import MAX_LOGO_BYTES, Letterhead
from sahay.reports.sections import plain_range, rupees
from sahay.reports.template import DEFAULTS, default_for
from sahay.reports.words import WORDS
from sahay.tenancy import create_org, live
from tests.test_client_records import hospital as hospital  # noqa: F401 - fixture
from tests.test_client_records import linked
from tests.test_live_people import add, sign_in
from tests.test_live_people import client as live_client  # noqa: F401 - fixture

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 40).decode()
HEAD = {"address": "12 Lake Road, Pune 411001", "phone": "020 5550 0100", "registration": "Reg. MH/1234", "signatory": "Dr. A. Sen",
        "signatory_title": "MD Pathology", "signatory_registration": "MMC 0000", "footer": "Open all days", "logo": PNG}


@pytest.mark.parametrize("org", list(EXPECTED))
@pytest.mark.parametrize("reader", ["patient", "doctor"])
@pytest.mark.parametrize("language", ["en", "hi"])
def test_every_table_row_has_one_cell_for_each_column(client, org, reader, language):  # noqa: F811
    _, headers = login(client, org, "ops")
    template = {"sections": EXPECTED[org][1], "reader": reader, "language": language}
    report = build(client, headers, "U1002" if org == "harborline" else "U1001", template)
    filled = [s for s in report["sections"] if s["items"] and s["id"] != "questions"]
    assert filled and all(s["columns"] and all(len(i["cells"]) == len(s["columns"]) for i in s["items"]) for s in filled)
    assert report["basis"] in WORDS[language].values()


def test_a_result_row_names_the_unit_the_range_the_date_and_the_lab(client):  # noqa: F811
    _, headers = login(client, "bluebell", "ops")
    results = part(build(client, headers), "results")
    rows = [dict(zip([c["id"] for c in results["columns"]], i["cells"], strict=True)) for i in results["items"]]
    hba1c = next(r for r in rows if r["test"] == "HbA1c")
    assert (hba1c["result"], hba1c["unit"], hba1c["range"], hba1c["status"]) == ("6.1", "%", "4–5.6", "Above range")
    assert hba1c["lab"] and hba1c["date"]


def test_an_amount_has_no_loose_decimal():
    assert [rupees(x) for x in (62000.0, 48000, 1250.5)] == ["₹62,000", "₹48,000", "₹1,250.50"]


def test_ranges_are_signs_and_not_english_words():
    assert [plain_range(x, "mg/dL") for x in ("below 100 mg/dL", "above 40 mg/dL", "0.7-1.3 mg/dL", None)] == ["≤ 100", "≥ 40", "0.7–1.3", ""]


def test_a_demo_report_names_the_person_and_is_marked_as_a_sample(client):  # noqa: F811
    _, headers = login(client, "sunrise", "ops")
    report = build(client, headers)
    assert report["patient"] == "Ananya Rao" and report["number"] == "SAMPLE"
    assert report["identity"]["id"] == "U1001" and re.fullmatch(r"\d{4}-\d\d-\d\d", report["identity"]["birth_date"])
    assert report["identity"]["sex"] == ""  # the record does not hold it, and nothing is made up
    assert report["letterhead"] == Letterhead().model_dump()  # no invented address, registration or signatory


# ---------------------------------------------------------------- letterhead
def test_a_letterhead_is_printed_on_the_next_report_and_can_be_cleared(client):  # noqa: F811
    _, headers = login(client, "sunrise", "ops")
    assert client.post("/v1/org/reports/letterhead", headers=headers, json=HEAD).status_code == 200
    client.post("/v1/org/reports/template", headers=headers, json={"sections": ["labs"]})
    assert build(client, headers)["letterhead"]["address"] == HEAD["address"]
    client.delete("/v1/org/reports/template", headers=headers)
    assert client.get("/v1/org/reports", headers=headers).json()["letterhead"]["signatory"] == "Dr. A. Sen"
    assert HEAD["address"] not in client.get("/v1/org", headers=headers).text  # it stays out of the profile that a chat turn reads
    _, other = login(client, "sunrise", "ops")
    assert build(client, other)["letterhead"]["address"] == ""
    client.post("/v1/org/reports/letterhead", headers=headers, json={})
    assert build(client, headers)["letterhead"]["address"] == ""


@pytest.mark.parametrize("logo", ["https://x.test/a.png", "data:image/svg+xml;base64,PHN2Zz4=", "data:image/png;base64,AAAA",
                                  "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * MAX_LOGO_BYTES).decode()])
def test_a_logo_must_be_a_small_picture(logo):
    with pytest.raises(ValueError):
        Letterhead(logo=logo)


def test_a_letterhead_line_is_one_plain_line():
    assert Letterhead(address=" 12  Lake\nRoad\x07 ").address == "12 Lake Road"


def test_a_patient_cannot_change_the_letterhead(client):  # noqa: F811
    _, member = login(client, "sunrise")
    assert client.post("/v1/org/reports/letterhead", headers=member, json=HEAD).status_code == 403


# ---------------------------------------------------------------- live clients
def test_a_live_report_has_a_number_that_the_access_record_holds(live_client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(live_client, "Number Hospital")
    report = build(live_client, owner, patient_id)
    assert re.fullmatch(r"NH-\d{8}-[0-9A-F]{8}", report["number"])
    assert report["identity"] == {"id": "p1", "birth_date": "1960-02-03", "sex": "male", "read": True}
    rows = asyncio.run(live_client.app.state.agent.deps.sql.fetch("domain", "SELECT reason FROM access_audit WHERE action='report.open'"))
    assert f"owner {report['number']}" in {r["reason"] for r in rows}
    staff = add(live_client, owner, "s@number.test", "staff")
    assert live_client.post("/v1/org/reports/letterhead", headers=staff, json=HEAD).status_code == 403


NATIONAL = {"system": "urn:national", "value": "999988887777"}
HOSPITAL = {"type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0203", "code": "MR"}]}, "value": "H-77"}


def test_only_a_number_marked_as_the_hospital_number_is_printed(live_client, hospital):  # noqa: F811
    _, owner, _, patient_id = linked(live_client, "Marked Hospital")
    for numbers, printed in (([NATIONAL], "p1"), ([NATIONAL, HOSPITAL], "H-77"), ([HOSPITAL], "H-77"), ([], "p1")):
        hospital.data["Patient"][0]["identifier"] = numbers
        report = build(live_client, owner, patient_id)
        assert report["identity"]["id"] == printed and NATIONAL["value"] not in str(report)


def test_an_identity_that_cannot_be_read_makes_the_report_incomplete(live_client, hospital, monkeypatch):  # noqa: F811
    from sahay.connections.fhir import FhirServer, OutboundError

    _, owner, _, patient_id = linked(live_client, "Blind Hospital")

    def fails(self, ref):
        raise OutboundError("unavailable")
    monkeypatch.setattr(FhirServer, "patient", fails)
    report = build(live_client, owner, patient_id)
    assert report["identity"]["read"] is False and report["complete"] is False


@pytest.mark.parametrize("kind", live.KINDS)
def test_a_live_default_has_only_sections_with_a_source(kind):
    usable = default_for(kind, live.LIVE_TOOLS).sections
    assert set(usable) <= set(DEFAULTS[kind][1].sections) and usable
    if kind == "clinic":
        assert "vaccines" not in usable


def test_a_live_insurer_is_told_that_claims_have_no_source_yet(live_client):  # noqa: F811
    args = argparse.Namespace(name="Cover One", kind="insurance", city="Delhi", owner_email="o@cover.test", owner_name="First Owner")
    _, token = live_client.portal.call(create_org.create, live_client.app.state.agent.deps.sql, args, 3600)
    owner = sign_in(live_client, "o@cover.test")
    live_client.post("/v1/join", headers=owner, json={"token": token})
    claims = [s for s in live_client.get("/v1/org/reports", headers=owner).json()["sections"] if s["id"] in {"claims", "documents", "next_steps"}]
    assert len(claims) == 3 and not any(s["available"] or s["has_source"] for s in claims)


@pytest.mark.parametrize("org, message", [("sunrise", "off"), ("c-000000000000", "no_source")])
async def test_a_section_says_whether_an_agent_or_a_source_is_missing(org, message):
    report = await _report({}, ("claims",), tools=["get_lab_trends"], org_id=org)
    assert report["sections"][0]["message"] == WORDS["en"][message]
