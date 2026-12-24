"""Client organisations that live in the database. The demo organisations live in ``catalog.py``.

A live organisation's id starts with ``c-``, which no demo id and no login field can hold. Its name,
kind and city reach the model prompt, so only the platform operator sets them (``create_org``).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from typing import Any

from ..store.sql import SqlBackend
from .catalog import Org

PREFIX = "c-"
KINDS = ("hospital", "clinic", "diagnostics", "insurance")
_PLAIN = re.compile(r"[\w][\w .,&'()-]{1,79}")
GREETING = "Hello. I can answer from our approved documents and show the records we hold for you."

# What an agent can do for a live client today. Every one of them reads the client's own record system.
LIVE_AGENTS: dict[str, str] = {
    "medicines": "Lists medicines from your record system, checks recorded interactions and records refill requests.",
    "reports": "Shows lab results over time from your record system.",
    "appointments": "Lists appointments from your record system. It does not book or change them.",
}
LIVE_TOOLS = frozenset({"get_medication_list", "check_medication_safety", "get_visit_brief", "request_refill", "get_lab_trends",
                        "list_appointments", "get_member_profile"})


def is_live(org_id: str) -> bool:
    return org_id.startswith(PREFIX)


def _org(row: dict[str, Any]) -> Org:
    return Org(row["org_id"], row["name"], row["kind"], row["city"], "", "slate", GREETING, tuple(LIVE_AGENTS),
               ("What are the visiting hours?", "What medicines am I taking?", "Show my HbA1c over time"))


async def get(sql: SqlBackend, org_id: str) -> Org | None:
    rows = await sql.fetch("domain", "SELECT org_id, name, kind, city FROM live_orgs WHERE org_id=?", (org_id,))
    return _org(rows[0]) if rows else None


async def limits(sql: SqlBackend, org_id: str) -> dict[str, float]:
    """The limits the operator set for this client. A missing key means the platform default."""
    rows = await sql.fetch("domain", "SELECT limits FROM live_orgs WHERE org_id=?", (org_id,))
    return json.loads(rows[0]["limits"]) if rows else {}


async def create(sql: SqlBackend, *, name: str, kind: str, city: str, limits: dict[str, float] | None = None) -> Org:
    if kind not in KINDS or not _PLAIN.fullmatch(name) or not _PLAIN.fullmatch(city):
        raise ValueError(f"use a plain name and city, and one of: {', '.join(KINDS)}")
    row = {"org_id": PREFIX + uuid.uuid4().hex[:12], "name": name, "kind": kind, "city": city}
    await sql.execute(
        "domain", "INSERT INTO live_orgs (org_id, name, kind, city, status, limits, created_at) VALUES (?,?,?,?,'active',?,?)",
        (*row.values(), json.dumps(limits or {}), time.time()))
    return _org(row)


async def settings(sql: SqlBackend, org_id: str) -> tuple[dict[str, Any], int]:
    """The saved choices of this client, and a number that grows with every change."""
    rows = await sql.fetch("domain", "SELECT body, version FROM live_settings WHERE org_id=?", (org_id,))
    return (json.loads(rows[0]["body"]), rows[0]["version"]) if rows else ({}, 0)


async def setup_version(sql: SqlBackend, org_id: str) -> str:
    """A short name for the current settings, connections and approved documents. Any change gives a new one."""
    rows = await sql.fetch("domain", "SELECT connection_id AS part, version FROM org_connections WHERE org_id=? AND enabled=1 "
                           "UNION ALL SELECT 'settings', version FROM live_settings WHERE org_id=? "
                           "UNION ALL SELECT doc_id, version FROM org_documents WHERE org_id=? AND status='approved'",
                           (org_id, org_id, org_id))
    parts = sorted(f"{row['part']}.{row['version']}" for row in rows)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


async def save(sql: SqlBackend, org_id: str, actor: str, body: dict[str, Any]) -> None:
    await sql.execute(
        "domain", "INSERT INTO live_settings (org_id, body, version, updated_at, updated_by) VALUES (?,?,1,?,?) "
        "ON CONFLICT (org_id) DO UPDATE SET body=excluded.body, version=live_settings.version+1, "
        "updated_at=excluded.updated_at, updated_by=excluded.updated_by", (org_id, json.dumps(body), time.time(), actor))
