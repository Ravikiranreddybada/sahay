"""Medicine dose and refill reminders. The person chooses the times: Sahay never reads a dosing
schedule out of a prescription. In-app only; nothing is sent."""

from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..store.sql import SqlBackend

IST = ZoneInfo("Asia/Kolkata")  # members are in India; "today" is their day, not the server's
REFILL_NOTICE_DAYS = 7


def now() -> datetime:
    return datetime.now(IST)


async def create(sql: SqlBackend, user_id: str, member: str, medicine: str, times: list[str], refill_on: date | None) -> str:
    """One reminder per medicine and person: saving again replaces the times."""
    schedule_id = secrets.token_urlsafe(12)
    old = "SELECT schedule_id FROM med_schedules WHERE user_id=? AND member=? AND medicine=?"
    await sql.transaction("domain", [
        (f"DELETE FROM med_doses WHERE schedule_id IN ({old})", (user_id, member, medicine)),
        ("DELETE FROM med_schedules WHERE user_id=? AND member=? AND medicine=?", (user_id, member, medicine)),
        ("INSERT INTO med_schedules VALUES (?,?,?,?,?,?,?)",
         (schedule_id, user_id, member, medicine, json.dumps(sorted(set(times))),
          refill_on.isoformat() if refill_on else None, now().isoformat())),
    ])
    return schedule_id


async def for_member(sql: SqlBackend, user_id: str, member: str, current: set[str]) -> list[dict[str, Any]]:
    """This person's reminders with today's doses. `current` is the active medicine list, read under consent."""
    today = now().date()
    taken = {(r["schedule_id"], r["time"]): r["status"] for r in await sql.fetch(
        "domain", "SELECT schedule_id, time, status FROM med_doses WHERE user_id=? AND day=?", (user_id, today.isoformat()))}
    rows = await sql.fetch("domain", "SELECT * FROM med_schedules WHERE user_id=? AND member=? ORDER BY medicine",
                           (user_id, member))
    clock = now().strftime("%H:%M")
    out = []
    for r in rows:
        refill = date.fromisoformat(r["refill_on"]) if r["refill_on"] else None
        listed = r["medicine"] in current
        out.append({
            "id": r["schedule_id"], "medicine": r["medicine"], "refill_on": r["refill_on"], "listed": listed,
            "refill_due": bool(listed and refill and refill <= today + timedelta(days=REFILL_NOTICE_DAYS)),
            "today": [{"time": t, "status": taken.get((r["schedule_id"], t)) or ("due" if t <= clock else "later")}
                      for t in json.loads(r["times"])] if listed else [],
        })
    return out


async def get(sql: SqlBackend, user_id: str, schedule_id: str) -> dict[str, Any] | None:
    rows = await sql.fetch("domain", "SELECT * FROM med_schedules WHERE user_id=? AND schedule_id=?", (user_id, schedule_id))
    return {**rows[0], "times": json.loads(rows[0]["times"])} if rows else None


async def log_dose(sql: SqlBackend, user_id: str, schedule_id: str, time: str, status: str) -> None:
    await sql.execute(
        "domain",
        "INSERT INTO med_doses VALUES (?,?,?,?,?,?) ON CONFLICT (schedule_id, day, time) "
        "DO UPDATE SET status=excluded.status, logged_at=excluded.logged_at",
        (schedule_id, user_id, now().date().isoformat(), time, status, now().isoformat()))


async def delete(sql: SqlBackend, user_id: str, schedule_id: str) -> bool:
    counts = await sql.transaction("domain", [
        ("DELETE FROM med_doses WHERE schedule_id=? AND user_id=?", (schedule_id, user_id)),
        ("DELETE FROM med_schedules WHERE schedule_id=? AND user_id=?", (schedule_id, user_id)),
    ])
    return counts[-1] > 0
