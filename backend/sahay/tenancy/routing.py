"""Fixed routes for requests that name their own target, and the replies an organisation gives itself."""

from __future__ import annotations

import re
from typing import Any

from .catalog import AGENTS, ORGS

Direct = tuple[str, str, dict[str, Any]]

_POLITE = r"(?:please |can you |could you |i want to |i would like to |i'd like to )*"
REFILL = re.compile(rf"{_POLITE}(?:request |order |get )?(?:a )?refill(?: of| for)? (?:my )?([a-z][a-z0-9 .-]{{1,40}}?)[?.! ]*", re.I)
FIND_DOCTOR = re.compile(
    rf"{_POLITE}(?:find|show|see|book|reserve|schedule|i need|need)(?: me)?(?: an?| my)?(?: appointment with an?)? ?"
    r"([a-z ]+?)(?: appointments?| slots?| doctors?)?(?: near me| (in [a-z]+))?[?.! ]*", re.I)

LAB_WORDS = re.compile(r"\b(?:lipid|hba1c|thyroid|cbc|blood|sugar|vitamin|urine|checkup|test|profile)\b", re.I)
TEST_PRICE = re.compile(
    r"(?:what does|how much (?:does|is)|what is the (?:price|cost) of|price of|cost of)(?: an?| the| my)? "
    r"([a-z0-9 ()-]{2,40}?)(?: test)?(?: cost)?[?.! ]*", re.I)


def refill_request(query: str) -> Direct | None:
    """A refill request that names its medicine."""
    if match := REFILL.fullmatch(query.strip()):
        return "health_records", "request_refill", {"medicine": match[1].strip()}
    return None


def org_request(query: str, entities: dict[str, str], org: dict[str, Any] | None) -> Direct | None:
    """A search for a doctor or a test price. Inside one organisation the city and the price list are known."""
    # The agents this organisation came with: when the report agent is switched off, the request must be refused, not guessed.
    offers = ORGS[org["id"]].agents if org and org["id"] in ORGS else org["agents"] if org else ()
    if "reports" in offers and (price := TEST_PRICE.fullmatch(query.strip())) and LAB_WORDS.search(price[1]):
        return "lab_booking", "search_lab_tests", {"query": price[1].strip()}
    match, specialty = FIND_DOCTOR.fullmatch(query.strip()), entities.get("specialty")
    if not match or not specialty or not match[1].strip().lower().endswith(specialty):
        return None
    if match[2]:  # a named place is used as it is, or the model reads the message: never another city
        city = entities.get("city")
    else:
        city = org["city"].lower() if org else None
    return ("consult_booking", "search_doctor_slots", {"specialty": specialty, "city": city}) if city else None


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


_CAN = {"doctors": "find a doctor", "appointments": "book, move or cancel an appointment",
        "reports": "track a lab report", "medicines": "show medicines and record a refill request",
        "billing": "check a claim", "journeys": "follow vaccines or a planned surgery", "pharmacy": "track a medicine order"}


def introduction(org: dict[str, Any]) -> str:
    can = [_CAN[a] for a in org["agents"] if a in _CAN] + ["answer questions from approved documents"]
    return (f"I am the AI assistant of {org['name']}. I can {_join(can)}. I ask before I change anything. "
            "I do not diagnose or prescribe. In an emergency, call 112.")


# What a patient calls the service. The name of an agent means nothing to them.
_SERVICE = {"doctors": "doctor search", "appointments": "booking and changing appointments", "reports": "lab reports", "medicines": "medicine records",
            "billing": "claims and cashless hospitals", "journeys": "vaccine and surgery plans", "pharmacy": "medicine orders"}


def not_offered(org: dict[str, Any], tools: list[str]) -> str:
    """Why nothing happened: the agent that owns these tools is switched off here."""
    off = [_SERVICE[a.id] for a in AGENTS.values() if a.tools.intersection(tools) and a.id not in org["agents"]]
    what = _join(off[:2]) if off else "this service"
    return (f"{org['name']} has not switched on {what} in this chat, so I did not look anything up. "
            "I can record a care request if you want a person to help.")


def persona(org: dict[str, Any]) -> str:
    return (f"DEPLOYMENT: You answer for {org['name']}, a {org['kind']} in {org['city']}. Speak as its assistant. Its excerpts in the "
            "CONTEXT are the only source for its hours, prices, doctors and policies. Do not mention services it does not offer.")
