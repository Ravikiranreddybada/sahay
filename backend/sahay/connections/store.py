"""The connections of a live client. A saved secret can be used and deleted; it can never be read back."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from ..store import access_audit
from ..store.sql import SqlBackend, Statement
from .catalog import PROVIDERS
from .vault import Vault

TestStatus = Literal["untested", "passed", "failed"]
MAX_PER_ORG = 20
COLUMNS = ("connection_id, org_id, kind, provider, config, secret, last4, enabled, version, test_status, test_detail, tested_at, "
           "created_at, updated_at")


@dataclass(frozen=True)
class Connection:
    connection_id: str
    org_id: str
    kind: str
    provider: str
    config: dict[str, str]
    sealed: str = field(repr=False)
    last4: str
    enabled: bool
    version: int
    test_status: str
    test_detail: str
    tested_at: float | None
    created_at: float

    @property
    def key(self) -> tuple[str, int]:
        """Changes with every change of the connection; a cache built for it can use it as its key."""
        return self.connection_id, self.version

    def public(self) -> dict[str, Any]:
        return {"id": self.connection_id, "kind": self.kind, "provider": self.provider, "name": PROVIDERS[self.provider].name,
                "config": self.config, "last4": self.last4, "has_key": bool(self.sealed), "enabled": self.enabled, "test_status": self.test_status,
                "test_detail": self.test_detail, "tested_at": self.tested_at, "created_at": self.created_at}


def from_row(r: dict[str, Any]) -> Connection:
    return Connection(r["connection_id"], r["org_id"], r["kind"], r["provider"], json.loads(r["config"]), r["secret"], r["last4"],
                      bool(r["enabled"]), r["version"], r["test_status"], r["test_detail"], r["tested_at"], r["created_at"])


def _audit(actor: str, connection_id: str, action: str, reason: str) -> Statement:
    return access_audit.INSERT, access_audit.event(actor=actor, subject=connection_id, action=f"connection.{action}",
                                                   scope="connections", outcome="allowed", reason=reason)


async def everything(sql: SqlBackend, org_id: str) -> list[Connection]:
    rows = await sql.fetch("domain", f"SELECT {COLUMNS} FROM org_connections WHERE org_id=? ORDER BY kind, created_at", (org_id,))
    return [from_row(r) for r in rows]


async def by_id(sql: SqlBackend, org_id: str, connection_id: str) -> Connection | None:
    rows = await sql.fetch("domain", f"SELECT {COLUMNS} FROM org_connections WHERE org_id=? AND connection_id=?", (org_id, connection_id))
    return from_row(rows[0]) if rows else None


async def active(sql: SqlBackend, org_id: str, kind: str) -> Connection | None:
    """The one connection of this kind that is switched on."""
    rows = await sql.fetch("domain", f"SELECT {COLUMNS} FROM org_connections WHERE org_id=? AND kind=? AND enabled=1", (org_id, kind))
    return from_row(rows[0]) if rows else None


async def add(sql: SqlBackend, vault: Vault, *, org_id: str, actor: str, provider: str, config: dict[str, str], secret: str) -> Connection:
    """Save a connection, switched off and untested."""
    connection_id, now = "CN-" + uuid.uuid4().hex[:12], time.time()
    if len(await everything(sql, org_id)) >= MAX_PER_ORG:
        raise ValueError("Delete a connection that you do not use first.")
    last4 = secret[-4:] if len(secret) >= 16 and not secret.startswith("-----") else ""
    await sql.transaction("domain", [
        ("INSERT INTO org_connections (connection_id, org_id, kind, provider, config, secret, last4, enabled, version, test_status, "
         "test_detail, tested_at, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,0,1,'untested','',NULL,?,?,?)",
         (connection_id, org_id, PROVIDERS[provider].kind, provider, json.dumps(config),
          vault.seal(org_id, connection_id, secret) if secret else "", last4, actor, now, now)),
        _audit(actor, connection_id, "add", provider),
    ])
    made = await by_id(sql, org_id, connection_id)
    assert made is not None
    return made


async def record_test(sql: SqlBackend, conn: Connection, actor: str, status: TestStatus, detail: str) -> None:
    await sql.transaction("domain", [
        ("UPDATE org_connections SET test_status=?, test_detail=?, tested_at=? WHERE org_id=? AND connection_id=?",
         (status, detail, time.time(), conn.org_id, conn.connection_id)),
        _audit(actor, conn.connection_id, "test", status),
    ])


async def switch(sql: SqlBackend, conn: Connection, actor: str, on: bool) -> None:
    """Switching one on switches the other one of the same kind off, in one step."""
    now = time.time()
    off = ("UPDATE org_connections SET enabled=0, updated_at=? WHERE org_id=? AND kind=? AND enabled=1", (now, conn.org_id, conn.kind))
    this = ("UPDATE org_connections SET enabled=1, updated_at=? WHERE org_id=? AND connection_id=? AND test_status='passed'",
            (now, conn.org_id, conn.connection_id))
    only = ("UPDATE org_connections SET enabled=0, updated_at=? WHERE org_id=? AND connection_id=?", (now, conn.org_id, conn.connection_id))
    await sql.transaction("domain", [*([off, this] if on else [only]), _audit(actor, conn.connection_id, "on" if on else "off", conn.provider)])


async def delete(sql: SqlBackend, conn: Connection, actor: str) -> None:
    await sql.transaction("domain", [
        *((f"DELETE FROM {table} WHERE org_id=? AND connection_id=?", (conn.org_id, conn.connection_id))
          for table in ("app_grants", "app_sign_ins", "app_actions", "org_connections")),
        _audit(actor, conn.connection_id, "delete", conn.provider),
    ])
