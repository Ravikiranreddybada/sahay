"""Outbound message log + inbound dedupe for messaging channels.

Every message we send (chat reply, vaccine reminder) is written here first, with its
delivery status. Without a provider token the status is `simulated` and nothing leaves the
machine, so the full channel flow runs in dev, CI and demos.

Delivery is at-least-once. A worker leases a row, sends it, then marks it; a crash between
the send and the mark means the row is sent again with the same row id. After
`max_attempts` a row becomes `dead` and is never dispatched again.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

from ..obs import metrics
from ..safety.pii import redact
from ..store.cursor import decode_cursor, encode_cursor
from ..store.migrate import apply_migrations as apply_postgres_migrations

__all__ = ["DEFAULT_MAX_ATTEMPTS", "Outbox", "PostgresOutbox", "apply_postgres_migrations", "decrypt_outbox",
           "protect_outbox"]

DEFAULT_MAX_ATTEMPTS = 8
_LIST_KEYS = ["id", "channel", "recipient", "user_id", "kind", "body", "status", "error", "created_at", "attempts",
              "next_attempt_at"]
_CLAIM_KEYS = ["id", "channel", "recipient", "user_id", "kind", "body", "payload", "attempts"]


def protect_outbox(recipient: str, payload: dict[str, Any], key: str) -> tuple[str, dict[str, str]]:
    from cryptography.fernet import Fernet

    token = Fernet(key.encode()).encrypt(json.dumps({"recipient": recipient, "payload": payload}).encode()).decode()
    return "enc:" + token, {"_sealed_delivery": token}


def decrypt_outbox(message: dict[str, Any], key: str) -> dict[str, Any]:
    from cryptography.fernet import Fernet

    token = message.get("payload", {}).get("_sealed_delivery")
    if not isinstance(token, str):
        return message
    content = json.loads(Fernet(key.encode()).decrypt(token.encode()))
    return {**message, "recipient": content["recipient"], "payload": content["payload"]}


def _count_dead(rows: int) -> None:
    if rows > 0:
        metrics.OUTBOX_DEAD.inc(rows)


class Outbox:
    """SQLite implementation for one development process."""

    def __init__(self, path: str, *, max_attempts: int = DEFAULT_MAX_ATTEMPTS) -> None:
        self.max_attempts = max_attempts
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""CREATE TABLE IF NOT EXISTS outbox (
                id TEXT PRIMARY KEY, channel TEXT, recipient TEXT, user_id TEXT, kind TEXT,
                body TEXT, payload TEXT, status TEXT, error TEXT, created_at REAL,
                attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at REAL, lease_owner TEXT, lease_until REAL,
                delivered_at REAL, dedupe_key TEXT);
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
            "dedupe_key": "TEXT",
        }.items():
            if name not in existing:
                self.db.execute(f"ALTER TABLE outbox ADD COLUMN {name} {ddl}")
        self.db.executescript("""CREATE UNIQUE INDEX IF NOT EXISTS outbox_dedupe_idx ON outbox(dedupe_key);
            CREATE INDEX IF NOT EXISTS outbox_created_idx ON outbox(created_at DESC, id DESC);""")
        self.db.commit()

    def record(self, *, channel: str, recipient: str, user_id: str | None, kind: str, body: str, payload: dict[str, Any],
               status: str, error: str | None = None, dedupe_key: str | None = None) -> str:
        """Persist one message. A repeated `dedupe_key` returns the first row's id."""
        mid = "OUT-" + uuid.uuid4().hex[:10]
        with self._lock:
            cur = self.db.execute(
                """INSERT INTO outbox (id, channel, recipient, user_id, kind, body, payload, status, error, created_at,
                   next_attempt_at, dedupe_key) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (dedupe_key) DO NOTHING""",
                (mid, channel, recipient, user_id, kind, body, json.dumps(payload), status, error, time.time(),
                 time.time(), dedupe_key),
            )
            if cur.rowcount == 0:
                mid = self.db.execute("SELECT id FROM outbox WHERE dedupe_key=?", (dedupe_key,)).fetchone()[0]
            self.db.commit()
        return mid

    def find_by_key(self, dedupe_key: str) -> str | None:
        with self._lock:
            row = self.db.execute("SELECT id FROM outbox WHERE dedupe_key=?", (dedupe_key,)).fetchone()
        return row[0] if row else None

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
            # A row whose worker keeps dying never reaches mark_retry: retire it here.
            exhausted = self.db.execute(
                """UPDATE outbox SET status='dead', error=COALESCE(error, 'attempts exhausted'), lease_owner=NULL,
                     lease_until=NULL
                   WHERE status IN ('pending', 'retry') AND attempts >= ? AND (lease_until IS NULL OR lease_until <= ?)""",
                (self.max_attempts, now),
            ).rowcount
            sql = """SELECT id, channel, recipient, user_id, kind, body, payload, attempts FROM outbox
                     WHERE status IN ('pending', 'retry') AND next_attempt_at <= ?
                       AND (lease_until IS NULL OR lease_until <= ?)"""
            args: tuple[Any, ...] = (now, now)
            if message_id is not None:
                sql += " AND id=?"
                args += (message_id,)
            row = self.db.execute(sql + " ORDER BY created_at LIMIT 1", args).fetchone()
            if row is not None:
                self.db.execute(
                    "UPDATE outbox SET lease_owner=?, lease_until=?, attempts=attempts+1 WHERE id=?",
                    (worker_id, now + lease_s, row[0]),
                )
            self.db.commit()
        _count_dead(exhausted)
        if row is None:
            return None
        message = dict(zip(_CLAIM_KEYS, row, strict=False))
        message["attempts"] += 1  # includes this attempt, as the Postgres adapter reports it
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
        """Release a failed lease: retry with bounded backoff, or `dead` after `max_attempts`."""
        now = time.time() if now is None else now
        with self._lock:
            row = self.db.execute("SELECT attempts FROM outbox WHERE id=? AND lease_owner=?", (message_id, worker_id)).fetchone()
            if row is None:
                return False
            status = "dead" if int(row[0]) >= self.max_attempts else "retry"
            delay = min(3600, 2 ** min(int(row[0]), 12))
            cur = self.db.execute(
                """UPDATE outbox SET status=?, error=?, next_attempt_at=?, lease_owner=NULL, lease_until=NULL
                   WHERE id=? AND lease_owner=?""",
                (status, redact(error[:300]).text, now + delay, message_id, worker_id),
            )
            self.db.commit()
        if status == "dead":
            _count_dead(cur.rowcount)
        return cur.rowcount == 1

    def first_time(self, msg_id: str) -> bool:
        """WhatsApp retries a webhook until it gets a 200, so one user message can arrive 2-3
        times. Processing it twice would answer twice, or confirm a cancellation twice."""
        with self._lock:
            cur = self.db.execute("INSERT OR IGNORE INTO inbound_seen VALUES (?,?)", (msg_id, time.time()))
            self.db.commit()
        return cur.rowcount == 1

    def page(self, limit: int = 50, *, before: str | None = None,
             status: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
        """Newest first, with the cursor for the next page (None on the last page)."""
        clauses: list[str] = []
        args: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            args.append(status)
        if before:
            at, mid = decode_cursor(before, 2)
            clauses.append("(created_at, id) < (?, ?)")
            args.extend([at, mid])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._lock:
            rows = self.db.execute(
                f"SELECT {', '.join(_LIST_KEYS)} FROM outbox{where} ORDER BY created_at DESC, id DESC LIMIT ?",
                (*args, limit),
            ).fetchall()
        items = [dict(zip(_LIST_KEYS, r, strict=False)) for r in rows]
        more = bool(items) and len(items) == limit
        return items, encode_cursor(items[-1]["created_at"], items[-1]["id"]) if more else None

    def list(self, limit: int = 50, *, before: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        return self.page(limit, before=before, status=status)[0]


class PostgresOutbox:
    """Postgres implementation shared by API replicas and dedicated workers.

    Every call borrows a connection from the process pool and commits when it returns it.
    Migrations are intentionally external to startup: operators apply them before
    rolling out code, avoiding surprise DDL locks during request handling.
    """

    def __init__(self, pool: Any, *, max_attempts: int = DEFAULT_MAX_ATTEMPTS) -> None:
        self.pool = pool
        self.max_attempts = max_attempts

    async def record(self, *, channel: str, recipient: str, user_id: str | None, kind: str, body: str,
                     payload: dict[str, Any], status: str, error: str | None = None,
                     dedupe_key: str | None = None) -> str:
        message_id = "OUT-" + uuid.uuid4().hex[:10]
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """INSERT INTO outbox (id, channel, recipient, user_id, kind, body, payload, status, error, dedupe_key)
                   VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s) ON CONFLICT (dedupe_key) DO NOTHING RETURNING id""",
                (message_id, channel, recipient, user_id, kind, body, json.dumps(payload), status, error, dedupe_key),
            )
            if await cur.fetchone() is None:
                cur = await conn.execute("SELECT id FROM outbox WHERE dedupe_key=%s", (dedupe_key,))
                message_id = (await cur.fetchone())[0]
        return message_id

    async def find_by_key(self, dedupe_key: str) -> str | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT id FROM outbox WHERE dedupe_key=%s", (dedupe_key,))
            row = await cur.fetchone()
        return row[0] if row else None

    async def first_time(self, msg_id: str) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute("INSERT INTO inbound_seen (msg_id) VALUES (%s) ON CONFLICT DO NOTHING", (msg_id,))
            return cur.rowcount == 1

    async def claim(self, worker_id: str, *, lease_s: float = 30, now: float | None = None,
                    message_id: str | None = None) -> dict[str, Any] | None:
        # `FOR UPDATE SKIP LOCKED` makes concurrent worker claims non-blocking.
        from psycopg.rows import dict_row

        now = time.time() if now is None else now
        async with self.pool.connection() as conn:
            async with conn.transaction():
                exhausted = await conn.execute(
                    """UPDATE outbox SET status='dead', error=COALESCE(error, 'attempts exhausted'), lease_owner=NULL,
                         lease_until=NULL
                       WHERE id IN (
                         SELECT id FROM outbox
                         WHERE status IN ('pending', 'retry') AND attempts >= %s
                           AND (lease_until IS NULL OR lease_until <= to_timestamp(%s))
                         FOR UPDATE SKIP LOCKED)""",
                    (self.max_attempts, now),
                )
                dead = exhausted.rowcount
                async with conn.cursor(row_factory=dict_row) as cur:
                    await cur.execute(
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
                    row = await cur.fetchone()
        _count_dead(dead)
        return dict(row) if row else None

    async def mark_sent(self, message_id: str, worker_id: str) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """UPDATE outbox SET status='sent', error=NULL, lease_owner=NULL, lease_until=NULL, delivered_at=now()
                   WHERE id=%s AND lease_owner=%s AND status IN ('pending', 'retry')""",
                (message_id, worker_id),
            )
            return cur.rowcount == 1

    async def mark_retry(self, message_id: str, worker_id: str, error: str, *, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """UPDATE outbox SET status=CASE WHEN attempts >= %s THEN 'dead' ELSE 'retry' END, error=%s,
                     next_attempt_at=to_timestamp(%s) + make_interval(secs => LEAST(3600, power(2, LEAST(attempts, 12))::int)),
                     lease_owner=NULL, lease_until=NULL
                   WHERE id=%s AND lease_owner=%s RETURNING status""",
                (self.max_attempts, redact(error[:300]).text, now, message_id, worker_id),
            )
            row = await cur.fetchone()
        if row and row[0] == "dead":
            _count_dead(1)
        return row is not None

    async def page(self, limit: int = 50, *, before: str | None = None,
                   status: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
        from psycopg.rows import dict_row

        clauses: list[str] = []
        args: list[Any] = []
        if status is not None:
            clauses.append("status = %s")
            args.append(status)
        if before:
            at, mid = decode_cursor(before, 2)
            clauses.append("(created_at, id) < (%s::timestamptz, %s)")
            args.extend([at, mid])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        async with self.pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    f"""SELECT id, channel, recipient, user_id, kind, body, status, error,
                              EXTRACT(EPOCH FROM created_at)::float8 AS created_at, attempts,
                              EXTRACT(EPOCH FROM next_attempt_at)::float8 AS next_attempt_at,
                              created_at::text AS cursor_at
                       FROM outbox{where} ORDER BY outbox.created_at DESC, id DESC LIMIT %s""",
                    (*args, limit),
                )
                items = [dict(row) for row in await cur.fetchall()]
        positions = [item.pop("cursor_at") for item in items]
        more = bool(items) and len(items) == limit
        return items, encode_cursor(positions[-1], items[-1]["id"]) if more else None

    async def list(self, limit: int = 50, *, before: str | None = None,
                   status: str | None = None) -> list[dict[str, Any]]:
        return (await self.page(limit, before=before, status=status))[0]
