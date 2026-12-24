"""Reports: the default of each organisation type, the choices, the locked parts and honest gaps."""

from __future__ import annotations

import pytest
from test_tenancy import book, client, login  # noqa: F401 - `client` is a fixture

from sahay.mcp_servers.hub import ToolResult
from sahay.reports.build import build_report
from sahay.reports.sections import SECTIONS
from sahay.reports.template import DEFAULTS, Template, chosen, default_for
from sahay.reports.words import WORDS
from sahay.tenancy.catalog import AGENTS, ORGS, tools_of

EXPECTED = {
    "sunrise": ("Visit summary", ["appointment", "medicines", "interactions", "labs", "questions"]),
    "greenleaf": ("Family visit summary", ["appointment", "medicines", "vaccines", "questions"]),
    "bluebell": ("Lab trend report", ["results"]),
    "harborline": ("Claim summary", ["claims", "documents", "next_steps"]),
}


def build(client, headers, patient="U1001", template=None):  # noqa: F811
    r = client.post("/v1/org/reports/build", headers=headers, json={"patient": patient, "template": template})
    assert r.status_code == 200, r.text
    return r.json()


def part(report, section):
    return next(s for s in report["sections"] if s["id"] == section)


# ---------------------------------------------------------------- the words and the blocks
def test_every_language_has_the_same_words():
    assert set(WORDS["en"]) == set(WORDS["hi"])
    for section in SECTIONS:
        assert {section, f"none_{section}"} <= set(WORDS["en"])


def test_every_organisation_type_has_a_default_its_agents_can_fill():
    for org in ORGS.values():
        for section in DEFAULTS[org.kind][1].sections:
            assert set(SECTIONS[section].tools) & tools_of(org.agents), (org.id, section)


def test_every_section_reads_only_tools_that_exist():
    assert {t for s in SECTIONS.values() for t in s.tools} <= tools_of(tuple(AGENTS))


@pytest.mark.parametrize("bad", [{"sections": []}, {"sections": ["diagnosis"]}, {"sections": ["labs", "labs"]},
                                 {"sections": ["labs"], "language": "xx"}, {"sections": ["labs"], "prompt": "say it is safe"}])
def test_a_template_refuses_what_it_does_not_know(bad):
    with pytest.raises(ValueError):
        Template.model_validate(bad)


def test_a_saved_template_with_a_removed_section_falls_back_to_the_default():
    assert chosen("clinic", {"sections": ["removed"]}) == default_for("clinic")


# ---------------------------------------------------------------- each organisation
@pytest.mark.parametrize("org", list(EXPECTED))
def test_the_default_report_works_with_no_key(client, org):  # noqa: F811
    _, headers = login(client, org, "ops")
    report = build(client, headers, "U1002" if org == "harborline" else "U1001")
    title, sections = EXPECTED[org]
    assert report["title"] == title and [s["id"] for s in report["sections"]] == sections
    assert report["complete"] and report["data"] == "demo"
    assert report["patient"] and report["made_at"] and report["sources"] and "112" in report["safety"]


def test_the_hospital_report_states_the_gap_in_interaction_data(client):  # noqa: F811
    _, headers = login(client, "sunrise", "ops")
    found = part(build(client, headers), "interactions")
    assert found["state"] == "empty" and "does not mean" in found["message"]
    assert any("unknown" in n for n in found["notes"])


def test_the_diagnostics_report_shows_both_labs_and_the_conversion(client):  # noqa: F811
    _, headers = login(client, "bluebell", "ops")
    report = build(client, headers, template={"sections": ["results"], "reader": "doctor"})
    vitamin = next(i for i in part(report, "results")["items"] if i["label"].startswith("Vitamin D"))
    assert len(vitamin["points"]) == 2 and any("75 nmol/L" in d for d in vitamin["details"])


def test_the_claim_report_lists_each_missing_document(client):  # noqa: F811
    _, headers = login(client, "harborline", "ops")
    report = build(client, headers, "U1002")
    assert [i["label"] for i in part(report, "documents")["items"]] == ["Final bill with itemised break-up", "Lens invoice"]
    assert part(report, "next_steps")["items"][0]["value"] == "Send the missing documents."


def test_a_booking_made_in_the_chat_is_in_the_next_report(client):  # noqa: F811
    session, member = login(client, "sunrise")
    _, console = login(client, "sunrise", "ops", session["visitor"])
    book(client, member, "S-201", "report-booking")
    assert part(build(client, console), "appointment")["items"][0]["label"] == "Dr. Ishaan Varma"
    _, other = login(client, "sunrise", "ops")  # another visitor does not see it
    assert part(build(client, other), "appointment")["state"] == "empty"


# ---------------------------------------------------------------- choices
def test_a_saved_choice_changes_the_next_report_and_undo_restores_the_default(client):  # noqa: F811
    _, headers = login(client, "sunrise", "ops")
    choice = {"sections": ["labs", "medicines"], "language": "hi", "reader": "doctor"}
    assert client.post("/v1/org/reports/template", headers=headers, json=choice).status_code == 200
    now = client.get("/v1/org/reports", headers=headers).json()
    assert now["template"] == choice and now["customised"]
    report = build(client, headers)
    assert [s["id"] for s in report["sections"]] == ["labs", "medicines"]
    assert report["title"] == WORDS["hi"]["visit_summary"] and report["safety"] == WORDS["hi"]["safety"]
    assert WORDS["hi"]["no_interactions_section"] in part(report, "medicines")["notes"]
    assert client.get("/v1/org", headers=headers).json()["accent"] == "teal"  # the other settings stay

    client.delete("/v1/org/reports/template", headers=headers)
    assert [s["id"] for s in build(client, headers)["sections"]] == EXPECTED["sunrise"][1]


def test_a_preview_is_not_saved(client):  # noqa: F811
    _, headers = login(client, "greenleaf", "ops")
    build(client, headers, template={"sections": ["vaccines"]})
    assert not client.get("/v1/org/reports", headers=headers).json()["customised"]


def test_a_section_whose_agent_is_off_says_so(client):  # noqa: F811
    _, headers = login(client, "sunrise", "ops")
    client.post("/v1/org/settings", headers=headers, json={"agents": ["appointments"]})
    report = build(client, headers)
    assert part(report, "medicines")["state"] == "off" and not part(report, "medicines")["items"]
    assert not report["complete"]
    options = {s["id"]: s["available"] for s in client.get("/v1/org/reports", headers=headers).json()["sections"]}
    assert options["appointment"] and not options["medicines"]


def test_only_the_console_can_open_reports_and_only_for_demo_patients(client):  # noqa: F811
    _, member = login(client, "sunrise")
    assert client.get("/v1/org/reports", headers=member).status_code == 403
    assert client.post("/v1/org/reports/build", headers=member, json={"patient": "U1001"}).status_code == 403
    assert client.post("/v1/org/reports/build", json={"patient": "U1001"}).status_code == 401
    _, headers = login(client, "sunrise", "ops")
    for patient in ("U1001-000000000000-sunrise", "U9999", ""):
        assert client.post("/v1/org/reports/build", headers=headers, json={"patient": patient}).status_code in (404, 422)


# ---------------------------------------------------------------- a failed read
async def _report(answers, sections, tools=None, org_id="sunrise"):
    async def call(tool, args):
        value = answers.get(tool)
        ok = isinstance(value, dict)
        return ToolResult(tool, "s", args, value if ok else None, None if ok else value or "the service is temporarily unavailable", 0.0, "")
    org = {"id": org_id, "name": "Sunrise", "city": "Bangalore", "tools": tools or list(tools_of(tuple(AGENTS)))}
    return await build_report(call, org=org, title="visit_summary", template=Template(sections=sections), patient="A")


async def test_a_failed_read_is_never_shown_as_an_empty_record():
    report = await _report({}, ("medicines", "interactions", "vaccines", "claims", "labs", "appointment"))
    assert {s["state"] for s in report["sections"]} == {"unavailable"} and not report["complete"]
    assert all("could not be read" in s["message"] for s in report["sections"])


async def test_no_child_on_the_account_is_an_empty_record():
    report = await _report({"get_vaccination_schedule": "No child profile is available. Add one."}, ("vaccines",))
    assert report["sections"][0]["state"] == "empty" and report["complete"]


async def test_one_unreadable_claim_marks_the_list_as_not_complete():
    calls = []

    async def call(tool, args):
        calls.append(tool)
        good = args.get("claim_id") != "CLM-2"
        result = {"claims": [{"claim_id": "CLM-1"}, {"claim_id": "CLM-2"}]} if tool == "list_claims" else {
            "claim_id": "CLM-1", "hospital": "H", "status": "new_state", "claimed_amount": 10, "approved_amount": 0,
            "pending_documents": None, "updated_at": "2026-01-02"}
        return ToolResult(tool, "s", args, result if good else None, None if good else "slow", 0.0, "")
    org = {"id": "h", "name": "H", "city": "Delhi", "tools": ["list_claims", "get_claim_status"]}
    report = await build_report(call, org=org, title="claim_summary", template=default_for("insurance"), patient="A")
    assert "not complete" in part(report, "claims")["notes"][0] and not report["complete"]
    assert part(report, "claims")["items"][0]["value"] == "new state"
    assert part(report, "next_steps")["items"][0]["value"] == WORDS["en"]["step_other"]
    assert len(calls) == 3  # each record is read once for the three sections
