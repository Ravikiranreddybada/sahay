"""Onboarding for a new demo account: sample records, and adding a parent or child.

A new account starts empty. Sample records are a copy of one synthetic demo family. A child
added by hand gets the upcoming doses of the same sample schedule the demo data uses; past
doses are unknown, so none is recorded as given or overdue. A parent added by hand has no
consent, so their records stay closed until they give it.
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import date, timedelta
from typing import Any

from . import sandbox
from .sql import SqlBackend, Statement

MAX_FAMILY = 6
# (age in days, doses due then). Sample schedule, not medical advice.
SAMPLE_SCHEDULE = (
    (0, ("BCG", "Hepatitis B - dose 1", "OPV - dose 0")),
    (42, ("DTwP/DTaP - dose 1", "IPV - dose 1", "Rotavirus - dose 1")),
    (70, ("DTwP/DTaP - dose 2", "IPV - dose 2", "Rotavirus - dose 2")),
    (98, ("DTwP/DTaP - dose 3",)),
    (270, ("MMR - dose 1", "Typhoid conjugate")),
)
_HAS_RECORDS = " UNION ALL ".join(
    f"SELECT 1 AS hit FROM {table} WHERE {column}=?{extra}" for table, column, extra in (
        ("orders", "user_id", ""), ("claims", "user_id", ""), ("lab_bookings", "user_id", ""),
        ("children", "user_id", ""), ("members", "account_user_id", " AND relation <> 'self'")))


class FamilyError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def _insert(table: str, row: dict[str, Any]) -> Statement:
    return f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values())


async def _profile_statements(sql: SqlBackend, account: str, name: str, city: str) -> list[Statement]:
    """The rows every account with records needs: its profile and its own 'self' member."""
    out: list[Statement] = []
    if not await sql.fetch("domain", "SELECT 1 AS hit FROM users WHERE user_id=?", (account,)):
        out.append(_insert("users", {"user_id": account, "name": name, "city": city.lower(), "plan": "basic",
                                     "phone": None, "language": "en"}))
    if not await sql.fetch("domain", "SELECT 1 AS hit FROM members WHERE member_id=?", (account,)):
        out.append(_insert("members", {"member_id": account, "account_user_id": account, "name": name,
                                       "relation": "self", "dob": None}))
    return out


async def add_sample_records(sql: SqlBackend, account: str, name: str, city: str) -> None:
    """Copy the first demo family into an account that has no records yet."""
    if await sql.fetch("domain", _HAS_RECORDS + " LIMIT 1", (account,) * 5):
        raise FamilyError(409, "This account already has records.")
    seed = await asyncio.to_thread(sandbox._fresh_seed)
    seed = {**seed, "members": [{**r, "name": name} if r["member_id"] == "U1001" else r for r in seed["members"]]}
    copies = [s for s in sandbox._copy_statements("U1001", account, seed, me=account)
              if not s[0].startswith(("INSERT INTO users ", "INSERT INTO whatsapp_links "))]
    profile = [s for s in await _profile_statements(sql, account, name, city) if "users" in s[0]]
    own_member: Statement = ("DELETE FROM members WHERE member_id=?", (account,))
    refresh: list[Statement] = [("UPDATE slots SET time=? WHERE slot_id=?", (r["time"], r["slot_id"]))
                                for r in seed["slots"]]
    await sql.transaction("domain", [own_member, *profile, *copies, *refresh])


async def add_family_member(sql: SqlBackend, account: str, name: str, city: str, *, member: str, relation: str,
                            born: date) -> dict[str, str]:
    today = date.today()
    if born > today or born.year < 1900:
        raise FamilyError(422, "That date of birth is not valid.")
    if relation == "child" and (today - born).days > 18 * 365:
        raise FamilyError(422, "A child profile is for someone under 18.")
    existing = await sql.fetch(
        "domain", "SELECT name, relation FROM members WHERE account_user_id=? AND relation <> 'self' "
        "UNION ALL SELECT name, 'child' FROM children WHERE user_id=?", (account, account))
    if len(existing) >= MAX_FAMILY:
        raise FamilyError(409, f"An account holds up to {MAX_FAMILY} family members.")
    if any(r["name"].split()[0].lower() == member.split()[0].lower() for r in existing):
        raise FamilyError(409, "A family member with that first name is already on the account.")
    if relation != "child" and any(r["relation"] == relation for r in existing):
        raise FamilyError(409, f"A {relation} is already on the account.")
    statements = await _profile_statements(sql, account, name, city)
    suffix = secrets.token_hex(5)
    if relation == "child":
        child_id = f"C-{suffix}"
        statements.append(_insert("children", {"child_id": child_id, "user_id": account, "name": member,
                                               "dob": born.isoformat()}))
        for age, doses in SAMPLE_SCHEDULE:
            due = born + timedelta(days=age)
            if due >= today:
                statements += [_insert("vaccine_doses", {"child_id": child_id, "vaccine": dose,
                                                         "due_date": due.isoformat(), "given_on": None})
                               for dose in doses]
    else:
        statements.append(_insert("members", {"member_id": f"M-{suffix}", "account_user_id": account, "name": member,
                                              "relation": relation, "dob": born.isoformat()}))
    await sql.transaction("domain", statements)
    return {"name": member, "relation": relation}
