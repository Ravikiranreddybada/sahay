"""Fixed routes for requests that name their own target, and the replies an organisation gives itself."""

from __future__ import annotations

import re
from typing import Any

from .catalog import AGENTS, ORGS

Direct = tuple[str, str, dict[str, Any]]

_POLITE = r"(?:please |can you |could you |i want to |i would like to |i'd like to )*"
LIST_APPOINTMENTS = re.compile(
    rf"{_POLITE}(?:(?:show|list|see|view|check)(?: me)? )?(?:my |all my )(?:upcoming )?(?:appointments|bookings|consultations)[?.! ]*"
    r"|(?:what|which) (?:appointments|bookings) do i have[?.! ]*|when is my (?:next )?appointment[?.! ]*", re.I)
CANCEL_APPOINTMENT = re.compile(rf"{_POLITE}cancel (?:my )?(?:appointment |booking |consultation )?(BKG-?\d{{4,8}})[?.! ]*", re.I)
MOVE_APPOINTMENT = re.compile(
    rf"{_POLITE}(?:reschedule|move|change) (?:my )?(?:appointment |booking |consultation )?(BKG-?\d{{4,8}}) to (?:slot )?S-?(\d{{1,5}})[?.! ]*", re.I)
REFILL = re.compile(rf"{_POLITE}(?:request |order |get )?(?:a )?refill(?: of| for)? (?:my )?([a-z][a-z0-9 .-]{{1,40}}?)[?.! ]*", re.I)
FIND_DOCTOR = re.compile(
    rf"{_POLITE}(?:find|show|see|book|i need|need)(?: me)?(?: an?| my)?(?: appointment with an?)? ?"
    r"([a-z ]+?)(?: appointments?| slots?| doctors?)?(?: near me)?[?.! ]*", re.I)

LAB_WORDS = re.compile(r"\b(?:lipid|hba1c|thyroid|cbc|blood|sugar|vitamin|urine|checkup|test|profile)\b", re.I)
TEST_PRICE = re.compile(
    r"(?:what does|how much (?:does|is)|what is the (?:price|cost) of|price of|cost of)(?: an?| the| my)? "
    r"([a-z0-9 ()-]{2,40}?)(?: test)?(?: cost)?[?.! ]*", re.I)


def _booking(raw: str) -> str:
    return f"BKG-{re.sub(r'[^0-9]', '', raw)}"


def appointment_request(query: str) -> Direct | None:
    """Appointment and refill requests that carry everything the tool needs."""
    text = query.strip()
    if LIST_APPOINTMENTS.fullmatch(text):
        return "consult_booking", "list_appointments", {}
    if match := CANCEL_APPOINTMENT.fullmatch(text):
        return "consult_booking", "cancel_appointment", {"booking_id": _booking(match[1])}
    if match := MOVE_APPOINTMENT.fullmatch(text):
        return "consult_booking", "reschedule_appointment", {"booking_id": _booking(match[1]), "slot_id": f"S-{match[2]}"}
    if match := REFILL.fullmatch(text):
        return "health_records", "request_refill", {"medicine": match[1].strip()}
    return None


def org_request(query: str, entities: dict[str, str], org: dict[str, Any] | None) -> Direct | None:
    """Inside one organisation a specialty or a test name is enough: its city and price list are known."""
    # The agents this organisation came with: when the report agent is switched off, the request must be refused, not guessed.
    offers = ORGS[org["id"]].agents if org and org["id"] in ORGS else org["agents"] if org else ()
    if "reports" in offers and (price := TEST_PRICE.fullmatch(query.strip())) and LAB_WORDS.search(price[1]):
        return "lab_booking", "search_lab_tests", {"query": price[1].strip()}
    match = FIND_DOCTOR.fullmatch(query.strip()) if org else None
    if match and org and entities.get("specialty") and match[1].strip().lower().endswith(entities["specialty"]):
        return "consult_booking", "search_doctor_slots", {"specialty": entities["specialty"], "city": org["city"].lower()}
    return None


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
