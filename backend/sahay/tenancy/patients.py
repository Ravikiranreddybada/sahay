"""Patients of a live client: each one is a link to one record in the client's own system.

A person on the client's staff confirms the link. Nothing here searches or matches by name. ``system_id``
names the record system and not one saved key, so a new key for the same system keeps the links.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

from ..store import access_audit
from ..store.sql import SqlBackend

_COLUMNS = "patient_id, name, record_ref, system_id"


@dataclass(frozen=True)
class Patient:
    patient_id: str
    name: str
    record_ref: str
    system_id: str


async def everyone(sql: SqlBackend, org_id: str) -> list[Patient]:
    rows = await sql.fetch("domain", f"SELECT {_COLUMNS} FROM org_patients WHERE org_id=? ORDER BY name, patient_id LIMIT 500", (org_id,))
    return [Patient(**row) for row in rows]


async def by_id(sql: SqlBackend, org_id: str, patient_id: str) -> Patient | None:
    rows = await sql.fetch("domain", f"SELECT {_COLUMNS} FROM org_patients WHERE org_id=? AND patient_id=?", (org_id, patient_id))
    return Patient(**rows[0]) if rows else None


async def link(sql: SqlBackend, *, org_id: str, actor: str, name: str, record_ref: str, system_id: str) -> Patient:
    """Save the match a staff member confirmed. The same record twice gives the same patient."""
    patient_id = "PT-" + uuid.uuid4().hex[:12]
    await sql.transaction("domain", [
        ("INSERT INTO org_patients (patient_id, org_id, name, record_ref, system_id, confirmed_by, created_at) VALUES (?,?,?,?,?,?,?) "
         "ON CONFLICT (org_id, system_id, record_ref) DO UPDATE SET name=excluded.name, confirmed_by=excluded.confirmed_by",
         (patient_id, org_id, name, record_ref, system_id, actor, time.time())),
        (access_audit.INSERT, access_audit.event(actor=actor, subject=patient_id, action="patient.link", scope="patients",
                                                 outcome="allowed")),
    ])
    rows = await sql.fetch("domain", f"SELECT {_COLUMNS} FROM org_patients WHERE org_id=? AND system_id=? AND record_ref=?",
                           (org_id, system_id, record_ref))
    return Patient(**rows[0])


async def unlink(sql: SqlBackend, org_id: str, actor: str, patient_id: str) -> bool:
    """Remove the link and the sign-in that used it. The client's own record is not touched."""
    if await by_id(sql, org_id, patient_id) is None:
        return False
    await sql.transaction("domain", [
        ("DELETE FROM org_people WHERE org_id=? AND patient_id=?", (org_id, patient_id)),
        ("DELETE FROM org_invites WHERE org_id=? AND patient_id=?", (org_id, patient_id)),
        ("DELETE FROM report_links WHERE org_id=? AND patient_id=?", (org_id, patient_id)),
        ("DELETE FROM org_patients WHERE org_id=? AND patient_id=?", (org_id, patient_id)),
        (access_audit.INSERT, access_audit.event(actor=actor, subject=patient_id, action="patient.unlink", scope="patients",
                                                 outcome="allowed")),
    ])
    return True
