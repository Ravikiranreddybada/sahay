"""The doctor search understands everyday words, and says which doctors exist when the wanted one does not."""

from __future__ import annotations

import pytest

from sahay.mcp_servers.specialties import standard_specialty
from sahay.store import sandbox


@pytest.mark.parametrize(("said", "wanted"), [
    ("heart doctor", "cardiologist"), ("Cardiology", "cardiologist"), ("a heart specialist", "cardiologist"),
    ("skin doctor", "dermatologist"), ("paediatrician", "pediatrician"), ("child specialist", "pediatrician"),
    ("bone doctor", "orthopedic"), ("orthopaedic", "orthopedic"), ("family doctor", "general physician"), ("GP", "general physician"),
    ("cardiologist", "cardiologist"), ("general physician", "general physician"),
])
def test_everyday_words_become_the_name_in_the_records(said, wanted):
    assert standard_specialty(said) == wanted


@pytest.mark.parametrize("said", ["heart surgeon", "pediatric cardiologist", "eye doctor", "doctor", ""])
def test_a_different_or_unknown_doctor_is_not_changed_into_another(said):
    assert standard_specialty(said) == said.lower()


async def _search(agent, specialty):
    org = {"id": "sunrise", "tools": frozenset({"search_doctor_slots"})}
    visitor = await sandbox.ensure_sandbox(agent.deps.sql, "U1001", "0123456789ab-sunrise", "sunrise")
    result = await agent.deps.hub.call("search_doctor_slots", {"specialty": specialty}, user_id=visitor, thread_id="t", org=org)
    assert result.error is None
    return result.result


async def test_heart_doctor_finds_the_cardiologist_of_the_organisation(agent):
    found = await _search(agent, "heart doctor")
    assert {s["doctor"] for s in found["slots"]} == {"Dr. Ishaan Varma"}


async def test_no_such_doctor_names_the_specialties_of_this_organisation_only(agent):
    found = await _search(agent, "eye doctor")
    assert found == {"slots": [], "specialties_here": ["cardiologist", "general physician", "orthopedic", "pediatrician"]}
