"""The organisations and agents of the public demo.

Every organisation here is fictional. The catalogue is code, not tenant input: names reach the
model prompt, so an administrator can change colours, the greeting and which agents run, but
never the instructions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

DEFAULT_ORG = "default"


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    summary: str
    tools: frozenset[str] = frozenset()
    locked: bool = False  # safety, knowledge and hand-off cannot be switched off


@dataclass(frozen=True)
class Doctor:
    name: str
    specialty: str
    fee: int


@dataclass(frozen=True)
class Org:
    id: str
    name: str
    kind: str
    city: str
    tagline: str
    accent: str
    greeting: str
    agents: tuple[str, ...]
    prompts: tuple[str, ...]
    first_slot: int = 0
    doctors: tuple[Doctor, ...] = field(default_factory=tuple)


AGENTS: dict[str, AgentSpec] = {a.id: a for a in (
    AgentSpec("safety", "Safety agent", "Finds emergencies with fixed rules and sends people to 112.", locked=True),
    AgentSpec("knowledge", "Knowledge agent", "Answers from approved documents and shows the source.", locked=True),
    AgentSpec("handoff", "Hand-off agent", "Records a care request with the conversation attached.", locked=True),
    AgentSpec("doctors", "Doctor finder", "Finds doctors and open times by specialty.", frozenset({"search_doctor_slots"})),
    AgentSpec("appointments", "Appointment agent", "Books, lists, moves and cancels appointments after a confirmation.",
              frozenset({"get_consultation_preview", "book_consultation", "list_appointments", "get_reschedule_options", "cancel_appointment",
                         "reschedule_appointment"})),
    AgentSpec("reports", "Report agent", "Tracks lab bookings, finds tests and shows results over time.",
              frozenset({"get_lab_report_status", "search_lab_tests", "get_lab_trends"})),
    AgentSpec("medicines", "Medicine agent", "Lists medicines, checks recorded interactions and records refill requests.",
              frozenset({"get_medication_list", "check_medication_safety", "get_visit_brief", "request_refill"})),
    AgentSpec("billing", "Billing and insurance agent", "Shows claims, pending documents and network hospitals.",
              frozenset({"get_claim_status", "list_claims", "find_network_hospitals"})),
    AgentSpec("journeys", "Care journey agent", "Follows vaccination schedules and planned surgery.",
              frozenset({"get_vaccination_schedule", "set_vaccination_reminder", "list_reminders",
                         "get_surgery_journey", "get_surgery_checklist"})),
    AgentSpec("pharmacy", "Pharmacy order agent", "Tracks and cancels medicine orders.",
              frozenset({"get_order_status", "list_recent_orders", "cancel_order"})),
)}

# A person can always see and withdraw family access, whatever an organisation switched off.
ALWAYS_ON = frozenset({"get_member_profile", "list_care_members", "revoke_care_access"})

# Each accent has at least 4.5:1 contrast with white text.
ACCENTS: dict[str, str] = {
    "teal": "#0f5c55", "blue": "#1f4e8c", "clay": "#8f3f1f", "plum": "#6b2f55",
    "slate": "#34424f", "olive": "#4d5a16", "brick": "#8a2b2b", "forest": "#245c3f",
}

ORGS: dict[str, Org] = {o.id: o for o in (
    Org("sunrise", "Sunrise Hospital", "hospital", "Bangalore", "Multispecialty hospital with 24-hour emergency care",
        "teal", "Hello. I can help with doctors, appointments, reports, medicines and billing.",
        ("doctors", "appointments", "reports", "medicines", "billing", "journeys"),
        ("Find a cardiologist", "What are the visiting hours?", "Show my appointments", "Refill Glycomet 500",
         "What is high blood pressure?"),
        201, (Doctor("Dr. Ishaan Varma", "cardiologist", 900), Doctor("Dr. Leela Menon", "pediatrician", 700),
              Doctor("Dr. Farhan Qureshi", "orthopedic", 850), Doctor("Dr. Nandini Bose", "general physician", 600))),
    Org("greenleaf", "Greenleaf Family Clinic", "clinic", "Hyderabad", "Family clinic for adults and children",
        "olive", "Hello. I can help you see a doctor, plan vaccines and check your medicines.",
        ("doctors", "appointments", "medicines", "journeys"),
        ("Find a pediatrician", "When is Aarav's next vaccine due?", "What medicines am I taking?",
         "Do you take walk-in patients?"),
        301, (Doctor("Dr. Tara Kulkarni", "pediatrician", 500), Doctor("Dr. Rohan Das", "general physician", 400),
              Doctor("Dr. Sneha Pillai", "dermatologist", 550))),
    Org("bluebell", "Bluebell Diagnostics", "diagnostics", "Mumbai", "Lab tests with home sample collection",
        "blue", "Hello. I can help you find a test, prepare for it and track your report.",
        ("reports",),
        ("When will my report LAB-7781 be ready?", "What does a lipid profile cost?",
         "Do I need to fast before a lipid profile?", "Show my HbA1c over time"), 401),
    Org("harborline", "Harborline Health Cover", "insurance", "Delhi", "Health insurance for families",
        "clay", "Hello. I can help with claims, documents and cashless hospitals.",
        ("billing",),
        ("What is the status of my claim CLM-55020?", "Show my claims",
         "Which documents does a reimbursement claim need?", "Find cashless hospitals in Bangalore"), 501),
)}

SLOT_TIMES = ((1, "10:00", "in_clinic"), (1, "16:30", "video"), (2, "11:30", "in_clinic"), (3, "17:00", "video"))


def org_slots(org: Org, today: date | None = None) -> list[dict[str, Any]]:
    """Open times for the organisation's doctors, always in the next three days."""
    start = today or date.today()
    pairs = [(doctor, slot) for doctor in org.doctors for slot in SLOT_TIMES]
    return [{"slot_id": f"S-{org.first_slot + n}", "doctor": doctor.name, "specialty": doctor.specialty,
             "city": org.city.lower(), "time": f"{(start + timedelta(days=days)).isoformat()} {clock}",
             "fee": doctor.fee, "mode": mode, "booked_by": None}
            for n, (doctor, (days, clock, mode)) in enumerate(pairs)]


def tools_of(agents: list[str] | tuple[str, ...]) -> frozenset[str]:
    """The tools the given agents may use. Locked agents and family-access tools are always included."""
    on = {*agents, *(a.id for a in AGENTS.values() if a.locked)}
    return ALWAYS_ON.union(*(AGENTS[a].tools for a in on if a in AGENTS))
