"""Append-only audit of who read, was refused, or changed access to a family member's records.

Rows hold identifiers, a scope, an outcome and a reason code. They never hold record values,
medicine names, lab results or what the user typed. Database triggers reject UPDATE and
DELETE; only erasure (pseudonymisation) and retention open the maintenance bypass, inside
one transaction.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import UTC, datetime
from typing import Any

from .sql import SqlBackend, Statement

INSERT = ("INSERT INTO access_audit (event_id, occurred_at, actor_id, subject_id, action, scope, outcome, reason) "
          "VALUES (?,?,?,?,?,?,?,?)")


def event(*, actor: str, subject: str | None, action: str, scope: str | None, outcome: str,
          reason: str | None = None) -> tuple[Any, ...]:
    """The column values for one audit row, in `INSERT` order."""
    return ("AUD-" + uuid.uuid4().hex, datetime.now(UTC).isoformat(), actor, subject, action, scope, outcome, reason)


def record(store: Any, *, actor: str, subject: str | None, action: str, scope: str | None, outcome: str,
           reason: str | None = None) -> None:
    """Write one row through the synchronous domain store used by the MCP tools."""
    store.x(INSERT, event(actor=actor, subject=subject, action=action, scope=scope, outcome=outcome, reason=reason))


async def maintenance(sql: SqlBackend, statements: list[Statement]) -> list[int]:
    """Run statements that may change audit rows. Returns their row counts."""
    if sql.dialect == "postgres":
        opened: list[Statement] = [("SELECT set_config('sahay.audit_maintenance', 'on', true)", ())]
        return (await sql.transaction("domain", [*opened, *statements]))[1:]
    wrapped: list[Statement] = [("INSERT INTO access_audit_maintenance VALUES (1)", ()), *statements,
                                ("DELETE FROM access_audit_maintenance", ())]
    return (await sql.transaction("domain", wrapped))[1:-1]


def pseudonym(value: str, key: str) -> str:
    return "anon-" + hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()[:24]


async def pseudonymise(sql: SqlBackend, identifiers: list[str], key: str) -> int:
    """Replace these identifiers wherever they appear; the events themselves stay."""
    statements: list[Statement] = []
    for value in identifiers:
        alias = pseudonym(value, key)
        statements.append(("UPDATE access_audit SET actor_id=? WHERE actor_id=?", (alias, value)))
        statements.append(("UPDATE access_audit SET subject_id=? WHERE subject_id=?", (alias, value)))
    return sum(await maintenance(sql, statements)) if statements else 0


async def export(sql: SqlBackend, user_id: str) -> list[dict[str, Any]]:
    return await sql.fetch(
        "domain",
        "SELECT occurred_at, subject_id, action, scope, outcome, reason FROM access_audit WHERE actor_id=? "
        "ORDER BY occurred_at",
        (user_id,),
    )
