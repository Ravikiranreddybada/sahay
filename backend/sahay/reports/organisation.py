"""A report about the organisation's own work: counts only. No patient, no question text and no answer text is in it."""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from ..store.sql import SqlBackend
from ..tenancy import analytics, people
from ..tenancy.clock import Every, Period

MAX_TURNS = 20_000
KEEP = 60  # reports in the history of one organisation
CHUNK = 200


async def _turns(deps: Any, accounts: list[str], period: Period) -> tuple[list[dict[str, Any]], bool]:
    """The turns of these patients in the period, and whether there were more than we read."""
    if hasattr(deps.traces, "flush"):
        await deps.traces.flush()
    found: list[dict[str, Any]] = []
    for i in range(0, len(accounts), CHUNK):
        part = accounts[i:i + CHUNK]
        rows = await deps.sql.fetch(
            "traces", f"SELECT body FROM traces WHERE user_id IN ({','.join('?' * len(part))}) AND started_at >= ? AND started_at < ? "
            "ORDER BY started_at LIMIT ?", (*part, period.start, period.end, MAX_TURNS - len(found) + 1))
        bodies = [json.loads(r["body"]) if isinstance(r["body"], str) else r["body"] for r in rows]
        found += [analytics.turn(b) for b in bodies if b.get("meta", {}).get("intent")]
        if len(found) > MAX_TURNS:
            return found[:MAX_TURNS], True
    return found, False


def _chats(turns: list[dict[str, Any]]) -> dict[str, int]:
    escalated = sum(t["escalated"] for t in turns)
    unknown = sum(t["abstained"] and not t["escalated"] for t in turns)
    return {"questions": len(turns), "conversations": len({t["thread"] for t in turns}), "answered": len(turns) - escalated - unknown,
            "to_a_person": escalated, "not_known": unknown, "emergencies": sum(t["intent"] == "emergency" for t in turns)}


def layout(*, name: str, every: Every, period: Period, turns: list[dict[str, Any]], before: list[dict[str, Any]] | None,
           work: dict[str, int], notes: list[str], sample: bool = False) -> dict[str, Any]:
    topics = Counter(t["intent"] for t in turns)
    return {"organisation": name, "every": every, "first_day": period.first.isoformat(), "last_day": period.last.isoformat(),
            "period": period.text(), "chats": _chats(turns), "before": _chats(before) if before is not None else None,
            "topics": [{"label": analytics.INTENT_LABELS.get(k, k.replace("_", " ")), "questions": n} for k, n in topics.most_common()],
            "work": work, "notes": notes, "sample": sample}


async def build(deps: Any, org_id: str, name: str, every: Every, period: Period, keep_days: int) -> dict[str, Any]:
    sql: SqlBackend = deps.sql
    accounts = await people.patient_accounts(sql, org_id)
    turns, more = await _turns(deps, accounts, period)
    earlier = period.before(every)
    kept_from = time.time() - keep_days * 86_400
    notes = ["Chats of people who no longer have access are not counted."]
    if more:
        notes.append(f"There were more than {MAX_TURNS} questions. Only the first {MAX_TURNS} are counted.")
    if period.start < kept_from:
        notes.append(f"Chats are kept for {keep_days} days, so the first days of this period can be missing.")
    before = (await _turns(deps, accounts, earlier))[0] if earlier.start >= kept_from else None
    return layout(name=name, every=every, period=period, turns=turns, before=before, notes=notes, work={
        **await _refills(sql, accounts, period), "patients_with_access": len(accounts),
        "documents_approved": await _count(sql, "SELECT COUNT(*) AS n FROM org_documents WHERE org_id=? AND status='approved'", org_id)})


async def _count(sql: SqlBackend, query: str, *args: Any) -> int:
    return int((await sql.fetch("domain", query, args))[0]["n"])


async def _refills(sql: SqlBackend, accounts: list[str], period: Period) -> dict[str, int]:
    asked = waiting = 0
    for i in range(0, len(accounts), CHUNK):
        part = accounts[i:i + CHUNK]
        for r in await sql.fetch("domain", f"SELECT status, created_at FROM refill_requests WHERE user_id IN ({','.join('?' * len(part))})", tuple(part)):
            waiting += r["status"] == "waiting_for_pharmacist"
            asked += period.start <= _when(r["created_at"]) < period.end
    return {"refills_asked": asked, "refills_waiting_now": waiting}


def _when(text: str) -> float:
    made = datetime.fromisoformat(text)
    return (made if made.tzinfo else made.replace(tzinfo=UTC)).timestamp()


# ---------------------------------------------------------------- history
async def save(sql: SqlBackend, org_id: str, made_by: str, body: dict[str, Any]) -> str:
    """One report for one period. A later one for the same period replaces it."""
    await sql.transaction("domain", [
        ("INSERT INTO org_reports (report_id, org_id, every, first_day, last_day, body, made_by, created_at) VALUES (?,?,?,?,?,?,?,?) "
         "ON CONFLICT (org_id, every, first_day) DO UPDATE SET body=excluded.body, made_by=excluded.made_by, created_at=excluded.created_at",
         ("OR-" + uuid.uuid4().hex[:12], org_id, body["every"], body["first_day"], body["last_day"], json.dumps(body), made_by, time.time())),
        ("DELETE FROM org_reports WHERE org_id=? AND report_id NOT IN (SELECT report_id FROM org_reports WHERE org_id=? ORDER BY created_at DESC LIMIT ?)",
         (org_id, org_id, KEEP))])
    rows = await sql.fetch("domain", "SELECT report_id FROM org_reports WHERE org_id=? AND every=? AND first_day=?",
                           (org_id, body["every"], body["first_day"]))
    return str(rows[0]["report_id"])


async def history(sql: SqlBackend, org_id: str) -> list[dict[str, Any]]:
    return await sql.fetch("domain", "SELECT report_id, every, first_day, last_day, created_at FROM org_reports WHERE org_id=? "
                           "ORDER BY first_day DESC, every LIMIT ?", (org_id, KEEP))


async def by_id(sql: SqlBackend, org_id: str, report_id: str) -> dict[str, Any] | None:
    rows = await sql.fetch("domain", "SELECT body FROM org_reports WHERE org_id=? AND report_id=?", (org_id, report_id))
    return json.loads(rows[0]["body"]) if rows else None


# ---------------------------------------------------------------- CSV
WORDS = {"questions": "Questions", "conversations": "Conversations", "answered": "Answered", "to_a_person": "Sent to a person",
         "not_known": "Sahay did not know", "emergencies": "Emergencies", "refills_asked": "Refills asked",
         "refills_waiting_now": "Refills that wait now", "patients_with_access": "Patients with access", "documents_approved": "Approved documents"}


def _cell(value: Any) -> Any:
    """A spreadsheet runs a cell that starts with one of these signs. The mark in front makes it text."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def to_csv(report: dict[str, Any]) -> str:
    before = report["before"] or {}
    rows: list[list[Any]] = [["Organisation", report["organisation"]], ["Period", report["period"]]]
    if report["sample"]:
        rows.append(["Data", "Sample numbers, not real"])
    rows += [[], ["Chats", "This period", "The period before"], *([WORDS[k], n, before.get(k, "")] for k, n in report["chats"].items()),
             [], ["Topic", "Questions"], *([t["label"], t["questions"]] for t in report["topics"]),
             [], ["Work", "Number"], *([WORDS[k], n] for k, n in report["work"].items()), [], *([n] for n in report["notes"])]
    out = io.StringIO()
    csv.writer(out).writerows([[_cell(x) for x in row] for row in rows])
    return "\ufeff" + out.getvalue()  # the mark lets Excel read other scripts
