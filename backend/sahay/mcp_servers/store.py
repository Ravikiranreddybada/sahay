"""Domain data store behind the MCP servers (stands in for the booking / order / claims
microservices). SQLite in dev; each server would own its own Postgres schema in prod."""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import sqlite3
import threading
from collections.abc import Awaitable, Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Protocol

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, name TEXT, city TEXT, plan TEXT, phone TEXT, language TEXT);
CREATE TABLE IF NOT EXISTS children (child_id TEXT PRIMARY KEY, user_id TEXT, name TEXT, dob TEXT);
CREATE TABLE IF NOT EXISTS vaccine_doses (child_id TEXT, vaccine TEXT, due_date TEXT, given_on TEXT);
CREATE TABLE IF NOT EXISTS orders (order_id TEXT, user_id TEXT, items TEXT, status TEXT, amount REAL, placed_at TEXT, eta TEXT, PRIMARY KEY (user_id, order_id));
CREATE TABLE IF NOT EXISTS lab_bookings (booking_id TEXT, user_id TEXT, test TEXT, status TEXT, collected_at TEXT, report_eta TEXT, PRIMARY KEY (user_id, booking_id));
CREATE TABLE IF NOT EXISTS lab_catalog (code TEXT PRIMARY KEY, name TEXT, price INTEGER, fasting INTEGER, tat_hours INTEGER);
CREATE TABLE IF NOT EXISTS slots (slot_id TEXT PRIMARY KEY, doctor TEXT, specialty TEXT, city TEXT, time TEXT, fee INTEGER, mode TEXT, booked_by TEXT);
CREATE TABLE IF NOT EXISTS consults (booking_id TEXT PRIMARY KEY, user_id TEXT, slot_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS claims (claim_id TEXT, user_id TEXT, hospital TEXT, status TEXT, claimed REAL, approved REAL, pending_docs TEXT, updated_at TEXT, PRIMARY KEY (user_id, claim_id));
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
CREATE TABLE IF NOT EXISTS med_schedules (schedule_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, member TEXT NOT NULL, medicine TEXT NOT NULL, times TEXT NOT NULL, refill_on TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS med_schedules_user_idx ON med_schedules (user_id, member);
CREATE TABLE IF NOT EXISTS med_doses (schedule_id TEXT NOT NULL, user_id TEXT NOT NULL, day TEXT NOT NULL, time TEXT NOT NULL, status TEXT NOT NULL, logged_at TEXT NOT NULL, PRIMARY KEY (schedule_id, day, time));
CREATE TABLE IF NOT EXISTS brief_shares (share_id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, user_id TEXT NOT NULL, member TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, expires_at DOUBLE PRECISION NOT NULL, opened INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS brief_shares_user_idx ON brief_shares (user_id);
CREATE TABLE IF NOT EXISTS memory_notes (note_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, text TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS memory_notes_user_idx ON memory_notes (user_id);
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
-- append-only access audit (migration 013); no health values, only identifiers and outcomes
CREATE TABLE IF NOT EXISTS access_audit (event_id TEXT PRIMARY KEY, occurred_at TEXT NOT NULL, actor_id TEXT NOT NULL, subject_id TEXT, action TEXT NOT NULL, scope TEXT, outcome TEXT NOT NULL, reason TEXT);
CREATE TABLE IF NOT EXISTS access_audit_maintenance (active INTEGER NOT NULL);
CREATE TRIGGER IF NOT EXISTS access_audit_no_update BEFORE UPDATE ON access_audit
  WHEN NOT EXISTS (SELECT 1 FROM access_audit_maintenance) BEGIN SELECT RAISE(ABORT, 'access_audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS access_audit_no_delete BEFORE DELETE ON access_audit
  WHEN NOT EXISTS (SELECT 1 FROM access_audit_maintenance) BEGIN SELECT RAISE(ABORT, 'access_audit is append-only'); END;
CREATE INDEX IF NOT EXISTS access_audit_actor_idx ON access_audit(actor_id, occurred_at);
-- consent grants (migration 014)
CREATE TABLE IF NOT EXISTS member_contacts (member_id TEXT PRIMARY KEY, phone TEXT NOT NULL, verified_by TEXT NOT NULL, verified_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS consent_requests (request_id TEXT PRIMARY KEY, action TEXT NOT NULL, member_id TEXT NOT NULL, grantee_user_id TEXT NOT NULL, consent_id TEXT, scopes TEXT, duration_days INTEGER, otp_hash TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS consent_receipts (receipt_id TEXT PRIMARY KEY, consent_id TEXT NOT NULL, member_id TEXT NOT NULL, grantee_user_id TEXT NOT NULL, action TEXT NOT NULL, scopes TEXT, wording_version TEXT NOT NULL, channel TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS consent_receipts_grantee_idx ON consent_receipts(grantee_user_id, created_at);
CREATE INDEX IF NOT EXISTS consent_requests_member_idx ON consent_requests(member_id, created_at);
-- disclaimer acceptance (migration 018)
CREATE TABLE IF NOT EXISTS disclaimer_acceptances (user_id TEXT NOT NULL, wording_version TEXT NOT NULL, accepted_at TEXT NOT NULL, PRIMARY KEY (user_id, wording_version));
-- WhatsApp number ownership and write confirmation (migration 019)
CREATE TABLE IF NOT EXISTS whatsapp_links (phone TEXT PRIMARY KEY, user_id TEXT NOT NULL, verified_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS whatsapp_links_user_idx ON whatsapp_links(user_id);
CREATE TABLE IF NOT EXISTS whatsapp_link_codes (user_id TEXT PRIMARY KEY, code_hash TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS whatsapp_confirm_nonces (user_id TEXT NOT NULL, thread_id TEXT NOT NULL, nonce_hash TEXT NOT NULL, action_hash TEXT NOT NULL, expires_at TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, thread_id));
-- demo email accounts (migration 021)
CREATE TABLE IF NOT EXISTS demo_accounts (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL, city TEXT NOT NULL DEFAULT '', salt TEXT NOT NULL, pw_hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS revoked_sessions (jti TEXT PRIMARY KEY, expires_at REAL NOT NULL);
--- outside MCP clients (migration 025)
CREATE TABLE IF NOT EXISTS mcp_clients (client_id TEXT PRIMARY KEY, info TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mcp_requests (request_id TEXT PRIMARY KEY, client_id TEXT NOT NULL, params TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mcp_codes (code_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, data TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mcp_tokens (token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, grant_id TEXT NOT NULL, client_id TEXT NOT NULL, user_id TEXT NOT NULL, scopes TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS mcp_tokens_user_idx ON mcp_tokens (user_id);
CREATE INDEX IF NOT EXISTS mcp_tokens_grant_idx ON mcp_tokens (grant_id);
-- per-visitor demo copies and model-call quotas (migration 023)
CREATE TABLE IF NOT EXISTS demo_sandboxes (user_id TEXT PRIMARY KEY, persona TEXT NOT NULL, visitor TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS llm_usage (day TEXT NOT NULL, subject TEXT NOT NULL, calls INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (day, subject));
-- organisations (migration 029)
CREATE TABLE IF NOT EXISTS org_slots (slot_id TEXT PRIMARY KEY, org_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS org_settings (scope TEXT PRIMARY KEY, org_id TEXT NOT NULL, body TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS refill_requests (request_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, medicine TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS refill_requests_user_idx ON refill_requests (user_id);
-- client organisations of a live deployment (migration 030)
CREATE TABLE IF NOT EXISTS live_orgs (org_id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, city TEXT NOT NULL, status TEXT NOT NULL, limits TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS org_people (sub TEXT PRIMARY KEY, person_id TEXT NOT NULL UNIQUE, org_id TEXT NOT NULL, role TEXT NOT NULL, email TEXT NOT NULL, name TEXT NOT NULL, patient_id TEXT, joined_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS org_people_org_idx ON org_people (org_id, role);
CREATE UNIQUE INDEX IF NOT EXISTS org_people_patient_idx ON org_people (org_id, patient_id) WHERE patient_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS org_patients (patient_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, name TEXT NOT NULL, record_ref TEXT NOT NULL, system_id TEXT NOT NULL, confirmed_by TEXT NOT NULL, created_at REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS org_patients_record_idx ON org_patients (org_id, system_id, record_ref);
CREATE TABLE IF NOT EXISTS org_invites (invite_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, email TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, patient_id TEXT, created_by TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS org_invites_org_idx ON org_invites (org_id);
CREATE TABLE IF NOT EXISTS live_settings (org_id TEXT PRIMARY KEY, body TEXT NOT NULL, version INTEGER NOT NULL, updated_at REAL NOT NULL, updated_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS org_connections (connection_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, kind TEXT NOT NULL, provider TEXT NOT NULL, config TEXT NOT NULL, secret TEXT NOT NULL, last4 TEXT NOT NULL, enabled INTEGER NOT NULL, version INTEGER NOT NULL, test_status TEXT NOT NULL, test_detail TEXT NOT NULL, tested_at REAL, created_by TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS org_connections_org_idx ON org_connections (org_id, kind);
CREATE UNIQUE INDEX IF NOT EXISTS org_connections_one_on_idx ON org_connections (org_id, kind) WHERE enabled = 1;
CREATE TABLE IF NOT EXISTS org_usage (org_id TEXT NOT NULL, day TEXT NOT NULL, turns INTEGER NOT NULL DEFAULT 0, calls INTEGER NOT NULL DEFAULT 0, tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0, cost_usd REAL NOT NULL DEFAULT 0, PRIMARY KEY (org_id, day));
CREATE TABLE IF NOT EXISTS org_documents (org_id TEXT NOT NULL, doc_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, version INTEGER NOT NULL, review_by TEXT NOT NULL, created_by TEXT NOT NULL, decided_by TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL, PRIMARY KEY (org_id, doc_id));
-- links to a report (migration 032)
CREATE TABLE IF NOT EXISTS report_links (link_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, patient_id TEXT NOT NULL, template TEXT NOT NULL, sent_to TEXT NOT NULL, created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, expires_at DOUBLE PRECISION NOT NULL, tries INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0, opened_at DOUBLE PRECISION);
CREATE INDEX IF NOT EXISTS report_links_org_idx ON report_links (org_id, created_at);
-- staff sign-ins to outside apps (migration 033)
CREATE TABLE IF NOT EXISTS app_grants (org_id TEXT NOT NULL, sub TEXT NOT NULL, connection_id TEXT NOT NULL, sealed TEXT NOT NULL, expires_at DOUBLE PRECISION, refreshing_until DOUBLE PRECISION NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL, PRIMARY KEY (org_id, sub, connection_id));
CREATE TABLE IF NOT EXISTS app_sign_ins (state_hash TEXT PRIMARY KEY, org_id TEXT NOT NULL, sub TEXT NOT NULL, connection_id TEXT NOT NULL, sealed TEXT NOT NULL, expires_at DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS app_actions (action_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, sub TEXT NOT NULL, connection_id TEXT NOT NULL, tool TEXT NOT NULL, sealed TEXT NOT NULL, status TEXT NOT NULL, expires_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS app_actions_person_idx ON app_actions (org_id, sub);
-- organisation reports and schedules (migration 034)
CREATE TABLE IF NOT EXISTS org_reports (report_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, every TEXT NOT NULL, first_day TEXT NOT NULL, last_day TEXT NOT NULL, body TEXT NOT NULL, made_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, UNIQUE (org_id, every, first_day));
CREATE TABLE IF NOT EXISTS schedules (schedule_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, kind TEXT NOT NULL, every TEXT NOT NULL, who TEXT NOT NULL, question TEXT NOT NULL DEFAULT '', answer TEXT NOT NULL DEFAULT '', created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, done_day TEXT NOT NULL, ran_at DOUBLE PRECISION, tries INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS schedules_org_idx ON schedules (org_id, kind);
-- events, webhooks, alerts and the website chat (migration 035)
CREATE TABLE IF NOT EXISTS org_events (event_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL, urgent INTEGER NOT NULL, at DOUBLE PRECISION NOT NULL, told INTEGER NOT NULL DEFAULT 0, UNIQUE (org_id, kind, ref));
CREATE TABLE IF NOT EXISTS webhooks (hook_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, url TEXT NOT NULL, secret TEXT NOT NULL, created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS webhooks_org_idx ON webhooks (org_id);
CREATE TABLE IF NOT EXISTS webhook_sends (event_id TEXT NOT NULL, hook_id TEXT NOT NULL, org_id TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, next_at DOUBLE PRECISION NOT NULL, status TEXT NOT NULL DEFAULT 'waiting', detail TEXT NOT NULL DEFAULT '', done_at DOUBLE PRECISION, PRIMARY KEY (event_id, hook_id));
CREATE INDEX IF NOT EXISTS webhook_sends_due_idx ON webhook_sends (next_at) WHERE status = 'waiting';
CREATE TABLE IF NOT EXISTS staff_alerts (org_id TEXT NOT NULL, sub TEXT NOT NULL, level TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, PRIMARY KEY (org_id, sub));
CREATE TABLE IF NOT EXISTS widgets (org_id TEXT PRIMARY KEY, public_key TEXT NOT NULL UNIQUE, origins TEXT NOT NULL, enabled INTEGER NOT NULL, daily_limit INTEGER NOT NULL, day TEXT NOT NULL DEFAULT '', used INTEGER NOT NULL DEFAULT 0, updated_by TEXT NOT NULL, updated_at DOUBLE PRECISION NOT NULL);
-- erasure bookkeeping (migration 020)
CREATE TABLE IF NOT EXISTS idempotency_owners (key TEXT PRIMARY KEY, user_id TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idempotency_owners_user_idx ON idempotency_owners(user_id);
CREATE TABLE IF NOT EXISTS erasure_requests (user_id TEXT PRIMARY KEY, pending TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, requested_at TEXT NOT NULL, next_attempt_at TEXT NOT NULL);
"""
# Bump when the schema or seed shape changes; a dev DB from an older shape is rebuilt.
SCHEMA_VERSION = "9"


class DomainRepository(Protocol):
    """Operations the MCP tools require from a domain persistence adapter.

    The methods are synchronous: MCP runs sync tools on worker threads. Code already on the
    event loop must call them through ``asyncio.to_thread``.
    """

    def q(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]: ...

    def x(self, sql: str, args: tuple[Any, ...] = ()) -> int: ...

    def idem_get(self, key: str) -> dict[str, Any] | None: ...

    def idem_put(self, key: str, result: dict[str, Any], user_id: str | None = None) -> None: ...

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

    def x(self, sql: str, args: tuple[Any, ...] = ()) -> int:
        """Run one write and report how many rows it changed (compare-and-set callers need it)."""
        with self._lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur.rowcount

    # Idempotency: a retried write (network blip, user double-tap, LLM re-plans the same call)
    # returns the first result instead of booking twice.
    def idem_get(self, key: str) -> dict[str, Any] | None:
        rows = self.q("SELECT result FROM idempotency WHERE key=?", (key,))
        return json.loads(rows[0]["result"]) if rows else None

    def idem_put(self, key: str, result: dict[str, Any], user_id: str | None = None) -> None:
        self.x("INSERT OR IGNORE INTO idempotency VALUES (?,?,?)", (key, json.dumps(result), datetime.now().isoformat()))
        if user_id is not None:  # lets erasure find the stored result again
            self.x("INSERT OR IGNORE INTO idempotency_owners VALUES (?,?)", (key, user_id))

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

def _plain(value: Any) -> Any:
    """Typed date columns (migration 012) come back as objects; the tools and SQLite use ISO text."""
    if isinstance(value, datetime):
        # Date-only seed values (an order's placed/ETA day) land in timestamptz columns as midnight UTC.
        # SQLite returns them as "2026-12-14"; keep that shape so the model quotes the date the same way
        # and the groundedness check can match it against the tool result.
        if value.utcoffset() in (None, timedelta(0)) and value.time() == time(0, 0) and value.microsecond == 0:
            return value.date().isoformat()
        return value.isoformat()
    return value.isoformat() if isinstance(value, date) else value


class PostgresDomainStore:
    """Production domain persistence on the async pool. Schema is managed by migrations.

    MCP tools are synchronous and run on worker threads, so each call hands a coroutine to
    the event loop that owns the pool and waits for it. ``bind`` attaches the process pool;
    a standalone MCP server or a script that never binds gets a private loop thread and its
    own pool on first use.
    """

    def __init__(self, database_url: str, *, timeout_s: float = 30.0) -> None:
        self.database_url = database_url
        self.timeout_s = timeout_s
        self._pool: Any | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._owned_thread: threading.Thread | None = None
        self._start_guard = threading.Condition()

    def bind(self, pool: Any, loop: asyncio.AbstractEventLoop) -> None:
        self._pool, self._loop = pool, loop

    def _start_owned_pool(self) -> None:
        from ..config import get_settings
        from ..store.pool import create_pool

        loop = asyncio.new_event_loop()
        thread = threading.Thread(target=loop.run_forever, name="sahay-domain-pool", daemon=True)
        thread.start()

        async def open_pool() -> Any:
            pool = create_pool(get_settings().model_copy(update={"database_url": self.database_url}))
            await pool.open(wait=True, timeout=self.timeout_s)
            return pool

        try:
            pool = asyncio.run_coroutine_threadsafe(open_pool(), loop).result(self.timeout_s + 5)
        except BaseException:
            loop.call_soon_threadsafe(loop.stop)
            thread.join(5)
            loop.close()
            raise
        self._pool, self._loop, self._owned_thread = pool, loop, thread

    def close(self) -> None:
        """Close the private pool, if this store created one. A bound pool belongs to its owner."""
        if self._owned_thread is None or self._loop is None or self._pool is None:
            return
        asyncio.run_coroutine_threadsafe(self._pool.close(), self._loop).result(self.timeout_s)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._owned_thread.join(5)
        self._loop.close()
        self._pool = self._loop = self._owned_thread = None

    def _run(self, operation: Callable[[Any], Awaitable[Any]], *, single: bool = False) -> Any:
        with self._start_guard:
            if self._pool is None:
                self._start_owned_pool()
        pool, loop = self._pool, self._loop
        assert loop is not None
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            raise RuntimeError("PostgresDomainStore was called on its own event loop; use asyncio.to_thread")
        if not loop.is_running():
            raise RuntimeError("the event loop that owns the database pool is not running")

        from ..store.pool import statement_connection

        async def execute() -> Any:
            assert pool is not None
            if single:
                async with statement_connection(pool) as conn:
                    return await operation(conn)
            async with pool.connection() as conn:  # commits on success, rolls back on error
                return await operation(conn)

        future = asyncio.run_coroutine_threadsafe(execute(), loop)
        try:
            return future.result(self.timeout_s)
        except concurrent.futures.TimeoutError:
            future.cancel()
            raise

    @staticmethod
    def _sql(sql: str) -> str:
        return sql.replace("?", "%s")

    def q(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        async def read(conn: Any) -> list[dict[str, Any]]:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(self._sql(sql), args or None)
                return [{key: _plain(value) for key, value in row.items()} for row in await cur.fetchall()]

        return self._run(read, single=True)

    def x(self, sql: str, args: tuple[Any, ...] = ()) -> int:
        async def write(conn: Any) -> int:
            return (await conn.execute(self._sql(sql), args or None)).rowcount

        return self._run(write, single=True)

    def idem_get(self, key: str) -> dict[str, Any] | None:
        rows = self.q("SELECT result FROM idempotency WHERE key=?", (key,))
        return json.loads(rows[0]["result"]) if rows else None

    def idem_put(self, key: str, result: dict[str, Any], user_id: str | None = None) -> None:
        async def write(conn: Any) -> None:
            await conn.execute("INSERT INTO idempotency VALUES (%s,%s,%s) ON CONFLICT (key) DO NOTHING",
                               (key, json.dumps(result), datetime.now().isoformat()))
            if user_id is not None:
                await conn.execute("INSERT INTO idempotency_owners VALUES (%s,%s) ON CONFLICT (key) DO NOTHING",
                                   (key, user_id))

        self._run(write)

    def claim_reminder(self, key: str, user_id: str, child_id: str, vaccine: str, due: str, offset: int) -> bool:
        return self.x("INSERT INTO reminder_log VALUES (?,?,?,?,?,?,?) ON CONFLICT (key) DO NOTHING",
                      (key, user_id, child_id, vaccine, due, offset, datetime.now().isoformat())) == 1

    def create_consult(self, booking_id: str, user_id: str, slot_id: str) -> None:
        self.x("INSERT INTO consults VALUES (?,?,?,?)", (booking_id, user_id, slot_id, datetime.now().isoformat()))

    def upsert_reminder(self, reminder_id: str, user_id: str, child_id: str, channel: str) -> None:
        self.x("""INSERT INTO reminders VALUES (?,?,?,?,1,?) ON CONFLICT (reminder_id) DO UPDATE
                  SET channel=EXCLUDED.channel, active=1, created_at=EXCLUDED.created_at""",
               (reminder_id, user_id, child_id, channel, datetime.now().isoformat()))
