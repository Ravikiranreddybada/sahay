"""Per-visitor copies of the demo families (public demo only).

One visitor's cancellations and bookings must not be what the next visitor sees, and one
visitor's typed questions must not show up in someone else's trace list. So each visitor gets
their own account id (``U1001-<visitor>``) with a fresh copy of that family's synthetic
records, dated today, and it is removed after ``demo_sandbox_ttl_s``.

Record numbers (orders, claims, lab bookings) stay as in the demo script. Ids that name a
person or are globally unique get the visitor suffix.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import secrets
import tempfile
import time
from datetime import date
from pathlib import Path
from typing import Any

from ..tenancy.catalog import DEFAULT_ORG, ORGS, org_slots
from .sql import SqlBackend, Statement

_SANDBOX = re.compile(r"^U100[123]-([0-9a-f]{12})(?:-[a-z]{3,16})?$")  # the last part names the organisation
_seed_cache: tuple[str, dict[str, list[dict[str, Any]]]] | None = None


def is_sandbox_user(user_id: str) -> bool:
    return bool(_SANDBOX.match(user_id))


def sandbox_id(persona: str, visitor: str) -> str:
    return f"{persona}-{visitor}"


def sandbox_phone(user_id: str) -> str:
    """A synthetic number for the visitor's copy ("99..." is not a dialable Indian prefix)."""
    return f"99{int(hashlib.sha256(user_id.encode()).hexdigest(), 16) % 10**10:010d}"


def sign_visitor(secret: str, visitor: str) -> str:
    mac = hmac.new(secret.encode(), f"demo-visitor|{visitor}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{visitor}.{mac}"


def read_visitor(secret: str, token: str | None) -> tuple[str, str]:
    """(visitor, signed token). A missing or forged token gets a new visitor, never another's."""
    visitor = (token or "").split(".")[0]
    if re.fullmatch(r"[0-9a-f]{12}", visitor) and hmac.compare_digest(
            sign_visitor(secret, visitor).encode(), (token or "").encode()):
        return visitor, token or ""
    visitor = secrets.token_hex(6)
    return visitor, sign_visitor(secret, visitor)


def _fresh_seed() -> dict[str, list[dict[str, Any]]]:
    """The demo records dated today, built once a day in a throwaway SQLite file."""
    global _seed_cache
    today = date.today().isoformat()
    if _seed_cache and _seed_cache[0] == today:
        return _seed_cache[1]
    from ..mcp_servers.store import DomainStore

    names = ("users", "children", "vaccine_doses", "orders", "lab_bookings", "claims", "surgeries", "members",
             "consents", "medications", "lab_results", "appointments", "member_contacts", "reminders", "slots")
    with tempfile.TemporaryDirectory() as folder:
        store = DomainStore(Path(folder) / "seed.sqlite")
        tables = {name: store.q(f"SELECT * FROM {name}") for name in names}
        store.db.close()
    _seed_cache = (today, tables)
    return tables


def _insert(table: str, row: dict[str, Any]) -> Statement:
    columns = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    return f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(row.values())


def _copy_statements(persona: str, visitor: str, seed: dict[str, list[dict[str, Any]]],
                     me: str | None = None) -> list[Statement]:
    me = me or sandbox_id(persona, visitor)

    def mine(value: str) -> str:
        return f"{value}-{visitor}"

    members = [r for r in seed["members"] if r["account_user_id"] == persona]
    member_ids = {r["member_id"]: me if r["member_id"] == persona else mine(r["member_id"]) for r in members}
    child_ids = {r["child_id"]: mine(r["child_id"]) for r in seed["children"] if r["user_id"] == persona}
    out: list[Statement] = []
    # Parents before children: Postgres checks the member and child foreign keys on insert.
    # The copy gets its own number: a WhatsApp number keeps one owner.
    phone = sandbox_phone(me)
    out += [_insert("users", {**r, "user_id": me, "phone": phone}) for r in seed["users"] if r["user_id"] == persona]
    out.append(_insert("whatsapp_links", {"phone": phone, "user_id": me, "verified_at": date.today().isoformat()}))
    out += [_insert("children", {**r, "child_id": child_ids[r["child_id"]], "user_id": me})
            for r in seed["children"] if r["child_id"] in child_ids]
    out += [_insert("vaccine_doses", {**r, "child_id": child_ids[r["child_id"]]})
            for r in seed["vaccine_doses"] if r["child_id"] in child_ids]
    out += [_insert("members", {**r, "member_id": member_ids[r["member_id"]], "account_user_id": me}) for r in members]
    for table in ("orders", "lab_bookings", "claims", "surgeries"):
        out += [_insert(table, {**r, "user_id": me}) for r in seed[table] if r["user_id"] == persona]
    out += [_insert("consents", {**r, "consent_id": mine(r["consent_id"]), "member_id": member_ids[r["member_id"]],
                                 "grantee_user_id": me}) for r in seed["consents"] if r["grantee_user_id"] == persona]
    for table, key in (("medications", "med_id"), ("appointments", "appointment_id")):
        out += [_insert(table, {**r, key: mine(r[key]), "member_id": member_ids[r["member_id"]]})
                for r in seed[table] if r["member_id"] in member_ids]
    for table in ("lab_results", "member_contacts"):
        out += [_insert(table, {**r, "member_id": member_ids[r["member_id"]]})
                for r in seed[table] if r["member_id"] in member_ids]
    out += [_insert("reminders", {**r, "reminder_id": mine(r["reminder_id"]), "user_id": me,
                                  "child_id": child_ids[r["child_id"]]})
            for r in seed["reminders"] if r["user_id"] == persona]
    return out


# Every domain table holding rows for one account. Dependants are cleared before parents.
_BY_MEMBER = ("medications", "lab_results", "appointments", "member_contacts")
_BY_USER = ("reminders", "reminder_log", "children", "orders", "lab_bookings", "consults", "claims", "surgeries",
            "disclaimer_acceptances", "whatsapp_links", "mcp_codes", "mcp_tokens", "med_doses", "med_schedules", "brief_shares", "memory_notes", "refill_requests", "users")


def _purge_statements(user_id: str) -> list[Statement]:
    verb = "DELETE FROM"
    mine = "member_id IN (SELECT member_id FROM members WHERE account_user_id=?)"
    sql = [f"{verb} {table} WHERE {mine}" for table in _BY_MEMBER]
    sql += [f"{verb} consents WHERE grantee_user_id=?", f"{verb} consent_requests WHERE grantee_user_id=?",
            f"{verb} members WHERE account_user_id=?",
            f"{verb} vaccine_doses WHERE child_id IN (SELECT child_id FROM children WHERE user_id=?)"]
    sql += [f"{verb} {table} WHERE user_id=?" for table in _BY_USER]
    return [(statement, (user_id,)) for statement in sql]


async def purge_domain(sql: SqlBackend, user_id: str) -> None:
    """Remove every domain record of a synthetic account (a sandbox or a closed demo account)."""
    await sql.transaction("domain", _purge_statements(user_id))


async def _exists(sql: SqlBackend, user_id: str) -> bool:
    return bool(await sql.fetch("domain", "SELECT 1 AS hit FROM demo_sandboxes WHERE user_id=?", (user_id,)))


def _org_slot_statements(org_id: str) -> list[Statement]:
    """The organisation's open times, always ahead of today. Every visitor writes the same rows."""
    if org_id == DEFAULT_ORG:
        return []
    keep = "doctor=excluded.doctor, specialty=excluded.specialty, city=excluded.city, time=excluded.time, fee=excluded.fee, mode=excluded.mode"
    out: list[Statement] = []
    for row in org_slots(ORGS[org_id]):
        insert, values = _insert("slots", row)
        out.append((f"{insert} ON CONFLICT (slot_id) DO UPDATE SET {keep}", values))
        out.append(("INSERT INTO org_slots (slot_id, org_id) VALUES (?,?) ON CONFLICT (slot_id) DO NOTHING", (row["slot_id"], org_id)))
    return out


async def ensure_sandbox(sql: SqlBackend, persona: str, visitor: str, org_id: str = DEFAULT_ORG) -> str:
    """Create this visitor's copy of a demo family if they do not have it yet."""
    me = sandbox_id(persona, visitor)
    if await _exists(sql, me):
        # signing in again restarts the clock, so a live session never loses its records
        await sql.execute("domain", "UPDATE demo_sandboxes SET created_at=? WHERE user_id=?", (time.time(), me))
        return me
    seed = await asyncio.to_thread(_fresh_seed)
    # The shared appointment slots were dated on the day the database was seeded: keep them ahead.
    refresh = [("UPDATE slots SET time=? WHERE slot_id=?", (r["time"], r["slot_id"])) for r in seed["slots"]]
    marker = ("INSERT INTO demo_sandboxes (user_id, persona, visitor, created_at) VALUES (?,?,?,?)",
              (me, persona, visitor, time.time()))
    try:
        await sql.transaction("domain", [marker, *_copy_statements(persona, visitor, seed), *refresh, *_org_slot_statements(org_id)])
    except Exception:
        if not await _exists(sql, me):  # anything but a race with this visitor's other request
            raise
    return me


async def expired_sandboxes(sql: SqlBackend, ttl_s: int, keep: int, *, limit: int = 20) -> list[str]:
    """Sandboxes past their time, plus the oldest ones beyond the cap."""
    rows = await sql.fetch("domain", "SELECT user_id FROM demo_sandboxes WHERE created_at < ? ORDER BY created_at LIMIT ?",
                           (time.time() - ttl_s, limit))
    found = [r["user_id"] for r in rows]
    total = (await sql.fetch("domain", "SELECT COUNT(*) AS n FROM demo_sandboxes"))[0]["n"]
    if total - len(found) > keep:
        oldest = await sql.fetch("domain", "SELECT user_id FROM demo_sandboxes ORDER BY created_at LIMIT ?",
                                 (min(limit, total - keep),))
        found = list(dict.fromkeys([*found, *(r["user_id"] for r in oldest)]))
    return found


async def remove_sandbox(agent: Any, user_id: str) -> None:
    """Remove a sandbox's conversations, traces and records."""
    from .erasure import Context, erase_user

    outcome = await erase_user(Context(user_id, agent), attempts=agent.deps.settings.erasure_attempts)
    if not outcome["complete"]:
        return  # the marker stays, so the next pass tries again
    await purge_domain(agent.deps.sql, user_id)
    verb = "DELETE FROM"
    await agent.deps.sql.execute("domain", f"{verb} demo_sandboxes WHERE user_id=?", (user_id,))


async def sweep_sandboxes(agent: Any) -> int:
    from ..tenancy.settings import purge_old

    settings = agent.deps.settings
    await purge_old(agent.deps.sql, settings.demo_sandbox_ttl_s)
    expired = await expired_sandboxes(agent.deps.sql, settings.demo_sandbox_ttl_s, settings.demo_sandbox_max)
    for user_id in expired:
        await remove_sandbox(agent, user_id)
    return len(expired)
