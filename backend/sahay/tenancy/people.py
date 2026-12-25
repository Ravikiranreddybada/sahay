"""Who belongs to which live client, and the invitations that put them there.

Identity comes from the identity provider. The organisation and the role come from this table, read on
every request, so removing a person ends their access at once. One sign-in belongs to one organisation.
"""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Literal

from fastapi import HTTPException

from ..config import Settings
from ..store import access_audit
from ..store.sql import SqlBackend, Statement
from ..store.tenant import enter_org, every_org, org_scope

if TYPE_CHECKING:
    from ..auth import Principal

Role = Literal["owner", "admin", "staff", "patient"]
STAFF: tuple[str, ...] = ("owner", "admin", "staff")
_PERSON = "sub, person_id, org_id, role, email, name, patient_id, joined_at"


@dataclass(frozen=True)
class Person:
    sub: str
    person_id: str
    org_id: str
    role: str
    email: str
    name: str
    patient_id: str | None
    joined_at: float


async def find(sql: SqlBackend, sub: str) -> Person | None:
    """The one lookup that runs before an organisation is known."""
    with every_org():
        rows = await sql.fetch(
            "domain", "SELECT p.sub, p.person_id, p.org_id, p.role, p.email, p.name, p.patient_id, p.joined_at "
            "FROM org_people p JOIN live_orgs o ON o.org_id = p.org_id WHERE p.sub=? AND o.status='active'", (sub,))
    return Person(**rows[0]) if rows else None


async def place(settings: Settings, sql: SqlBackend | None, p: Principal) -> Principal:
    """On a live deployment, give the session its organisation and role from the membership table."""
    if not settings.platform_live or sql is None:
        return p
    person = await find(sql, p.sub)
    if person is None:
        raise HTTPException(404, "This sign-in does not belong to an organisation. Open the link in your invitation first.")
    enter_org(person.org_id)
    return replace(p, org=person.org_id, role="member" if person.role == "patient" else person.role)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _audit(actor: str, subject: str, action: str, reason: str | None = None) -> Statement:
    return access_audit.INSERT, access_audit.event(actor=actor, subject=subject, action=action, scope="people",
                                                   outcome="allowed", reason=reason)


async def invite(sql: SqlBackend, *, org_id: str, actor: str, email: str, name: str, role: Role, patient_id: str | None,
                 ttl_s: int) -> dict[str, Any]:
    """Create one invitation. The token is returned once and stored only as a hash."""
    token, invite_id, now = secrets.token_urlsafe(32), "INV-" + uuid.uuid4().hex[:12], time.time()
    await sql.transaction("domain", [
        ("DELETE FROM org_invites WHERE org_id=? AND email=?", (org_id, email)),  # a new link replaces the old one
        ("INSERT INTO org_invites (invite_id, org_id, token_hash, email, name, role, patient_id, created_by, created_at, expires_at) "
         "VALUES (?,?,?,?,?,?,?,?,?,?)",
         (invite_id, org_id, _hash(token), email, name, role, patient_id, actor, now, now + ttl_s)),
        _audit(actor, invite_id, "person.invite", role),
    ])
    return {"invite_id": invite_id, "token": token, "expires_at": now + ttl_s}


async def accept(sql: SqlBackend, *, token: str, sub: str, email: str | None) -> Person:
    """Join with a link. The verified e-mail address of the sign-in must be the invited one."""
    with every_org():
        rows = await sql.fetch(
            "domain", "SELECT i.* FROM org_invites i JOIN live_orgs o ON o.org_id = i.org_id "
            "WHERE i.token_hash=? AND i.expires_at > ? AND o.status='active'", (_hash(token), time.time()))
    if not rows:
        raise HTTPException(404, "This invitation is not valid any more. Ask for a new one.")
    row = rows[0]
    if email is None or email.casefold() != row["email"]:
        raise HTTPException(403, "This invitation is for another e-mail address. Sign in with the address that was invited.")
    if await find(sql, sub):
        raise HTTPException(409, "This sign-in already belongs to an organisation.")
    person = Person(sub, "P-" + uuid.uuid4().hex[:12], row["org_id"], row["role"], row["email"], row["name"], row["patient_id"], time.time())
    with org_scope(person.org_id):
        # The delete claims the invitation; the insert runs only for the request that claimed it.
        if not await sql.execute("domain", "DELETE FROM org_invites WHERE invite_id=?", (row["invite_id"],)):
            raise HTTPException(404, "This invitation is not valid any more. Ask for a new one.")
        await sql.transaction("domain", [
            (f"INSERT INTO org_people ({_PERSON}) VALUES (?,?,?,?,?,?,?,?)",
             (person.sub, person.person_id, person.org_id, person.role, person.email, person.name, person.patient_id, person.joined_at)),
            _audit(sub, person.person_id, "person.join", person.role),
        ])
    return person


async def everyone(sql: SqlBackend, org_id: str) -> list[Person]:
    rows = await sql.fetch("domain", f"SELECT {_PERSON} FROM org_people WHERE org_id=? ORDER BY joined_at LIMIT 500", (org_id,))
    return [Person(**row) for row in rows]


async def patient_accounts(sql: SqlBackend, org_id: str) -> list[str]:
    """Every patient with access. `everyone` stops at 500 rows, which is right for a page and wrong for a count."""
    rows = await sql.fetch("domain", "SELECT sub FROM org_people WHERE org_id=? AND role='patient'", (org_id,))
    return [r["sub"] for r in rows]


async def invitations(sql: SqlBackend, org_id: str) -> list[dict[str, Any]]:
    return await sql.fetch(
        "domain", "SELECT invite_id, email, name, role, patient_id, expires_at FROM org_invites WHERE org_id=? AND expires_at > ? "
        "ORDER BY created_at DESC LIMIT 200", (org_id, time.time()))


async def by_id(sql: SqlBackend, org_id: str, person_id: str) -> Person | None:
    rows = await sql.fetch("domain", f"SELECT {_PERSON} FROM org_people WHERE org_id=? AND person_id=?", (org_id, person_id))
    return Person(**rows[0]) if rows else None


async def cancel_invitation(sql: SqlBackend, org_id: str, actor: str, invite_id: str) -> bool:
    if not await sql.execute("domain", "DELETE FROM org_invites WHERE org_id=? AND invite_id=?", (org_id, invite_id)):
        return False
    await sql.execute("domain", *_audit(actor, invite_id, "person.invite_cancel"))
    return True


async def remove(sql: SqlBackend, org_id: str, actor: str, person_id: str) -> bool:
    """End a person's access. The last owner stays: without one, nobody could manage the connections."""
    person = await by_id(sql, org_id, person_id)
    if person is None:
        return False
    counts = await sql.transaction("domain", [
        ("DELETE FROM org_people WHERE org_id=? AND person_id=? AND (role <> 'owner' OR "
         "(SELECT COUNT(*) FROM org_people o WHERE o.org_id=? AND o.role='owner') > 1)", (org_id, person_id, org_id)),
        _audit(actor, person_id, "person.remove"),
    ])
    if counts[0] == 1:
        # The person's own sign-ins to Slack, Gmail and Calendar end with the access.
        await sql.transaction("domain", [
            *((f"DELETE FROM {table} WHERE org_id=? AND sub=?", (org_id, person.sub)) for table in ("app_grants", "app_sign_ins", "app_actions", "staff_alerts")),
            ("DELETE FROM schedules WHERE org_id=? AND created_by=?", (org_id, person.sub))])
    return counts[0] == 1
