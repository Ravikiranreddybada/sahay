"""Outbound message log + inbound dedupe for messaging channels.

Every message we send (chat reply, vaccine reminder) is written here first, with its
delivery status. Without a provider token the status is `simulated` and nothing leaves the
machine, so the full channel flow runs in dev, CI and demos.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any


class Outbox:
    def __init__(self, path: str) -> None:
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""CREATE TABLE IF NOT EXISTS outbox (
                id TEXT PRIMARY KEY, channel TEXT, recipient TEXT, user_id TEXT, kind TEXT,
                body TEXT, payload TEXT, status TEXT, error TEXT, created_at REAL,
                attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at REAL, lease_owner TEXT, lease_until REAL,
                delivered_at REAL);
            CREATE TABLE IF NOT EXISTS inbound_seen (msg_id TEXT PRIMARY KEY, seen_at REAL);""")
        # SQLite does not support ADD COLUMN IF NOT EXISTS.  These guarded, additive
        # changes keep developer/demo databases forward-compatible while production
        # uses an explicit migration runner.
        existing = {row[1] for row in self.db.execute("PRAGMA table_info(outbox)")}
        for name, ddl in {
            "attempts": "INTEGER NOT NULL DEFAULT 0",
            "next_attempt_at": "REAL",
            "lease_owner": "TEXT",
            "lease_until": "REAL",
            "delivered_at": "REAL",
        }.items():
            if name not in existing:
                self.db.execute(f"ALTER TABLE outbox ADD COLUMN {name} {ddl}")
        self.db.commit()

    def record(self, *, channel: str, recipient: str, user_id: str | None, kind: str, body: str, payload: dict[str, Any],
               status: str, error: str | None = None) -> str:
        mid = "OUT-" + uuid.uuid4().hex[:10]
        with self._lock:
            self.db.execute(
                """INSERT INTO outbox (id, channel, recipient, user_id, kind, body, payload, status, error, created_at,
                   next_attempt_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (mid, channel, recipient, user_id, kind, body, json.dumps(payload), status, error, time.time(), time.time()),
            )
            self.db.commit()
        return mid

    def claim(self, worker_id: str, *, lease_s: float = 30, now: float | None = None,
              message_id: str | None = None) -> dict[str, Any] | None:
        """Atomically lease one due message for a worker.

        A crashed worker's lease expires, making the message available again.  The
        method is intentionally storage-local; the same API maps directly to
        ``SELECT ... FOR UPDATE SKIP LOCKED`` in the production Postgres adapter.
        """
        now = time.time() if now is None else now
        with self._lock:
            self.db.execute("BEGIN IMMEDIATE")
            sql = """SELECT id, channel, recipient, user_id, kind, body, payload, attempts FROM outbox
                     WHERE status IN ('pending', 'retry') AND next_attempt_at <= ?
                       AND (lease_until IS NULL OR lease_until <= ?)"""
            args: tuple[Any, ...] = (now, now)
            if message_id is not None:
                sql += " AND id=?"
                args += (message_id,)
            row = self.db.execute(sql + " ORDER BY created_at LIMIT 1", args).fetchone()
            if row is None:
                self.db.commit()
                return None
            self.db.execute(
                "UPDATE outbox SET lease_owner=?, lease_until=?, attempts=attempts+1 WHERE id=?",
                (worker_id, now + lease_s, row[0]),
            )
            self.db.commit()
        keys = ["id", "channel", "recipient", "user_id", "kind", "body", "payload", "attempts"]
        message = dict(zip(keys, row))
        message["payload"] = json.loads(message["payload"])
        return message

    def mark_sent(self, message_id: str, worker_id: str) -> bool:
        with self._lock:
            cur = self.db.execute(
                """UPDATE outbox SET status='sent', error=NULL, lease_owner=NULL, lease_until=NULL, delivered_at=?
                   WHERE id=? AND lease_owner=? AND status IN ('pending', 'retry')""",
                (time.time(), message_id, worker_id),
            )
            self.db.commit()
        return cur.rowcount == 1

    def mark_retry(self, message_id: str, worker_id: str, error: str, *, now: float | None = None) -> bool:
        """Release a failed lease with bounded exponential backoff (maximum one hour)."""
        now = time.time() if now is None else now
        with self._lock:
            row = self.db.execute("SELECT attempts FROM outbox WHERE id=? AND lease_owner=?", (message_id, worker_id)).fetchone()
            if row is None:
                return False
            delay = min(3600, 2 ** min(int(row[0]), 12))
            cur = self.db.execute(
                """UPDATE outbox SET status='retry', error=?, next_attempt_at=?, lease_owner=NULL, lease_until=NULL
                   WHERE id=? AND lease_owner=?""",
                (error[:300], now + delay, message_id, worker_id),
            )
            self.db.commit()
        return cur.rowcount == 1

    def first_time(self, msg_id: str) -> bool:
        """WhatsApp retries a webhook until it gets a 200, so one user message can arrive 2-3
        times. Processing it twice would answer twice, or confirm a cancellation twice."""
        with self._lock:
            cur = self.db.execute("INSERT OR IGNORE INTO inbound_seen VALUES (?,?)", (msg_id, time.time()))
            self.db.commit()
        return cur.rowcount == 1

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.db.execute(
                "SELECT id, channel, recipient, user_id, kind, body, status, error, created_at, attempts, next_attempt_at FROM outbox ORDER BY created_at DESC LIMIT ?",
                (limit,)).fetchall()
        keys = ["id", "channel", "recipient", "user_id", "kind", "body", "status", "error", "created_at", "attempts", "next_attempt_at"]
        return [dict(zip(keys, r)) for r in rows]


def apply_postgres_migrations(database_url: str) -> None:
    """Apply immutable outbox migrations once, before API/worker deployment."""
    try:
        import psycopg
    except ImportError as exc:  # pragma: no cover - depends on installation extras
        raise RuntimeError("Postgres outbox requires the sahay production dependencies") from exc
    migrations = sorted((Path(__file__).resolve().parents[2] / "migrations").glob("*.sql"))
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
            for migration in migrations:
                version = migration.stem
                cur.execute("SELECT 1 FROM schema_migrations WHERE version=%s", (version,))
                if cur.fetchone() is None:
                    cur.execute(migration.read_text())
                    cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))


class PostgresOutbox:
    """Postgres implementation shared by API replicas and dedicated workers.

    Migrations are intentionally external to startup: operators apply them before
    rolling out code, avoiding surprise DDL locks during request handling.
    """

    def __init__(self, database_url: str) -> None:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:  # pragma: no cover - depends on installation extras
            raise RuntimeError("Postgres outbox requires the sahay production dependencies") from exc
        self._psycopg = psycopg
        self._lock = threading.Lock()
        self.db = psycopg.connect(database_url, row_factory=dict_row)

    def record(self, *, channel: str, recipient: str, user_id: str | None, kind: str, body: str,
               payload: dict[str, Any], status: str, error: str | None = None) -> str:
        message_id = "OUT-" + uuid.uuid4().hex[:10]
        with self._lock, self.db.cursor() as cur:
            cur.execute(
                """INSERT INTO outbox (id, channel, recipient, user_id, kind, body, payload, status, error)
                   VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s)""",
                (message_id, channel, recipient, user_id, kind, body, json.dumps(payload), status, error),
            )
            self.db.commit()
        return message_id

    def first_time(self, msg_id: str) -> bool:
        with self._lock, self.db.cursor() as cur:
            cur.execute("INSERT INTO inbound_seen (msg_id) VALUES (%s) ON CONFLICT DO NOTHING", (msg_id,))
            self.db.commit()
            return cur.rowcount == 1

    def claim(self, worker_id: str, *, lease_s: float = 30, now: float | None = None,
              message_id: str | None = None) -> dict[str, Any] | None:
        # `FOR UPDATE SKIP LOCKED` makes concurrent worker claims non-blocking.
        now = time.time() if now is None else now
        with self._lock, self.db.transaction(), self.db.cursor() as cur:
            cur.execute(
                """WITH candidate AS (
                     SELECT id FROM outbox
                     WHERE status IN ('pending', 'retry')
                       AND next_attempt_at <= to_timestamp(%s)
                       AND (lease_until IS NULL OR lease_until <= to_timestamp(%s))
                       AND (%s::text IS NULL OR id=%s)
                     ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
                   )
                   UPDATE outbox o SET lease_owner=%s, lease_until=to_timestamp(%s), attempts=o.attempts+1
                   FROM candidate WHERE o.id=candidate.id
                   RETURNING o.id, o.channel, o.recipient, o.user_id, o.kind, o.body, o.payload, o.attempts""",
                (now, now, message_id, message_id, worker_id, now + lease_s),
            )
            row = cur.fetchone()
        return dict(row) if row else None

    def mark_sent(self, message_id: str, worker_id: str) -> bool:
        with self._lock, self.db.cursor() as cur:
            cur.execute(
                """UPDATE outbox SET status='sent', error=NULL, lease_owner=NULL, lease_until=NULL, delivered_at=now()
                   WHERE id=%s AND lease_owner=%s AND status IN ('pending', 'retry')""",
                (message_id, worker_id),
            )
            self.db.commit()
            return cur.rowcount == 1

    def mark_retry(self, message_id: str, worker_id: str, error: str, *, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self._lock, self.db.cursor() as cur:
            cur.execute(
                """UPDATE outbox SET status='retry', error=%s,
                     next_attempt_at=to_timestamp(%s) + make_interval(secs => LEAST(3600, power(2, LEAST(attempts, 12))::int)),
                     lease_owner=NULL, lease_until=NULL
                   WHERE id=%s AND lease_owner=%s""",
                (error[:300], now, message_id, worker_id),
            )
            self.db.commit()
            return cur.rowcount == 1

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self.db.cursor() as cur:
            cur.execute(
                """SELECT id, channel, recipient, user_id, kind, body, status, error,
                          EXTRACT(EPOCH FROM created_at) AS created_at, attempts,
                          EXTRACT(EPOCH FROM next_attempt_at) AS next_attempt_at
                   FROM outbox ORDER BY created_at DESC LIMIT %s""",
                (limit,),
            )
            return list(cur.fetchall())
