"""A link to one report. The link and the patient's birth date open it together; neither does alone.

The row stores who made the link and which sections it shows, never the report. The link stops when it
expires, when staff remove it, after five wrong birth dates, or when the person who made it leaves.
"""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any

from ..store import access_audit
from ..store.sql import SqlBackend, Statement
from ..store.tenant import every_org
from .template import Template

MAX_TRIES = 5


@dataclass(frozen=True)
class ReportLink:
    link_id: str
    org_id: str
    patient_id: str
    template: str
    created_by: str
    expires_at: float


def hashed(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def audit(actor: str, patient_id: str, action: str, link_id: str, outcome: str = "allowed") -> Statement:
    return access_audit.INSERT, access_audit.event(actor=actor, subject=patient_id, action=action, scope="report", outcome=outcome,
                                                   reason=f"link:{link_id}")


async def make(sql: SqlBackend, *, org_id: str, actor: str, patient_id: str, template: Template, sent_to: str, ttl_s: int) -> dict[str, Any]:
    token, link_id, now = secrets.token_urlsafe(32), "RL-" + uuid.uuid4().hex[:12], time.time()
    await sql.transaction("domain", [
        ("INSERT INTO report_links (link_id, org_id, token_hash, patient_id, template, sent_to, created_by, created_at, expires_at) "
         "VALUES (?,?,?,?,?,?,?,?,?)",
         (link_id, org_id, hashed(token), patient_id, template.model_dump_json(), sent_to, actor, now, now + ttl_s)),
        audit(actor, patient_id, "report.link", link_id),
    ])
    return {"link_id": link_id, "token": token, "expires_at": now + ttl_s}


async def everything(sql: SqlBackend, org_id: str) -> list[dict[str, Any]]:
    return await sql.fetch(
        "domain", "SELECT l.link_id, l.patient_id, p.name AS patient, l.sent_to, l.created_at, l.expires_at, l.opened, l.opened_at, "
        "CASE WHEN l.tries >= ? THEN 1 ELSE 0 END AS locked FROM report_links l JOIN org_patients p ON p.patient_id = l.patient_id "
        "WHERE l.org_id=? AND l.expires_at > ? ORDER BY l.created_at DESC LIMIT 200", (MAX_TRIES, org_id, time.time()))


async def remove(sql: SqlBackend, org_id: str, actor: str, link_id: str) -> bool:
    if not await sql.execute("domain", "DELETE FROM report_links WHERE org_id=? AND link_id=?", (org_id, link_id)):
        return False
    await sql.execute("domain", *audit(actor, link_id, "report.link_remove", link_id))
    return True


async def use_one_try(sql: SqlBackend, token: str) -> ReportLink | None:
    """Count the try first and in one statement, so parallel guesses cannot get more than five."""
    with every_org():
        if not await sql.execute("domain", "UPDATE report_links SET tries=tries+1 WHERE token_hash=? AND expires_at > ? AND tries < ?",
                                 (hashed(token), time.time(), MAX_TRIES)):
            return None
        rows = await sql.fetch(
            "domain", "SELECT l.link_id, l.org_id, l.patient_id, l.template, l.created_by, l.expires_at FROM report_links l "
            "JOIN live_orgs o ON o.org_id = l.org_id JOIN org_people w ON w.sub = l.created_by AND w.org_id = l.org_id AND w.role <> 'patient' "
            "WHERE l.token_hash=? AND o.status='active'", (hashed(token),))
    return ReportLink(**rows[0]) if rows else None


async def give_back(sql: SqlBackend, link: ReportLink) -> None:
    """The record system did not answer, so nobody guessed anything."""
    await sql.execute("domain", "UPDATE report_links SET tries=tries-1 WHERE link_id=? AND tries > 0", (link.link_id,))


async def opened(sql: SqlBackend, link: ReportLink) -> None:
    await sql.execute("domain", "UPDATE report_links SET tries=0, opened=opened+1, opened_at=? WHERE link_id=?", (time.time(), link.link_id))


async def purge_old(sql: SqlBackend) -> int:
    return await sql.execute("domain", "DELETE FROM report_links WHERE expires_at < ?", (time.time() - 30 * 86_400,))
