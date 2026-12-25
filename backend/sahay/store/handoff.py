"""Human handoff queue. The ticket carries a ready-made context packet (intent, entities,
redacted transcript, what the bot already tried) so the human agent does not re-ask the user
everything — the main cost of a bad bot-to-human handoff."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

from ..safety.pii import redact_packet
from .cursor import decode_cursor, encode_cursor

_KEYS = ["ticket_id", "thread_id", "user_id", "priority", "reason", "packet", "status", "created_at"]
_NEW = ("ticket_id", "reason", "created_at")
# Open tickets first, then by priority, then newest. The ticket id breaks ties.
_AFTER = ("((status='open') < {p} OR ((status='open') = {p} AND (priority > {p} OR (priority = {p} AND "
          "(created_at, ticket_id) < ({at}, {p})))))")
_ORDER = "ORDER BY (status='open') DESC, priority ASC, created_at DESC, ticket_id DESC LIMIT {p}"


class HandoffQueue:
    def __init__(self, path: str) -> None:
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS handoffs (ticket_id TEXT PRIMARY KEY, thread_id TEXT, user_id TEXT, "
            "priority TEXT, reason TEXT, packet TEXT, status TEXT, created_at REAL)"
        )
        self.db.commit()

    def create(self, *, thread_id: str, user_id: str, priority: str, reason: str, packet: dict[str, Any]) -> str:
        tid = "HND-" + uuid.uuid4().hex[:8].upper()
        with self._lock:
            self.db.execute(
                "INSERT INTO handoffs VALUES (?,?,?,?,?,?,?,?)",
                (tid, thread_id, user_id, priority, reason, json.dumps(redact_packet(packet), default=str), "open", time.time()),
            )
            self.db.commit()
        return tid

    def resolve(self, ticket_id: str, note: str | None = None) -> bool:
        with self._lock:
            cur = self.db.execute("UPDATE handoffs SET status='resolved', packet=json_set(packet, '$.resolution', ?) "
                                  "WHERE ticket_id=? AND status='open'", (note or "", ticket_id))
            self.db.commit()
        return cur.rowcount == 1

    def reply(self, ticket_id: str, message: str, close: bool = False) -> bool:
        """Add a message the member will see. Only an open ticket takes one."""
        with self._lock:
            row = self.db.execute("SELECT packet FROM handoffs WHERE ticket_id=? AND status='open'", (ticket_id,)).fetchone()
            if not row:
                return False
            packet = json.loads(row[0])
            packet.setdefault("replies", []).append({"at": time.time(), "message": message})
            self.db.execute("UPDATE handoffs SET packet=?, status=? WHERE ticket_id=?",
                            (json.dumps(packet, default=str), "resolved" if close else "open", ticket_id))
            self.db.commit()
        return True

    def for_user(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.db.execute(f"SELECT {', '.join(_KEYS)} FROM handoffs WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                                   (user_id, limit)).fetchall()
        return [{**dict(zip(_KEYS, r, strict=False)), "packet": json.loads(r[5])} for r in rows]

    def since(self, user_ids: list[str], at: float) -> list[dict[str, Any]]:
        """New tickets of these people, without the text: only what an alert needs."""
        with self._lock:
            rows = self.db.execute("SELECT ticket_id, reason, created_at FROM handoffs WHERE created_at >= ? AND user_id IN "
                                   "(SELECT value FROM json_each(?)) ORDER BY created_at", (at, json.dumps(user_ids))).fetchall()
        return [dict(zip(_NEW, r, strict=True)) for r in rows]

    def page(self, limit: int = 50, *, before: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
        where, args = "", []
        if before:
            is_open, priority, at, ticket = decode_cursor(before, 4)
            where = " WHERE " + _AFTER.format(p="?", at="?")
            args = [is_open, is_open, priority, priority, at, ticket]
        with self._lock:
            rows = self.db.execute(
                f"SELECT {', '.join(_KEYS)} FROM handoffs{where} {_ORDER.format(p='?')}", (*args, limit),
            ).fetchall()
        items = [{**dict(zip(_KEYS, r, strict=False)), "packet": json.loads(r[5])} for r in rows]
        if not items or len(items) < limit:
            return items, None
        last = items[-1]
        return items, encode_cursor(int(last["status"] == "open"), last["priority"], last["created_at"], last["ticket_id"])

    def list(self, limit: int = 50, *, before: str | None = None) -> list[dict[str, Any]]:
        return self.page(limit, before=before)[0]



class AsyncPostgresHandoffQueue:
    def __init__(self, pool: Any) -> None:
        self.pool = pool

    async def create(self, *, thread_id: str, user_id: str, priority: str, reason: str, packet: dict[str, Any]) -> str:
        ticket_id = "HND-" + uuid.uuid4().hex[:8].upper()
        async with self.pool.connection() as conn:
            await conn.execute("""INSERT INTO handoffs (ticket_id, thread_id, user_id, priority, reason, packet, status)
                               VALUES (%s,%s,%s,%s,%s,%s::jsonb,'open')""",
                               (ticket_id, thread_id, user_id, priority, reason, json.dumps(redact_packet(packet), default=str)))
        return ticket_id

    async def resolve(self, ticket_id: str, note: str | None = None) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute("""UPDATE handoffs SET status='resolved', packet=jsonb_set(packet, '{resolution}', to_jsonb(%s::text), true)
                                     WHERE ticket_id=%s AND status='open'""", (note or "", ticket_id))
            return cur.rowcount == 1

    async def reply(self, ticket_id: str, message: str, close: bool = False) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """UPDATE handoffs SET status=%s, packet=jsonb_set(packet, '{replies}',
                       COALESCE(packet->'replies', '[]'::jsonb)
                       || jsonb_build_object('at', EXTRACT(EPOCH FROM now()), 'message', %s::text), true)
                   WHERE ticket_id=%s AND status='open'""", ("resolved" if close else "open", message, ticket_id))
            return cur.rowcount == 1

    async def for_user(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT ticket_id, thread_id, user_id, priority, reason, packet, status, EXTRACT(EPOCH FROM created_at)::float8
                   FROM handoffs WHERE user_id=%s ORDER BY created_at DESC LIMIT %s""", (user_id, limit))
            return [dict(zip(_KEYS, row, strict=False)) for row in await cur.fetchall()]

    async def since(self, user_ids: list[str], at: float) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT ticket_id, reason, EXTRACT(EPOCH FROM created_at)::float8 FROM handoffs "
                                     "WHERE created_at >= to_timestamp(%s) AND user_id = ANY(%s) ORDER BY created_at", (at, user_ids))
            return [dict(zip(_NEW, r, strict=True)) for r in await cur.fetchall()]

    async def page(self, limit: int = 50, *, before: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
        where, args = "", []
        if before:
            is_open, priority, at, ticket = decode_cursor(before, 4)
            where = " WHERE " + _AFTER.format(p="%s", at="%s::timestamptz")
            args = [bool(is_open), bool(is_open), priority, priority, at, ticket]
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                f"""SELECT ticket_id, thread_id, user_id, priority, reason, packet, status,
                       EXTRACT(EPOCH FROM created_at)::float8, created_at::text
                    FROM handoffs{where} {_ORDER.format(p='%s')}""", (*args, limit))
            rows = await cur.fetchall()
        items = [dict(zip(_KEYS, row[:8], strict=False)) for row in rows]
        if not items or len(items) < limit:
            return items, None
        last = items[-1]
        return items, encode_cursor(int(last["status"] == "open"), last["priority"], rows[-1][8], last["ticket_id"])

    async def list(self, limit: int = 50, *, before: str | None = None) -> list[dict[str, Any]]:
        return (await self.page(limit, before=before))[0]
