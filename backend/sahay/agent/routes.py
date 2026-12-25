"""Messages that need no model to be read, and the person that a request is about. Pure functions."""

from __future__ import annotations

import re
from typing import Any

from ..health.catalog import find_mentions
from ..llm.offline_llm import (
    MEDICINE_LIST,
    asks_interaction,
    extract_entities,
    plan_health,
)
from ..tenancy import routing as org_routing
from ..tenancy.catalog import ORGS
from . import appointments
from .recall import last_request
from .state import AgentState
from .texts import CAPABILITIES_TEXT

LATEST_ORDER = re.compile(
    r"(?:(?:please )?(?:where(?: is|'s) my (?:medicine )?order|track my order|(?:my )?order status)"
    r"|(?:mera|mere|meri) (?:medicine |dawai ka |dawa ka )?order (?:kahan?|kidhar|kab)(?: (?:hai|he|aayega|aaega|ayega|milega|tak aayega))?"
    r"|मेरा (?:दवा का |दवाई का )?(?:ऑर्डर|आर्डर) (?:कहाँ|कहां|कब)(?: (?:है|आएगा|आयेगा|मिलेगा))?)[?.!। ]*",
    re.I,
)
# A status question that names its own record: no model is needed to route it.
RECORD_LOOKUP = re.compile(
    r"(?:please )?(?:where(?: is|'s)|track|show me|what(?: is|'s) the status of|status of|check)"
    r" (?:my )?(?:medicine |insurance )?(?:order |claim )?(ORD|CLM)-?\d{4,8}[?.! ]*",
    re.I,
)
CAPABILITIES = re.compile(r"(?:what (?:can|do) you do|how can you help(?: me)?|help|what can i ask(?: you)?)[?.! ]*", re.I)
# A plan question, whatever order was discussed before it.
MEMBERSHIP_CANCEL = re.compile(r"(?:how (?:do|can) i |can i |i want to |please )?(?:cancel|end|stop) (?:my )?(?:care plus |gold )?(?:membership|plan|subscription)[?.! ]*", re.I)
GREETING = re.compile(r"(?:hi|hello|hey|namaste|thanks|thank you)(?: sahay| there)?[.! ]*", re.I)
CONSULT_SEARCH = re.compile(
    r"(?:please )?(?:(?:find|show)(?: me)? |"
    r"(?:i (?:want|would like) to |can you |could you )?(?:book|reserve|schedule) )"
    r"(?:an? )?([a-z ]+?)(?: slots?)? in [a-z]+[?.! ]*",
    re.I,
)
NETWORK_HOSPITAL_SEARCH = re.compile(
    r"(?:please )?(?:find|list|show)(?: me)? cashless (?:network )?hospitals in [a-z]+[?.! ]*", re.I,
)
VACCINE_REMINDER_LIST = re.compile(
    r"(?:please )?(?:show|list)(?: me)? (?:my )?(?:(?:vaccine|vaccination) )?reminders[?.! ]*", re.I,
)
BOOK_SLOT = re.compile(
    r"(?:please |(?:i(?:'d| would) like to|i want to|can you|could you) )?"
    r"(?:book|reserve|schedule) (?:me )?(?:(?:an? )?(?:consultation|appointment)(?: for)? )?"
    r"(?:slot )?S-?(\d{1,5})(?: for me)?[?.! ]*",
    re.I,
)
CANCEL_ORDER = re.compile(r"(?:^|(?<=[.!?])\s+)(?:please )?cancel (?:(?:my )?order )?ORD-?(\d{4,8})[.! ]*$", re.I)


def direct_request(query: str, entities: dict[str, str]) -> tuple[str, str, dict[str, Any]] | None:
    """Use the current message for simple requests with an explicit target."""
    query = query.strip()
    search = CONSULT_SEARCH.fullmatch(query)
    if search and search[1].lower() == entities.get("specialty") and entities.get("city"):
        return "consult_booking", "search_doctor_slots", {"specialty": entities["specialty"], "city": entities["city"]}
    if entities.get("city") and NETWORK_HOSPITAL_SEARCH.fullmatch(query):
        return "claim_status", "find_network_hospitals", {"city": entities["city"]}
    if VACCINE_REMINDER_LIST.fullmatch(query):
        return "vaccination_journey", "list_reminders", {}
    if slot := BOOK_SLOT.fullmatch(query):
        return "consult_booking", "book_consultation", {"slot_id": f"S-{slot[1]}"}
    if cancel := CANCEL_ORDER.search(query):
        return "refund_cancel", "cancel_order", {"order_id": f"ORD-{cancel[1]}", "reason": "customer_request"}
    return None


def direct_for(state: AgentState, entities: dict[str, str]) -> tuple[str, str, dict[str, Any]] | None:
    query = state["query"]
    if named := (direct_request(query, entities) or org_routing.appointment_request(query)
                 or org_routing.org_request(query, entities, state.get("org"))):
        return named
    said = appointment_reply(state)
    return said if isinstance(said, tuple) else None


def appointment_reply(state: AgentState) -> appointments.Direct | appointments.Reply | None:
    """A choice from the last offer, a cancel or a move, in the person's own words."""
    return None if state.get("read_only") else appointments.request(state["query"], state.get("offer"), state.get("previous_intent"))


def fixed_route(state: AgentState) -> dict[str, Any] | None:
    """The route of a message that needs no model to read it, or None."""
    query = state["query"]
    said, low = extract_entities(query), query.lower()
    if direct := direct_for(state, said):
        return {"intent": direct[0], "confidence": 1.0, "entities": said, "search_query": query, "route": "plan_tools"}
    if isinstance(question := appointment_reply(state), appointments.Reply):
        return {"intent": "consult_booking", "confidence": 1.0, "search_query": query, **asked(question)}
    if remembered := last_request(query, state.get("messages", [])):
        return {"intent": "chitchat", "confidence": 1.0, "search_query": query, **asked(appointments.Reply(remembered))}
    intent, reply = "", ""
    if re.search(r"\bblood (group|type)\b", low):
        intent, reply = "health_records", "Sahay cannot determine blood group from the records it supports. Check a blood typing report or ask your care team."
    elif (asks_interaction(query, find_mentions(query))
          and (said.get("member") or re.search(r"\b(take|mix|combine|interact\w*)\b", low))):
        intent = "health_records"
        if re.search(r"\b(bp|blood pressure) (medicines?|medications?|tablets?|pills?|meds)\b", low):
            reply = ("I need the exact name of the blood pressure medicine to check the combination you asked about. "
                     "Please check the label and ask a pharmacist or prescriber before combining the medicines.")
    elif re.search(r"\breports?\b", low) and "booking_id" not in said:
        if said.get("member") or said.get("child_name"):
            intent = "health_records"
        elif re.search(r"\b(someone else|another (user|person)|other (users|people))\b", low):
            intent, reply = "health_records", "I can open your records or family records shared with this account through consent."
    elif LATEST_ORDER.fullmatch(query.strip()):
        intent = "order_status"
    elif lookup := RECORD_LOOKUP.fullmatch(query.strip()):
        intent = "order_status" if lookup[1].upper() == "ORD" else "claim_status"
    elif MEDICINE_LIST.fullmatch(query.strip()):
        intent = "health_records"
    elif MEMBERSHIP_CANCEL.fullmatch(query.strip()):
        intent = "policy_faq"
    elif CAPABILITIES.fullmatch(query.strip()):
        return {"intent": "chitchat", "confidence": 1.0, "search_query": query, "route": "finalize",
                "draft": {"answer": org_routing.introduction(org) if (org := state.get("org")) else CAPABILITIES_TEXT,
                          "citations": [], "abstained": False}}
    elif GREETING.fullmatch(query.strip()):
        return {"intent": "chitchat", "confidence": 1.0, "search_query": query, "route": "smalltalk"}
    if reply:
        return {"intent": intent, "confidence": 1.0, "search_query": query, "route": "finalize",
                "draft": {"answer": reply, "citations": [], "abstained": True}}
    if intent:
        return {"intent": intent, "confidence": 1.0, "entities": said, "search_query": query, "route": "plan_tools"}
    return None


def is_plain_command(state: AgentState) -> bool:
    """Every word of the message is known: a button of this organisation, or one whole fixed phrase. There is nothing
    left in it that an emergency check could find, so the model is not asked. The fixed emergency rules still ran."""
    query = state["query"].strip()
    org = ORGS.get((state.get("org") or {}).get("id", ""))
    if org and query in org.prompts:
        return True
    if any(p.fullmatch(query) for p in (LATEST_ORDER, RECORD_LOOKUP, MEDICINE_LIST, MEMBERSHIP_CANCEL, CAPABILITIES, GREETING, BOOK_SLOT)):
        return True
    named = org_routing.appointment_request(query)
    return bool((named and named[0] == "consult_booking") or appointment_reply(state))


def asked(reply: appointments.Reply) -> dict[str, Any]:
    """Text about one person's appointments. ``private`` keeps it out of the shared answer cache."""
    out: dict[str, Any] = {"draft": {"answer": reply.text, "citations": [], "abstained": False, "private": True},
                           "verify": {"ok": True, "problems": [], "deterministic": True}, "tool_results": reply.results, "route": "finalize"}
    return {**out, "offer": reply.offer} if reply.offer else out


def typed_slot(query: str) -> str | None:
    match = BOOK_SLOT.fullmatch(query.strip())
    return f"S-{match[1]}" if match else None


def fast_path(intent: str, e: dict[str, str], query: str = "") -> list[tuple[str, dict[str, Any]]]:
    """ADR-0013: unambiguous read lookups skip the LLM planner."""
    if "remind" in query.lower():
        return []  # reminder requests are writes / list reads: the planner decides
    if intent == "order_status" and LATEST_ORDER.fullmatch(query.strip()):
        return [("list_recent_orders", {"limit": 1})]
    if intent == "order_status" and e.get("order_id"):
        return [("get_order_status", {"order_id": e["order_id"]})]
    if intent == "lab_booking" and str(e.get("booking_id", "")).startswith("LAB-"):
        return [("get_lab_report_status", {"booking_id": e["booking_id"]})]
    if intent == "claim_status" and e.get("claim_id"):
        return [("get_claim_status", {"claim_id": e["claim_id"]})]
    if intent == "vaccination_journey":
        return [("get_vaccination_schedule", {"child_name": e["child_name"]} if e.get("child_name") else {})]
    if intent == "health_records":
        calls = plan_health(query, e)
        return [] if any(n == "revoke_care_access" for n, _ in calls) else calls  # writes go through the planner + confirm
    if intent == "surgery_journey":
        calls = [("get_surgery_journey", {})]
        if e.get("procedure"):
            calls.append(("get_surgery_checklist", {"procedure": e["procedure"]}))
        return calls
    return []


def pin_subject(query: str, entities: dict[str, str], from_model: dict[str, str]) -> dict[str, str]:
    """Whose record is asked about comes from the user's own words, not only from the model: a model
    that drops "my father" would answer with the account holder's records under his name."""
    said = extract_entities(query)
    out = dict(entities)
    if said.get("member", "self") != "self":
        out["member"] = said["member"]
    elif said.get("child_name"):
        out["child_name"] = from_model.get("child_name") or said["child_name"]
        if not from_model.get("member"):
            out.pop("member", None)
    elif said.get("member") == "self" and not from_model.get("member"):
        out["member"] = "self"
    return out


def with_subject(props: dict[str, Any], args: dict[str, Any], query: str, entities: dict[str, str]) -> dict[str, Any]:
    """The same rule applied to a planned tool call that left the person out or named the wrong relation."""
    said, out = extract_entities(query), dict(args)
    relation = said.get("member") if said.get("member") != "self" else None
    if "member" in props:
        carried = entities.get("member") if said.get("member") != "self" else None
        if relation:
            out["member"] = relation
        elif not out.get("member") and (who := said.get("child_name") or carried) and who != "self":
            out["member"] = who
    if "child_name" in props and not out.get("child_name") and (child := said.get("child_name") or entities.get("child_name")):
        out["child_name"] = child
    return out
