"""Domain data store behind the MCP servers (stands in for the booking / order / claims
microservices). SQLite in dev; each server would own its own Postgres schema in prod."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, name TEXT, city TEXT, plan TEXT, phone TEXT, language TEXT);
CREATE TABLE IF NOT EXISTS children (child_id TEXT PRIMARY KEY, user_id TEXT, name TEXT, dob TEXT);
CREATE TABLE IF NOT EXISTS vaccine_doses (child_id TEXT, vaccine TEXT, due_date TEXT, given_on TEXT);
CREATE TABLE IF NOT EXISTS orders (order_id TEXT PRIMARY KEY, user_id TEXT, items TEXT, status TEXT, amount REAL, placed_at TEXT, eta TEXT);
CREATE TABLE IF NOT EXISTS lab_bookings (booking_id TEXT PRIMARY KEY, user_id TEXT, test TEXT, status TEXT, collected_at TEXT, report_eta TEXT);
CREATE TABLE IF NOT EXISTS lab_catalog (code TEXT PRIMARY KEY, name TEXT, price INTEGER, fasting INTEGER, tat_hours INTEGER);
CREATE TABLE IF NOT EXISTS slots (slot_id TEXT PRIMARY KEY, doctor TEXT, specialty TEXT, city TEXT, time TEXT, fee INTEGER, mode TEXT, booked_by TEXT);
CREATE TABLE IF NOT EXISTS consults (booking_id TEXT PRIMARY KEY, user_id TEXT, slot_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS claims (claim_id TEXT PRIMARY KEY, user_id TEXT, hospital TEXT, status TEXT, claimed REAL, approved REAL, pending_docs TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS hospitals (name TEXT, city TEXT, specialties TEXT, cashless INTEGER);
CREATE TABLE IF NOT EXISTS surgeries (user_id TEXT, procedure TEXT, hospital TEXT, stage TEXT, next_step TEXT, admission_date TEXT);
CREATE TABLE IF NOT EXISTS idempotency (key TEXT PRIMARY KEY, result TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS reminders (reminder_id TEXT PRIMARY KEY, user_id TEXT, child_id TEXT, channel TEXT, active INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS reminder_log (key TEXT PRIMARY KEY, user_id TEXT, child_id TEXT, vaccine TEXT, due_date TEXT, offset_days INTEGER, sent_at TEXT);
-- health records: an account holds members (self + people the account holder cares for);
-- a non-self member's records are readable only under an unexpired consent with that scope
CREATE TABLE IF NOT EXISTS members (member_id TEXT PRIMARY KEY, account_user_id TEXT, name TEXT, relation TEXT, dob TEXT);
CREATE TABLE IF NOT EXISTS consents (consent_id TEXT PRIMARY KEY, member_id TEXT, grantee_user_id TEXT, scopes TEXT, granted_at TEXT, expires_at TEXT, revoked INTEGER);
CREATE TABLE IF NOT EXISTS medications (med_id TEXT PRIMARY KEY, member_id TEXT, name TEXT, instructions TEXT, prescriber TEXT, specialty TEXT, started_on TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS lab_results (member_id TEXT, analyte TEXT, value REAL, unit TEXT, lab TEXT, collected_on TEXT, ref_low REAL, ref_high REAL);
CREATE TABLE IF NOT EXISTS appointments (appointment_id TEXT PRIMARY KEY, member_id TEXT, doctor TEXT, specialty TEXT, time TEXT, mode TEXT);
CREATE INDEX IF NOT EXISTS children_user_idx ON children(user_id);
CREATE INDEX IF NOT EXISTS orders_user_date_idx ON orders(user_id, placed_at);
CREATE INDEX IF NOT EXISTS lab_bookings_user_date_idx ON lab_bookings(user_id, collected_at);
CREATE INDEX IF NOT EXISTS consults_user_date_idx ON consults(user_id, created_at);
CREATE INDEX IF NOT EXISTS claims_user_date_idx ON claims(user_id, updated_at);
CREATE INDEX IF NOT EXISTS surgeries_user_date_idx ON surgeries(user_id, admission_date);
CREATE INDEX IF NOT EXISTS reminders_user_idx ON reminders(user_id);
CREATE INDEX IF NOT EXISTS reminder_log_user_date_idx ON reminder_log(user_id, sent_at);
CREATE INDEX IF NOT EXISTS members_account_idx ON members(account_user_id);
CREATE INDEX IF NOT EXISTS consents_grantee_idx ON consents(grantee_user_id);
CREATE INDEX IF NOT EXISTS vaccine_doses_child_date_idx ON vaccine_doses(child_id, due_date);
CREATE INDEX IF NOT EXISTS medications_member_date_idx ON medications(member_id, started_on);
CREATE INDEX IF NOT EXISTS lab_results_member_date_idx ON lab_results(member_id, collected_on);
CREATE INDEX IF NOT EXISTS appointments_member_date_idx ON appointments(member_id, time);
"""
# Bump when the schema or seed shape changes; a dev DB from an older shape is rebuilt.
SCHEMA_VERSION = "5"


class DomainRepository(Protocol):
    """Operations the MCP tools require from a domain persistence adapter."""

    def q(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]: ...

    def x(self, sql: str, args: tuple[Any, ...] = ()) -> None: ...

    def idem_get(self, key: str) -> dict[str, Any] | None: ...

    def idem_put(self, key: str, result: dict[str, Any]) -> None: ...

    def claim_reminder(self, key: str, user_id: str, child_id: str, vaccine: str, due: str, offset: int) -> bool: ...

    def create_consult(self, booking_id: str, user_id: str, slot_id: str) -> None: ...

    def upsert_reminder(self, reminder_id: str, user_id: str, child_id: str, channel: str) -> None: ...


class DomainStore:
    def __init__(self, path: Path, *, reseed_stale: bool = True) -> None:
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        # Seed dates are relative to the seed day ("ETA today", "vaccine due in 3 days"). A dev DB
        # kept for a week silently turns "due in 3 days" into "overdue" and the demo lies
        # (INC-012), so demo data older than today, or from an older schema, is rebuilt.
        meta = {r["key"]: r["value"] for r in self.q("SELECT key, value FROM meta")}
        stale = meta.get("schema") != SCHEMA_VERSION or (reseed_stale and meta.get("seed_date") != date.today().isoformat())
        if stale or not self.db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            self._reset()
            self.seed()

    def _reset(self) -> None:
        from .seed import reset

        reset(self)

    def q(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def x(self, sql: str, args: tuple[Any, ...] = ()) -> None:
        with self._lock:
            self.db.execute(sql, args)
            self.db.commit()

    # Idempotency: a retried write (network blip, user double-tap, LLM re-plans the same call)
    # returns the first result instead of booking twice.
    def idem_get(self, key: str) -> dict[str, Any] | None:
        rows = self.q("SELECT result FROM idempotency WHERE key=?", (key,))
        return json.loads(rows[0]["result"]) if rows else None

    def idem_put(self, key: str, result: dict[str, Any]) -> None:
        self.x("INSERT OR IGNORE INTO idempotency VALUES (?,?,?)", (key, json.dumps(result), datetime.now().isoformat()))

    def claim_reminder(self, key: str, user_id: str, child_id: str, vaccine: str, due: str, offset: int) -> bool:
        """Atomically reserve a reminder before delivery (safe across API replicas)."""
        with self._lock:
            cur = self.db.execute("INSERT OR IGNORE INTO reminder_log VALUES (?,?,?,?,?,?,?)",
                                  (key, user_id, child_id, vaccine, due, offset, datetime.now().isoformat()))
            self.db.commit()
            return cur.rowcount == 1

    def create_consult(self, booking_id: str, user_id: str, slot_id: str) -> None:
        self.x("INSERT INTO consults VALUES (?,?,?,?)", (booking_id, user_id, slot_id, datetime.now().isoformat()))

    def upsert_reminder(self, reminder_id: str, user_id: str, child_id: str, channel: str) -> None:
        self.x("INSERT OR REPLACE INTO reminders VALUES (?,?,?,?,1,?)",
               (reminder_id, user_id, child_id, channel, datetime.now().isoformat()))

    def seed(self) -> None:
        from .seed import seed

        seed(self)

class _PostgresConnection:
    """Small DB-API compatibility shim for legacy MCP tool SQL (`?` placeholders)."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    @staticmethod
    def _sql(sql: str) -> str:
        return sql.replace("?", "%s")

    def execute(self, sql: str, args: tuple[Any, ...] = ()) -> Any:
        return self.connection.execute(self._sql(sql), args)

    def commit(self) -> None:
        self.connection.commit()


class PostgresDomainStore:
    """Production domain persistence. Schema is managed by migration 003, never at startup."""

    def __init__(self, database_url: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self._lock = threading.Lock()
        self.db = _PostgresConnection(psycopg.connect(database_url, row_factory=dict_row))

    def q(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self.db.execute(sql, args).fetchall()]

    def x(self, sql: str, args: tuple[Any, ...] = ()) -> None:
        with self._lock:
            self.db.execute(sql, args)
            self.db.commit()

    def idem_get(self, key: str) -> dict[str, Any] | None:
        rows = self.q("SELECT result FROM idempotency WHERE key=?", (key,))
        return json.loads(rows[0]["result"]) if rows else None

    def idem_put(self, key: str, result: dict[str, Any]) -> None:
        self.x("INSERT INTO idempotency VALUES (?,?,?) ON CONFLICT (key) DO NOTHING",
               (key, json.dumps(result), datetime.now().isoformat()))

    def claim_reminder(self, key: str, user_id: str, child_id: str, vaccine: str, due: str, offset: int) -> bool:
        with self._lock:
            cur = self.db.execute(
                """INSERT INTO reminder_log VALUES (?,?,?,?,?,?,?) ON CONFLICT (key) DO NOTHING""",
                (key, user_id, child_id, vaccine, due, offset, datetime.now().isoformat()),
            )
            self.db.commit()
            return cur.rowcount == 1

    def create_consult(self, booking_id: str, user_id: str, slot_id: str) -> None:
        self.x("INSERT INTO consults VALUES (?,?,?,?)", (booking_id, user_id, slot_id, datetime.now().isoformat()))

    def upsert_reminder(self, reminder_id: str, user_id: str, child_id: str, channel: str) -> None:
        self.x("""INSERT INTO reminders VALUES (?,?,?,?,1,?) ON CONFLICT (reminder_id) DO UPDATE
                  SET channel=EXCLUDED.channel, active=1, created_at=EXCLUDED.created_at""",
               (reminder_id, user_id, child_id, channel, datetime.now().isoformat()))
