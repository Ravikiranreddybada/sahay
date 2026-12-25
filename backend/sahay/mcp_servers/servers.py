"""Five MCP servers, one per bounded context, over the internal domain systems.

Each is a real MCP server: in-process for dev/tests (zero network hop), and runnable
standalone over Streamable HTTP or stdio so the same tools can be used from Claude Desktop,
another agent, or deployed as their own service:

    python -m sahay.mcp_servers.servers orders --http 8101

Conventions every tool follows (enforced by the hub, see hub.py):
* `user_id` is the first parameter and is injected by the hub from the authenticated
  session. It is removed from the schema the LLM sees, so the tool schema cannot supply a different caller identity. Domain queries and consent checks enforce access.
* Write tools take `idempotency_key` (also hub-injected) and are marked destructive, so the
  agent asks for explicit user confirmation before calling them.
* Errors are raised with a user-safe message; results are typed dicts (structured content).
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from ..config import get_settings
from ..health import catalog, labs
from ..store import access_audit
from ..store.consent_grants import record_revocation_sync
from ..store.sandbox import is_sandbox_user
from . import client_records
from .scope import restore_org
from .specialties import standard_specialty
from .store import DomainStore, PostgresDomainStore

_store: DomainStore | PostgresDomainStore | None = None


def store() -> DomainStore | PostgresDomainStore:
    global _store
    if _store is None:
        settings = get_settings()
        if settings.env not in {"dev", "demo"} and not settings.database_url:
            raise RuntimeError("SAHAY_DATABASE_URL is required for MCP outside dev and demo")
        _store = PostgresDomainStore(settings.database_url) if settings.database_url else DomainStore(settings.domain_db)
    return _store


def set_store(s: DomainStore | PostgresDomainStore) -> None:
    global _store
    _store = s


READ = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True)

# ---------------------------------------------------------------------------------- orders
orders = MCPServer("orders", instructions="Medicine orders: status, history and cancellation.")


@orders.tool(annotations=READ)
def get_order_status(user_id: str, order_id: str) -> dict[str, Any]:
    """Get the live status, items and ETA of one medicine order by its id (e.g. ORD-1042)."""
    rows = store().q("SELECT * FROM orders WHERE order_id=? AND user_id=?", (order_id.upper(), user_id))
    if not rows:
        raise ToolError(f"No order {order_id} found on your account.")
    r = rows[0]
    return {"order_id": r["order_id"], "items": json.loads(r["items"]), "status": r["status"], "amount": r["amount"], "placed_at": r["placed_at"], "eta": r["eta"]}


@orders.tool(annotations=READ)
def list_recent_orders(user_id: str, limit: int = 5) -> dict[str, Any]:
    """List the user's most recent medicine orders, newest first."""
    rows = store().q("SELECT order_id, status, placed_at, amount, eta FROM orders WHERE user_id=? ORDER BY placed_at DESC, order_id DESC LIMIT ?", (user_id, min(limit, 20)))
    return {"orders": rows}


@orders.tool(annotations=WRITE)
def cancel_order(user_id: str, order_id: str, reason: str, idempotency_key: str) -> dict[str, Any]:
    """Cancel a medicine order. Only allowed before dispatch. Requires user confirmation."""
    s = store()
    if (prev := s.idem_get(idempotency_key)) is not None:
        return {**prev, "idempotent_replay": True}
    rows = s.q("SELECT * FROM orders WHERE order_id=? AND user_id=?", (order_id.upper(), user_id))
    if not rows:
        raise ToolError(f"No order {order_id} found on your account.")
    r = rows[0]
    if r["status"] in {"dispatched", "out_for_delivery", "delivered"}:
        raise ToolError(f"Order {order_id} is already {r['status'].replace('_', ' ')} and can no longer be cancelled; unopened items can be returned within 7 days of delivery.")
    if r["status"] == "cancelled":
        raise ToolError(f"Order {order_id} is already cancelled.")
    # compare-and-set: the order may be dispatched between the read above and this write
    # (two tabs, a warehouse event). The UPDATE only wins if the status is still cancellable.
    changed = s.x("UPDATE orders SET status='cancelled' WHERE order_id=? AND user_id=? AND status=?",
                  (r["order_id"], user_id, r["status"]))
    if changed == 0:
        raise ToolError(f"Order {order_id} changed while cancelling. Please check its latest status.")
    result = {"order_id": r["order_id"], "status": "cancelled", "refund_amount": r["amount"], "refund_days": "5-7", "reason": reason}
    s.idem_put(idempotency_key, result, user_id)
    return result


# ------------------------------------------------------------------------ diagnostics/consults
care = MCPServer("care_services", instructions="Lab tests catalog and bookings; doctor consultation slots and bookings.")


@care.tool(annotations=READ)
def get_lab_report_status(user_id: str, booking_id: str) -> dict[str, Any]:
    """Get sample-collection and report status for a lab booking (e.g. LAB-7781)."""
    rows = store().q("SELECT * FROM lab_bookings WHERE booking_id=? AND user_id=?", (booking_id.upper(), user_id))
    if not rows:
        raise ToolError(f"No lab booking {booking_id} found on your account.")
    r = rows[0]
    return {"booking_id": r["booking_id"], "test": r["test"], "status": r["status"], "collected_at": r["collected_at"], "report_eta": r["report_eta"]}


@care.tool(annotations=READ)
def search_lab_tests(user_id: str, query: str) -> dict[str, Any]:
    """Search the lab test catalog by name; returns price, fasting need and report turnaround."""
    terms = [t for t in query.lower().replace("+", " ").split() if len(t) > 2]
    rows = store().q("SELECT * FROM lab_catalog")
    scored = []
    for r in rows:
        hay = (r["name"] + " " + r["code"]).lower()
        s = sum(1 for t in terms if t in hay)
        if s:
            scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    return {"tests": [{"code": r["code"], "name": r["name"], "price": r["price"], "fasting": bool(r["fasting"]), "report_hours": r["tat_hours"]} for _, r in scored[:5]]}


def _org_slots(org_id: str) -> tuple[str, tuple[str, ...]]:
    """The condition that keeps one organisation's doctors out of another's search and booking."""
    if org_id == "default":
        return "slot_id NOT IN (SELECT slot_id FROM org_slots)", ()
    return "slot_id IN (SELECT slot_id FROM org_slots WHERE org_id=?)", (org_id,)


def _open_slot(user_id: str, slot_id: str, org_id: str) -> dict[str, Any]:
    """A slot this person can take now, inside their organisation."""
    owned, owner = _org_slots(org_id)
    rows = store().q(f"SELECT * FROM slots WHERE slot_id=? AND booked_by IS NULL AND {owned} "
                     "AND slot_id NOT IN (SELECT slot_id FROM consults WHERE user_id=?)", (slot_id.upper(), *owner, user_id))
    if not rows:
        raise ToolError("This consultation slot is unavailable. Please pick another slot.")
    return rows[0]


def _take_slot(user_id: str, slot_id: str) -> None:
    """Optimistic concurrency: the UPDATE only wins if the slot is still free. A demo visitor's copy
    records the booking for itself only, so the shared slot stays open for others."""
    if is_sandbox_user(user_id):
        return
    if store().x("UPDATE slots SET booked_by=? WHERE slot_id=? AND booked_by IS NULL", (user_id, slot_id)) == 0:
        raise ToolError(f"Slot {slot_id} was just taken. Please pick another slot.")


def _release_slot(user_id: str, slot_id: str) -> None:
    store().x("UPDATE slots SET booked_by=NULL WHERE slot_id=? AND booked_by=?", (slot_id, user_id))


def _my_appointment(user_id: str, booking_id: str) -> dict[str, Any] | None:
    rows = store().q("SELECT c.booking_id, c.slot_id, s.doctor, s.specialty, s.time, s.mode, s.fee FROM consults c "
                     "JOIN slots s ON s.slot_id=c.slot_id WHERE c.user_id=? AND c.booking_id=?", (user_id, booking_id.upper()))
    return rows[0] if rows else None


@care.tool(annotations=READ)
def search_doctor_slots(user_id: str, specialty: str, city: str = "bangalore", mode: str = "any",
                        org_id: str = "default") -> dict[str, Any]:
    """Find open consultation slots by specialty and city. mode: video | in_clinic | any."""
    owned, owner = _org_slots(org_id)
    where = f"booked_by IS NULL AND {owned} AND slot_id NOT IN (SELECT slot_id FROM consults WHERE user_id=?)"
    args: list[Any] = [*owner, user_id]
    if org_id == "default":  # an organisation has one location, so a city does not narrow its search
        where += " AND city=?"
        args.append(city.lower())
    if mode in {"video", "in_clinic"}:
        where += " AND mode=?"
        args.append(mode)
    rows = store().q(f"SELECT * FROM slots WHERE {where} AND specialty=? ORDER BY time LIMIT 5", (*args, standard_specialty(specialty)))
    if not rows:  # say what can be booked, so that "not found" is not read as "no doctors"
        others = store().q(f"SELECT DISTINCT specialty FROM slots WHERE {where} ORDER BY specialty", tuple(args))
        return {"slots": [], "specialties_here": [r["specialty"] for r in others]}
    return {"slots": [{"slot_id": r["slot_id"], "doctor": r["doctor"], "time": r["time"], "fee": r["fee"], "mode": r["mode"]} for r in rows]}


@care.tool(annotations=READ)
def get_consultation_preview(user_id: str, slot_id: str, org_id: str = "default") -> dict[str, Any]:
    """Read an available slot and the account holder it would be booked for."""
    slot = _open_slot(user_id, slot_id, org_id)
    patient = store().q("SELECT name FROM users WHERE user_id=?", (user_id,))
    if not patient:
        raise ToolError("This consultation slot is unavailable. Please pick another slot.")
    return {**{k: slot[k] for k in ("doctor", "time", "mode", "fee")}, "patient": patient[0]["name"]}


@care.tool(annotations=WRITE)
def book_consultation(user_id: str, slot_id: str, idempotency_key: str, org_id: str = "default") -> dict[str, Any]:
    """Book a consultation slot for the user. Requires user confirmation."""
    s = store()
    prev = s.idem_get(idempotency_key)
    if prev is not None and (kept := _my_appointment(user_id, prev["booking_id"])) and kept["slot_id"] == slot_id.upper():
        return {**prev, "idempotent_replay": True}  # a booking that was cancelled or moved since is a new request
    r = _open_slot(user_id, slot_id, org_id)
    _take_slot(user_id, r["slot_id"])
    booking_id = _new_booking_id(idempotency_key)
    s.create_consult(booking_id, user_id, r["slot_id"])
    result = {"booking_id": booking_id, "doctor": r["doctor"], "time": r["time"], "fee": r["fee"], "mode": r["mode"]}
    s.idem_put(idempotency_key, result, user_id)
    return result


def _new_booking_id(key: str) -> str:
    """Six digits from the request key; the next candidate is used when a number is already taken."""
    for attempt in range(20):
        digest = hashlib.sha1((key if attempt == 0 else f"{key}|{attempt}").encode()).hexdigest()
        booking_id = f"BKG-{int(digest, 16) % 900000 + 100000}"
        if not store().q("SELECT 1 AS hit FROM consults WHERE booking_id=?", (booking_id,)):
            return booking_id
    raise ToolError("The booking could not be numbered. Please try again.")


@care.tool(annotations=READ)
def list_appointments(user_id: str) -> dict[str, Any]:
    """List the consultations the user booked here, soonest first, with their booking ids."""
    if org := client_records.live_org():
        records = client_records.ClientRecords(store(), org, client_records.patient(store(), org, user_id))
        return {"appointments": records.appointments()[:10], **records.source()}
    rows = store().q("SELECT c.booking_id, s.doctor, s.specialty, s.time, s.mode, s.fee FROM consults c "
                     "JOIN slots s ON s.slot_id=c.slot_id WHERE c.user_id=? ORDER BY s.time LIMIT 10", (user_id,))
    return {"appointments": rows}


@care.tool(annotations=READ)
def get_reschedule_options(user_id: str, booking_id: str, org_id: str = "default") -> dict[str, Any]:
    """Open times of the same doctor, for moving one booked consultation."""
    found = _my_appointment(user_id, booking_id)
    if found is None:
        raise ToolError(f"No appointment {booking_id} found on your account.")
    owned, owner = _org_slots(org_id)
    rows = store().q(f"SELECT slot_id, doctor, time, fee, mode FROM slots WHERE booked_by IS NULL AND {owned} AND doctor=? "
                     "AND slot_id NOT IN (SELECT slot_id FROM consults WHERE user_id=?) ORDER BY time LIMIT 8", (*owner, found["doctor"], user_id))
    return {"booking_id": found["booking_id"], "slots": rows}


@care.tool(annotations=WRITE)
def cancel_appointment(user_id: str, booking_id: str, idempotency_key: str) -> dict[str, Any]:
    """Cancel one booked consultation by its booking id (e.g. BKG-123456). Requires user confirmation."""
    s = store()
    found = _my_appointment(user_id, booking_id)
    if found is None:
        if (prev := s.idem_get(idempotency_key)) is not None:
            return {**prev, "idempotent_replay": True}
        raise ToolError(f"No appointment {booking_id} found on your account.")
    s.x("DELETE FROM consults WHERE booking_id=? AND user_id=?", (found["booking_id"], user_id))
    _release_slot(user_id, found["slot_id"])
    result = {"booking_id": found["booking_id"], "doctor": found["doctor"], "time": found["time"], "status": "cancelled"}
    s.idem_put(idempotency_key, result, user_id)
    return result


@care.tool(annotations=WRITE)
def reschedule_appointment(user_id: str, booking_id: str, slot_id: str, idempotency_key: str,
                           org_id: str = "default") -> dict[str, Any]:
    """Move a booked consultation to another open slot. The booking id stays the same. Requires user confirmation."""
    s = store()
    found = _my_appointment(user_id, booking_id)
    if found is None:
        raise ToolError(f"No appointment {booking_id} found on your account.")
    if found["slot_id"] != slot_id.upper():  # already there: a repeated request changes nothing
        new = _open_slot(user_id, slot_id, org_id)
        _take_slot(user_id, new["slot_id"])
        moved = s.x("UPDATE consults SET slot_id=? WHERE booking_id=? AND user_id=? AND slot_id=?",
                    (new["slot_id"], found["booking_id"], user_id, found["slot_id"]))
        if moved == 0:  # cancelled or moved in another tab since the read above
            _release_slot(user_id, new["slot_id"])
            raise ToolError(f"No appointment {booking_id} found on your account.")
        _release_slot(user_id, found["slot_id"])
        found = {**found, **new}
    result = {"booking_id": found["booking_id"], "doctor": found["doctor"], "time": found["time"], "fee": found["fee"],
              "mode": found["mode"], "status": "rescheduled"}
    s.idem_put(idempotency_key, result, user_id)
    return result


# ----------------------------------------------------------------------------------- claims
claims = MCPServer("claims", instructions="Health insurance claims and cashless network hospitals.")


@claims.tool(annotations=READ)
def get_claim_status(user_id: str, claim_id: str) -> dict[str, Any]:
    """Get status, amounts and pending documents for an insurance claim (e.g. CLM-55012)."""
    rows = store().q("SELECT * FROM claims WHERE claim_id=? AND user_id=?", (claim_id.upper(), user_id))
    if not rows:
        raise ToolError(f"No claim {claim_id} found on your account.")
    r = rows[0]
    return {"claim_id": r["claim_id"], "hospital": r["hospital"], "status": r["status"], "claimed_amount": r["claimed"], "approved_amount": r["approved"], "pending_documents": r["pending_docs"] or None, "updated_at": r["updated_at"]}


@claims.tool(annotations=READ)
def list_claims(user_id: str) -> dict[str, Any]:
    """List all insurance claims of the user, latest first."""
    rows = store().q("SELECT claim_id, status, hospital, updated_at FROM claims WHERE user_id=? ORDER BY updated_at DESC", (user_id,))
    return {"claims": rows}


@claims.tool(annotations=READ)
def find_network_hospitals(user_id: str, city: str, specialty: str | None = None) -> dict[str, Any]:
    """Find cashless network hospitals in a city, optionally filtered by specialty."""
    rows = store().q("SELECT * FROM hospitals WHERE city=? AND cashless=1", (city.lower(),))
    if specialty:
        rows = [r for r in rows if specialty.lower()[:5] in r["specialties"]]
    return {"hospitals": [{"name": r["name"], "specialties": r["specialties"].split(",")} for r in rows]}


# ----------------------------------------------------------------------------- care journeys
journeys = MCPServer("care_journeys", instructions="Personalised journeys: child vaccination and planned surgery.")


@journeys.tool(annotations=READ)
def get_vaccination_schedule(user_id: str, child_name: str | None = None) -> dict[str, Any]:
    """Get a child's vaccination schedule: completed doses, overdue doses and the next due dose."""
    kids = store().q("SELECT * FROM children WHERE user_id=?", (user_id,))
    if not kids:
        raise ToolError("No child profile found. Add a child profile to start the vaccination journey.")
    if child_name:
        named = [k for k in kids if k["name"].lower() == child_name.lower()]
        if not named:
            # INC-010: this used to fall back to the first child, so "Riya's vaccine" got
            # Aarav's schedule. A wrong child's dose date is worse than a clear question.
            raise ToolError(f"No child named {child_name} on your account. Children on your account: {', '.join(k['name'] for k in kids)}.")
        kids = named
    k = kids[0]
    doses = store().q("SELECT vaccine, due_date, given_on FROM vaccine_doses WHERE child_id=? ORDER BY due_date", (k["child_id"],))
    today = date.today().isoformat()
    pending = [x for x in doses if not x["given_on"]]
    overdue = [x for x in pending if x["due_date"] < today]
    upcoming = [x for x in pending if x["due_date"] >= today]
    return {
        "child_name": k["name"], "dob": k["dob"],
        "completed": [x["vaccine"] for x in doses if x["given_on"]],
        "overdue": [{"vaccine": x["vaccine"], "due_date": x["due_date"]} for x in overdue],
        "next_due": {"vaccine": upcoming[0]["vaccine"], "due_date": upcoming[0]["due_date"]} if upcoming else None,
        "also_due_same_day": [x["vaccine"] for x in upcoming[1:] if upcoming and x["due_date"] == upcoming[0]["due_date"]],
    }


@journeys.tool(annotations=READ)
def get_surgery_journey(user_id: str) -> dict[str, Any]:
    """Get the user's active planned-surgery journey: procedure, hospital, current stage and next step."""
    rows = store().q("SELECT * FROM surgeries WHERE user_id=?", (user_id,))
    if not rows:
        return {"procedure": None}
    r = rows[0]
    return {"procedure": r["procedure"], "hospital": r["hospital"], "stage": r["stage"], "next_step": r["next_step"], "admission_date": r["admission_date"]}


CHECKLISTS = {
    "cataract": ["Stop eye make-up 3 days before", "Fast 6 hours before surgery", "Carry insurance e-card and ID", "Arrange someone to drive you home"],
    "knee replacement": ["Pre-anaesthesia check 1 week before", "Fast 8 hours before surgery", "Prepare a ground-floor rest area", "Carry previous X-rays and MRI"],
    "hernia": ["Fast 6-8 hours before surgery", "Wear loose clothing", "Carry insurance e-card and ID", "Avoid lifting weights for 4 weeks after"],
}


@journeys.tool(annotations=READ)
def get_surgery_checklist(user_id: str, procedure: str) -> dict[str, Any]:
    """Get the hospital's standard pre-operative checklist for a procedure."""
    items = CHECKLISTS.get(procedure.lower())
    if not items:
        raise ToolError(f"No standard checklist for '{procedure}'. Your care coordinator will share one.")
    return {"procedure": procedure.lower(), "items": items, "note": "Never stop a prescribed medicine without your surgeon's advice."}


@journeys.tool(annotations=READ)
def get_member_profile(user_id: str) -> dict[str, Any]:
    """Get the member's profile: first name, city, membership plan, preferred language and children's names."""
    if org := client_records.live_org():
        who = client_records.person(store(), org, user_id)
        if who is None:
            raise ToolError("Profile not found.")
        return {"first_name": who["name"].split()[0]}
    rows = store().q("SELECT name, city, plan, language FROM users WHERE user_id=?", (user_id,))
    if not rows:
        raise ToolError("Profile not found.")
    r = rows[0]
    kids = store().q("SELECT name, dob FROM children WHERE user_id=?", (user_id,))
    # first name only: the model needs to greet and personalise, not the full identity
    return {"first_name": r["name"].split()[0], "city": r["city"], "plan": r["plan"], "language": r["language"],
            "children": [{"name": k["name"], "dob": k["dob"]} for k in kids]}


@journeys.tool(annotations=WRITE)
def set_vaccination_reminder(user_id: str, idempotency_key: str, child_name: str | None = None, channel: str = "whatsapp") -> dict[str, Any]:
    """Turn on vaccine reminders (7 days and 1 day before each due dose) for a child. channel: whatsapp | sms. Requires user confirmation."""
    s = store()
    if (prev := s.idem_get(idempotency_key)) is not None:
        return {**prev, "idempotent_replay": True}
    if channel not in {"whatsapp", "sms"}:
        raise ToolError("Reminders can be sent on WhatsApp or SMS.")
    kids = s.q("SELECT * FROM children WHERE user_id=?", (user_id,))
    if child_name:
        kids = [k for k in kids if k["name"].lower() == child_name.lower()]
    if not kids:
        raise ToolError(f"No child {'named ' + child_name + ' ' if child_name else ''}on your account.")
    k = kids[0]
    rid = "REM-" + hashlib.sha1(f"{user_id}|{k['child_id']}".encode()).hexdigest()[:6].upper()
    s.upsert_reminder(rid, user_id, k["child_id"], channel)
    result = {"reminder_id": rid, "child_name": k["name"], "channel": channel, "schedule": "7 days and 1 day before each due dose", "status": "active"}
    s.idem_put(idempotency_key, result, user_id)
    return result


@journeys.tool(annotations=READ)
def list_reminders(user_id: str) -> dict[str, Any]:
    """List the member's active vaccine reminders."""
    rows = store().q(
        "SELECT r.reminder_id, c.name AS child_name, r.channel FROM reminders r JOIN children c ON c.child_id=r.child_id "
        "WHERE r.user_id=? AND r.active=1", (user_id,))
    return {"reminders": rows}


# ---------------------------------------------------------------------------- health records
health = MCPServer("health_records", instructions=(
    "Family health records: medication list resolved to molecules, duplicate-therapy and recorded-interaction checks, "
    "lab trends on one unit axis, and a pre-visit brief. Facts only; never advice."))
MED_NOTE = ("Interactions are those recorded in {source}. An empty list means none is recorded "
            "here, not that a combination is safe. Never start, stop or change a medicine without the prescriber.")


def _med_note() -> str:
    if not catalog.has_source():
        return "No medicine source is connected, so interactions were not checked. Never start, stop or change a medicine without the prescriber."
    live_source = client_records.live_org() is not None
    return MED_NOTE.format(source=catalog.source_name() if live_source else "Sahay's curated medicine database")


def parse_clinical_datetime(value: str | date | datetime) -> datetime:
    """Parse stored clinical dates without relying on lexical string ordering."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.max)
    else:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"invalid clinical date: {value!r}") from exc
        if "T" not in value and " " not in value:
            parsed = datetime.combine(parsed.date(), time.max)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def consent_is_active(expires_at: str | date | datetime, *, now: datetime | None = None) -> bool:
    current = now or datetime.now(UTC)
    current = current.replace(tzinfo=UTC) if current.tzinfo is None else current.astimezone(UTC)
    return parse_clinical_datetime(expires_at) >= current


def _audit(user_id: str, member_id: str | None, scope: str, outcome: str, reason: str | None) -> None:
    access_audit.record(store(), actor=user_id, subject=member_id, action="read", scope=scope, outcome=outcome,
                        reason=reason)


def _member(user_id: str, member: str | None, scope: str) -> dict[str, Any]:
    """Resolve a member *inside this account* and enforce consent. The account holder is
    always allowed their own records; anyone else's need an unexpired consent with `scope`."""
    catalog.use_client_source(None)
    if org := client_records.live_org():
        return _live_member(org, user_id, member)
    rows = store().q("SELECT * FROM members WHERE account_user_id=?", (user_id,))
    want = (member or "").strip().lower().removesuffix("'s").removesuffix("’s")
    want = catalog.RELATIONS.get(want, want)
    if not want or want == "self":
        hit = [r for r in rows if r["relation"] == "self"]
    else:
        hit = [r for r in rows if want in {r["relation"], r["member_id"].lower(), r["name"].lower(), r["name"].split()[0].lower()}]
    if not hit:
        if want and want != "self":
            _audit(user_id, None, scope, "denied", "unknown_member")
        else:
            raise ToolError("There are no health records on this account yet. You can add sample records on the Health page.")
        raise ToolError("No family member with that name is available in this account.")
    if len(hit) > 1:
        permitted = []
        for candidate in hit:
            if candidate["relation"] == "self":
                permitted.append(candidate)
                continue
            consents = store().q("SELECT * FROM consents WHERE member_id=? AND grantee_user_id=? AND revoked=0 ORDER BY expires_at DESC", (candidate["member_id"], user_id))
            if consents and consent_is_active(consents[0]["expires_at"]) and scope in consents[0]["scopes"].split(","):
                permitted.append(candidate)
        if len(permitted) > 1:
            _audit(user_id, None, scope, "denied", "ambiguous_member")
            options = ", ".join(f"{r['name'].split()[0]} ({r['relation']})" for r in permitted)
            raise ToolError(f"Which family member do you mean? {options}.")
        if permitted:
            hit = permitted
    m = hit[0]
    if m["relation"] != "self":
        cs = store().q("SELECT * FROM consents WHERE member_id=? AND grantee_user_id=? AND revoked=0 ORDER BY expires_at DESC", (m["member_id"], user_id))
        first = m["name"].split()[0]
        if not cs:
            _audit(user_id, m["member_id"], scope, "denied", "no_consent")
            raise ToolError(f"{first} has not given you consent to see their records. They can share access from their Sahay app.")
        c = cs[0]
        if not consent_is_active(c["expires_at"]):
            _audit(user_id, m["member_id"], scope, "denied", "consent_expired")
            raise ToolError(f"{first}'s consent for you to see their records expired on {c['expires_at']}. Ask {first} to renew it in the app.")
        if scope not in c["scopes"].split(","):
            _audit(user_id, m["member_id"], scope, "denied", "scope_not_granted")
            raise ToolError(f"{first}'s consent does not cover {scope}.")
        # Written before any record is returned: if the audit cannot be stored, the read fails.
        _audit(user_id, m["member_id"], scope, "allowed", None)
    return m


def _live_member(org: str, user_id: str, member: str | None) -> dict[str, Any]:
    """The patient of a live client. Family records need a consent that the client's system does not give us."""
    asked = (member or "").strip().lower() or "self"
    own = catalog.RELATIONS.get(asked, asked)
    who = client_records.patient(store(), org, user_id)
    if own not in {"self", who.name.lower(), who.name.split()[0].lower()}:
        raise ToolError(client_records.OWN_ONLY)
    catalog.use_client_source(client_records.medicine_source(store(), org))
    return {"member_id": who.patient_id, "name": who.name, "relation": "self", "live": client_records.ClientRecords(store(), org, who)}


def _who(m: dict[str, Any]) -> dict[str, str]:
    return {"member": m["name"].split()[0], "relation": m["relation"]}


def _medicines(m: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The medicine rows, and for a live client where they come from and what a person must check."""
    if records := m.get("live"):
        rows, check = records.medicines()
        return rows, {**({"check_status": check} if check else {}), **records.source()}
    return store().q("SELECT * FROM medications WHERE member_id=? ORDER BY started_on", (m["member_id"],)), {}


def _labs(m: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if records := m.get("live"):
        rows, other = records.labs()
        return rows, {**({"other_results": other[:MAX_OTHER_RESULTS], "other_results_total": len(other)} if other else {}), **records.source()}
    return store().q("SELECT * FROM lab_results WHERE member_id=?", (m["member_id"],)), {}


MAX_OTHER_RESULTS = 25


def _coverage(status: str, unchecked: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"interaction_coverage": status}
    if status == catalog.UNKNOWN or unchecked:
        out["coverage_note"] = catalog.UNKNOWN_ADVICE
    if unchecked:
        out["unchecked_medicines"] = unchecked
    return out


def _list_coverage(active: list[dict[str, Any]]) -> dict[str, Any]:
    if not active:
        return {"interaction_coverage": catalog.UNKNOWN}  # nothing on the list, so nothing went unchecked
    pairs = catalog.molecule_pairs([m for a in active for m in a["molecules"]])
    unchecked = [a["name"] for a in active if not a["resolved"]]
    status, _ = catalog.assess_pairs(pairs, unresolved=bool(unchecked))
    out = _coverage(status, unchecked)
    # A recorded interaction does not mean the other pairs were checked.
    if status == catalog.KNOWN_INTERACTION and any(catalog.pair_coverage(a, b).status == catalog.UNKNOWN for a, b in pairs):
        out["coverage_note"] = catalog.UNKNOWN_ADVICE
    return out


def _analyse(meds: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    active = []
    catalog.prepare([r["name"] for r in meds])
    for r in meds:
        res = catalog.resolve_medicine(r["name"])
        active.append({"name": res.brand or r["name"], "molecules": res.molecules, "strength": res.strength, "instructions": r["instructions"],
                       "prescriber": r["prescriber"], "specialty": r["specialty"], "started_on": r["started_on"], "resolved": res.resolved})
    by_mol: dict[str, list[dict[str, Any]]] = {}
    for a in active:
        for mol in a["molecules"]:
            by_mol.setdefault(mol, []).append(a)
    dups = [{"molecule": mol, "products": [x["name"] for x in xs], "prescribers": sorted({x["prescriber"] for x in xs})}
            for mol, xs in sorted(by_mol.items()) if len(xs) > 1]
    inter = []
    for i in sorted(catalog.interactions_between(list(by_mol)), key=lambda i: i.severity != "major"):
        inter.append({"between": [i.a, i.b], "products": [by_mol[i.a][0]["name"], by_mol[i.b][0]["name"]], "severity": i.severity,
                      "effect": i.effect, "source": i.source})
    return active, dups, inter


@health.tool(annotations=READ)
def list_care_members(user_id: str) -> dict[str, Any]:
    """List the people whose records this account can see (self and family who gave consent), with consent status."""
    rows = store().q("SELECT * FROM members WHERE account_user_id=?", (user_id,))
    out = []
    for r in rows:
        item: dict[str, Any] = {"member": r["name"].split()[0], "relation": r["relation"]}
        if r["relation"] != "self":
            cs = store().q("SELECT * FROM consents WHERE member_id=? AND grantee_user_id=? AND revoked=0 ORDER BY expires_at DESC", (r["member_id"], user_id))
            item["consent"] = ("active" if consent_is_active(cs[0]["expires_at"]) else "expired") if cs else "none"
            if cs:
                item["consent_scopes"], item["consent_expires"] = cs[0]["scopes"].split(","), cs[0]["expires_at"]
        out.append(item)
    return {"members": out}


@health.tool(annotations=READ)
def get_medication_list(user_id: str, member: str | None = None) -> dict[str, Any]:
    """Current medicines of the user or a family member (e.g. member='father'), each resolved to molecules,
    with duplicate molecules across products and interactions recorded in the medicine database."""
    m = _member(user_id, member, "medications")
    rows, more = _medicines(m)
    active, dups, inter = _analyse([r for r in rows if r["status"] == "active"])
    return {**_who(m), "medications": active, "stopped": [r["name"] for r in rows if r["status"] == "stopped"],
            "source_name": catalog.source_name(),
            "duplicates": dups, "interactions": inter, **_list_coverage(active), **more, "note": _med_note()}


@health.tool(annotations=WRITE)
def request_refill(user_id: str, medicine: str, idempotency_key: str) -> dict[str, Any]:
    """Record a request to refill a medicine on the user's own current list. A pharmacist must review it;
    nothing is supplied by this call. Requires user confirmation."""
    s, wanted = store(), " ".join(medicine.lower().split())
    current = [r["name"] for r in _medicines(_member(user_id, None, "medications"))[0] if r["status"] == "active"]
    match = next((n for n in current if n.lower() == wanted), None)
    if match is None:
        partial = [n for n in current if n.lower().split()[0] == (wanted.split() or [""])[0]]
        match = partial[0] if len(partial) == 1 and len(wanted.split()) == 1 else None
    if match is None:  # a different strength is a different medicine
        raise ToolError(f"{medicine} is not on your current medicine list.")
    waiting = s.q("SELECT request_id, medicine, status FROM refill_requests WHERE user_id=? AND medicine=? AND status='waiting_for_pharmacist'",
                  (user_id, match))
    if waiting:
        return {**waiting[0], "already_requested": True}
    request_id = "RFL-" + hashlib.sha1(idempotency_key.encode()).hexdigest()[:8].upper()
    s.x("INSERT INTO refill_requests (request_id, user_id, medicine, status, created_at) VALUES (?,?,?,?,?) "
        "ON CONFLICT (request_id) DO NOTHING",
        (request_id, user_id, match, "waiting_for_pharmacist", datetime.now(UTC).isoformat(timespec="seconds")))
    return {"request_id": request_id, "medicine": match, "status": "waiting_for_pharmacist"}


@health.tool(annotations=READ)
def check_medication_safety(user_id: str, medicine: str, member: str | None = None, with_medicine: str | None = None) -> dict[str, Any]:
    """Check one medicine (brand or molecule, e.g. 'Brufen' or 'Combiflam') against the current medicine list:
    same molecule already taken, and interactions recorded in the database. Reports facts; never says 'safe'.
    with_medicine: a second medicine that the question names. It is checked too, also when there is no list to read."""
    try:
        m = _member(user_id, member, "medications")
    except ToolError:
        if not with_medicine:
            raise
        m = None  # the two named medicines can still be compared: that reads nobody's record
    who = _who(m) if m else {"member": member, "relation": "not_available"}
    res = catalog.resolve_medicine(medicine)
    if not res.resolved:
        return {**who, "medicine": medicine, "result": "unknown_medicine", **_coverage(catalog.UNKNOWN, [medicine]),
                "note": f"{medicine} is not in {catalog.source_name()}, so it cannot be checked here. Please ask the pharmacist or prescriber."}
    rows, more = _medicines(m) if m else ([], {})
    active, _, _ = _analyse([r for r in rows if r["status"] == "active"])
    named = catalog.resolve_medicine(with_medicine) if with_medicine else None
    held: dict[str, str] = {}
    for a in active:
        for mol in a["molecules"]:
            held.setdefault(mol, a["name"])
    if m and m["relation"] == "self":
        # the Dolo-from-last-week + Combiflam-today case: recent pharmacy orders count too
        since = (date.today() - timedelta(days=30)).isoformat()
        for o in store().q("SELECT order_id, items FROM orders WHERE user_id=? AND placed_at>=? AND status!='cancelled'", (user_id, since)):
            for item in json.loads(o["items"]):
                for mol in catalog.resolve_medicine(item).molecules:
                    held.setdefault(mol, f"{item.split(' x')[0]} (order {o['order_id']})")
    for mol in named.molecules if named else []:
        held.setdefault(mol, str(with_medicine))  # last: a record with its order number says more than a name in the question
    dup = [{"molecule": mol, "already_in": held[mol]} for mol in res.molecules if mol in held]
    inter = []
    checked: list[catalog.PairCoverage] = []
    for mol in res.molecules:
        for other, prod in held.items():
            if other == mol:
                continue  # the same molecule is a duplicate, reported above
            pair = catalog.pair_coverage(mol, other)
            checked.append(pair)
            if i := pair.interaction:
                inter.append({"between": [mol, other], "with_product": prod, "severity": i.severity, "effect": i.effect, "source": i.source})
    unchecked = [a["name"] for a in active if not a["resolved"]] + ([str(with_medicine)] if named and not named.resolved else [])
    if inter:
        coverage = catalog.KNOWN_INTERACTION
    elif checked and not unchecked and all(p.status == catalog.KNOWN_NONE for p in checked):
        coverage = catalog.KNOWN_NONE
    else:
        coverage = catalog.UNKNOWN
    extra = _coverage(coverage, unchecked)
    if inter and any(p.status == catalog.UNKNOWN for p in checked):
        extra["coverage_note"] = catalog.UNKNOWN_ADVICE
    return {**who, "medicine": res.brand or medicine, "molecules": res.molecules, **({"with_medicine": with_medicine} if with_medicine else {}),
            "result": "flags_found" if dup or inter else "none_recorded", "duplicates_with": dup, "interactions": inter,
            **extra, **more, "source_name": catalog.source_name(), "note": _med_note()}


@health.tool(annotations=READ)
def get_lab_trends(user_id: str, analyte: str | None = None, member: str | None = None) -> dict[str, Any]:
    """Lab results over time for the user or a family member, converted to one unit per test with the
    conversion cited, flagged against the reference range, with direction of change. analyte: hba1c, ldl,
    fasting_glucose, vitamin_d, creatinine, tsh (or omit for all)."""
    return _lab_trends(_member(user_id, member, "labs"), analyte)


def _lab_trends(m: dict[str, Any], analyte: str | None) -> dict[str, Any]:
    key = labs.analyte_from_text(analyte) if analyte and analyte not in labs.ANALYTES else analyte
    rows, more = _labs(m)
    keys = [key] if key else sorted({r["analyte"] for r in rows})
    trends = [labs.trend(k, [r for r in rows if r["analyte"] == k]) for k in keys if any(r["analyte"] == k for r in rows)]
    out: dict[str, Any] = {**_who(m), "trends": trends, **more}
    if not trends:
        out["note"] = f"No {labs.ANALYTES[key].name if key in labs.ANALYTES else 'lab'} results on record."
    return out


@health.tool(annotations=READ)
def get_visit_brief(user_id: str, member: str | None = None) -> dict[str, Any]:
    """A one-page brief for the next doctor visit: the appointment, current medicines, flags from the medicine
    database, lab values outside range or steadily rising, and the questions worth asking."""
    m = _member(user_id, member, "medications")
    first = m["name"].split()[0] if m["relation"] != "self" else "you"
    appt = m["live"].appointments() if m.get("live") else store().q(
        "SELECT doctor, specialty, time, mode FROM appointments WHERE member_id=? AND time >= ? ORDER BY time LIMIT 1",
        (m["member_id"], date.today().isoformat()))
    rows, more = _medicines(m)
    active, dups, inter = _analyse([r for r in rows if r["status"] == "active"])
    try:
        trends = _lab_trends(m, None)["trends"] if m.get("live") else get_lab_trends(user_id, None, member)["trends"]
    except ToolError:
        trends = []  # consent covers medicines but not labs
        if m.get("live"):
            more = {**more, "unread": ["labs"]}
    if m.get("live"):  # again, now that every part was read
        source = m["live"].source()["record_source"]
        more = {**more, "record_source": {**source, "complete": source["complete"] and "unread" not in more}}
    attention = sorted([t for t in trends if t.get("latest_flag") in {"high", "low"} or t.get("steady_rise")],
                       key=lambda t: t.get("latest_flag") not in {"high", "low"})
    qs = []
    gets = "You get" if first == "you" else f"{first} gets"
    for d_ in dups:
        qs.append(f"{gets} {d_['molecule']} from both {' and '.join(d_['products'])} ({', '.join(d_['prescribers'])}). Should both continue?")
    for i in inter:
        qs.append(f"{catalog.source_name()} records an interaction between {i['products'][0]} and {i['products'][1]} ({i['severity']}: {i['effect']}). Is this combination intended?")
    for t in attention:
        why = "is above the reference range" if t["latest_flag"] == "high" else "is below the reference range" if t["latest_flag"] == "low" else "has risen on every report while staying in range" if t["latest_flag"] == "in_range" else "has risen on every report"
        qs.append(f"{t['analyte']} {why} ({t.get('change') or str(t['points'][-1]['value']) + ' ' + t['unit']}). What should we watch?")
    return {**_who(m), "appointment": appt[0] if appt else None, "medications": [f"{a['name']} - {a['instructions']}" for a in active],
            "duplicates": dups, "interactions": inter, **_list_coverage(active), "labs_to_discuss": attention,
            "questions": qs[:6], **more, "note": _med_note()}


@health.tool(annotations=WRITE)
def revoke_care_access(user_id: str, member: str, idempotency_key: str) -> dict[str, Any]:
    """Stop seeing a family member's records (revokes this account's consent for that member). Requires user confirmation."""
    s = store()
    if (prev := s.idem_get(idempotency_key)) is not None:
        return {**prev, "idempotent_replay": True}
    rows = s.q("SELECT * FROM members WHERE account_user_id=? AND relation != 'self'", (user_id,))
    want = catalog.RELATIONS.get(member.strip().lower(), member.strip().lower())
    hit = [r for r in rows if want in {r["relation"], r["name"].lower(), r["name"].split()[0].lower()}]
    if not hit:
        raise ToolError(f"No family member '{member}' on your account.")
    record_revocation_sync(s, member_id=hit[0]["member_id"], grantee=user_id, channel="chat_tool", actor=user_id)
    result = {"member": hit[0]["name"].split()[0], "status": "access_revoked", "effective": date.today().isoformat()}
    s.idem_put(idempotency_key, result, user_id)
    return result


SERVERS: dict[str, MCPServer] = {"orders": orders, "care_services": care, "claims": claims, "care_journeys": journeys, "health_records": health}
for _server in SERVERS.values():
    _server.middleware.append(restore_org)


class BearerAuth:
    """ASGI middleware for a standalone MCP server. The hub injects `user_id`, so a server
    reachable without auth would let anyone on the network read any user's data by sending a
    different `user_id` (INC-011). Service-to-service auth closes that: only callers holding
    SAHAY_MCP_TOKEN (the hub) get through. Pure ASGI, so SSE streaming is untouched."""

    def __init__(self, app: Any, token: str, previous_token: str | None = None) -> None:
        self.app = app
        self.tokens = tuple(t.encode() for t in (token, previous_token) if t)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            got = headers.get(b"authorization", b"")
            if not any(hmac.compare_digest(got, b"Bearer " + token) for token in self.tokens):
                body = b'{"error":"unauthorized"}'
                await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


class HealthEndpoint:
    """Unauthenticated liveness endpoint for internal ALB target checks only.

    It is deliberately outside service-token middleware: an ALB health checker
    cannot present the hub credential, and this response exposes no user data.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope.get("path") == "/healthz":
            body = b'{"status":"ok"}'
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run one Sahay MCP server standalone")
    ap.add_argument("server", choices=sorted(SERVERS))
    ap.add_argument("--http", type=int, help="serve Streamable HTTP on this port (default: stdio)")
    ap.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 in containers)")
    a = ap.parse_args()
    settings = get_settings()
    if settings.env != "dev" and not settings.database_url:
        raise RuntimeError("SAHAY_DATABASE_URL is required for MCP outside dev")
    srv = SERVERS[a.server]
    if a.http:
        import uvicorn

        # stateless: any replica can serve any request behind a load balancer
        app: Any = srv.streamable_http_app(stateless_http=True, host=a.host)
        token = os.environ.get("SAHAY_MCP_TOKEN")
        if token:
            app = BearerAuth(app, token, settings.mcp_token_previous)
        elif a.host not in {"127.0.0.1", "localhost"}:
            raise SystemExit("Refusing to serve on a non-local address without SAHAY_MCP_TOKEN (user_id is caller-supplied).")
        app = HealthEndpoint(app)
        uvicorn.run(app, host=a.host, port=a.http, log_level="warning")
    else:
        srv.run()


if __name__ == "__main__":
    main()
