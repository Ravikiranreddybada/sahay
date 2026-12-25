"""Span tracer for the agent pipeline.

Why own it instead of only Langfuse/Phoenix: the debugging story ("which node pulled stale
context?") needs node-level spans with *inputs, outputs, token counts and the retrieved
chunk ids* stored next to each other and queryable by the UI. The span shape is
OpenTelemetry-compatible (trace_id/span_id/parent_id/attributes), so an OTLP exporter
can forward the same data to Langfuse / Phoenix / Tempo in production.
"""

from __future__ import annotations

import asyncio
import base64
import builtins
import contextvars
import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from ..store.sql import store_call
from ..store.tenant import current_org, org_scope

_current_trace: contextvars.ContextVar[Trace | None] = contextvars.ContextVar("trace", default=None)
_current_span: contextvars.ContextVar[Span | None] = contextvars.ContextVar("span", default=None)
_request_t0: contextvars.ContextVar[float | None] = contextvars.ContextVar("request_t0", default=None)


def request_arrived() -> None:
    """Remember when this request reached the API, so a trace can say how long it waited before the engine."""
    _request_t0.set(time.perf_counter())


def _encode_cursor(started_at: float, trace_id: str) -> str:
    return base64.urlsafe_b64encode(f"{started_at:.9f}\n{trace_id}".encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[float, str] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, trace_id = raw.split("\n", 1)
        return float(stamp), trace_id
    except (ValueError, UnicodeDecodeError):
        return None


@dataclass
class Span:
    name: str
    trace_id: str
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    parent_id: str | None = None
    kind: str = "node"  # node | llm | tool | retrieval | guard
    start: float = field(default_factory=time.perf_counter)
    end: float | None = None
    status: str = "ok"
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ms(self) -> float:
        return round(((self.end or time.perf_counter()) - self.start) * 1000, 2)

    def set(self, **attrs: Any) -> None:
        self.attributes.update(attrs)

    def to_dict(self, t0: float) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "kind": self.kind,
            "status": self.status,
            "offset_ms": round((self.start - t0) * 1000, 2),
            "duration_ms": self.duration_ms,
            "attributes": self.attributes,
        }


@dataclass
class Trace:
    trace_id: str
    thread_id: str
    user_id: str
    query: str
    started_at: float = field(default_factory=time.time)
    t0: float = field(default_factory=time.perf_counter)
    spans: list[Span] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    before_ms: float = 0.0  # sign-in check, limits, turn lock and pending question: all before the engine starts
    org: str | None = None  # the client scope it was made in; the writer runs outside any request

    def totals(self) -> dict[str, Any]:
        tok_in = sum(s.attributes.get("tokens_in", 0) for s in self.spans)
        tok_out = sum(s.attributes.get("tokens_out", 0) for s in self.spans)
        cost = sum(s.attributes.get("cost_usd", 0.0) for s in self.spans)
        return {
            "tokens_in": tok_in,
            "tokens_out": tok_out,
            "cost_usd": round(cost, 6),
            "llm_calls": sum(1 for s in self.spans if s.kind == "llm"),
            "tool_calls": sum(1 for s in self.spans if s.kind == "tool"),
            "latency_ms": round((time.perf_counter() - self.t0) * 1000, 2),
            "before_ms": self.before_ms,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "thread_id": self.thread_id,
            "user_id": self.user_id,
            "query": self.query,
            "started_at": self.started_at,
            "meta": self.meta,
            "totals": self.totals(),
            "spans": [s.to_dict(self.t0) for s in self.spans],
        }


def current_trace() -> Trace | None:
    return _current_trace.get()


@contextmanager
def start_trace(thread_id: str, user_id: str, query: str) -> Iterator[Trace]:
    trace = Trace(trace_id=uuid.uuid4().hex, thread_id=thread_id, user_id=user_id, query=query)
    if (arrived := _request_t0.get()) is not None:
        trace.before_ms = round((trace.t0 - arrived) * 1000, 2)
    tok = _current_trace.set(trace)
    try:
        yield trace
    finally:
        _current_trace.reset(tok)


@contextmanager
def span(name: str, kind: str = "node", **attrs: Any) -> Iterator[Span]:
    trace = _current_trace.get()
    parent = _current_span.get()
    s = Span(
        name=name,
        trace_id=trace.trace_id if trace else "detached",
        parent_id=parent.span_id if parent else None,
        kind=kind,
        attributes=dict(attrs),
    )
    tok = _current_span.set(s)
    try:
        yield s
    except Exception as exc:
        s.status = "error"
        s.set(error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        s.end = time.perf_counter()
        _current_span.reset(tok)
        if trace is not None:
            trace.spans.append(s)


class TraceStore:
    """SQLite in dev. In prod the same rows go to Postgres (hot, 7 days) + S3 parquet (cold)."""

    def __init__(self, path: str) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS traces (
                trace_id TEXT PRIMARY KEY, thread_id TEXT, user_id TEXT, query TEXT,
                started_at REAL, intent TEXT, latency_ms REAL, cost_usd REAL,
                grounded INTEGER, body TEXT)"""
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS ix_traces_started ON traces(started_at DESC)")
        self._db.execute("CREATE INDEX IF NOT EXISTS ix_traces_user_thread_started ON traces(user_id, thread_id, started_at DESC, trace_id DESC)")
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS feedback (
                trace_id TEXT, rating INTEGER, comment TEXT, created_at REAL)"""
        )
        self._db.execute("CREATE TABLE IF NOT EXISTS feedback_reviews (trace_id TEXT PRIMARY KEY, decision TEXT, eval_case TEXT, decided_at REAL)")
        self._db.commit()
        self.exporter: Any | None = None  # OTLPExporter when SAHAY_OTLP_ENDPOINT is set

    def save(self, trace: Trace) -> None:
        body = trace.to_dict()
        if self.exporter is not None:
            self.exporter.submit(body)
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO traces VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    trace.trace_id,
                    trace.thread_id,
                    trace.user_id,
                    trace.query,
                    trace.started_at,
                    trace.meta.get("intent"),
                    body["totals"]["latency_ms"],
                    body["totals"]["cost_usd"],
                    int(bool(trace.meta.get("grounded"))),
                    json.dumps(body, default=str),
                ),
            )
            self._db.commit()

    @staticmethod
    def cursor(row: dict[str, Any]) -> str:
        return _encode_cursor(float(row["started_at"]), str(row["trace_id"]))

    def list(self, limit: int = 50, *, before: str | None = None, user_id: str | None = None) -> builtins.list[dict[str, Any]]:
        cursor = _decode_cursor(before) if before else None
        clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            clauses.append("user_id = ?")
            params.append(user_id)
        if cursor:
            clauses.append("(started_at < ? OR (started_at = ? AND trace_id < ?))")
            params.extend([cursor[0], cursor[0], cursor[1]])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._lock:
            rows = self._db.execute(
                "SELECT trace_id, thread_id, user_id, query, started_at, intent, latency_ms, cost_usd, grounded "
                f"FROM traces{where} ORDER BY started_at DESC, trace_id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        keys = ["trace_id", "thread_id", "user_id", "query", "started_at", "intent", "latency_ms", "cost_usd", "grounded"]
        return [dict(zip(keys, r, strict=False)) for r in rows]

    def get(self, trace_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT body FROM traces WHERE trace_id=?", (trace_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def owner(self, trace_id: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT user_id FROM traces WHERE trace_id=?", (trace_id,)).fetchone()
        return row[0] if row else None

    def threads_of(self, user_id: str) -> builtins.list[str]:
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT DISTINCT thread_id FROM traces WHERE user_id=?", (user_id,)).fetchall()]

    def delete_user(self, user_id: str) -> int:
        """Right to erasure (DPDP Act 2023 s.12): drop the member's traces and their feedback."""
        with self._lock:
            ids = [r[0] for r in self._db.execute("SELECT trace_id FROM traces WHERE user_id=?", (user_id,)).fetchall()]
            self._db.executemany("DELETE FROM feedback WHERE trace_id=?", [(i,) for i in ids])
            self._db.executemany("DELETE FROM feedback_reviews WHERE trace_id=?", [(i,) for i in ids])
            self._db.execute("DELETE FROM traces WHERE user_id=?", (user_id,))
            self._db.commit()
        return len(ids)

    def add_feedback(self, trace_id: str, rating: int, comment: str | None) -> None:
        with self._lock:
            self._db.execute("INSERT INTO feedback VALUES (?,?,?,?)", (trace_id, rating, comment, time.time()))
            self._db.commit()

    def unreviewed(self, limit: int = 50, *, user_ids: builtins.list[str] | None = None) -> builtins.list[dict[str, Any]]:
        """Thumbs-down turns nobody has decided on yet, newest first."""
        only = f"AND t.user_id IN ({','.join('?' * len(user_ids))})" if user_ids is not None else ""
        with self._lock:
            rows = self._db.execute(
                "SELECT t.trace_id, t.body, MAX(f.comment), MAX(f.created_at) FROM feedback f JOIN traces t ON t.trace_id=f.trace_id "
                f"WHERE f.rating < 0 AND f.trace_id NOT IN (SELECT trace_id FROM feedback_reviews) {only} "
                "GROUP BY t.trace_id ORDER BY MAX(f.created_at) DESC LIMIT ?", (*(user_ids or []), limit)).fetchall()
        return [{"trace_id": r[0], "body": json.loads(r[1]), "comment": r[2]} for r in rows]

    def decide_feedback(self, trace_id: str, decision: str, eval_case: dict[str, Any] | None) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO feedback_reviews VALUES (?,?,?,?)",
                             (trace_id, decision, json.dumps(eval_case) if eval_case else None, time.time()))
            self._db.commit()

    def eval_cases(self) -> builtins.list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT eval_case FROM feedback_reviews WHERE decision='approved' ORDER BY decided_at").fetchall()
        return [json.loads(r[0]) for r in rows]


# Bridge the synchronous local stores and the asynchronous Postgres stores.
trace_call = store_call


class AsyncPostgresTraceStore:
    """Postgres trace access through a process-owned asynchronous pool."""

    def __init__(self, pool: Any, *, queue_size: int = 1000, batch_size: int = 50) -> None:
        self.pool = pool
        self.exporter: Any | None = None
        self._queue: asyncio.Queue[Trace] = asyncio.Queue(maxsize=queue_size)
        self._batch_size = batch_size
        self._writer_task: asyncio.Task[None] | None = None
        self.dropped = 0

    async def _write(self, batch: Sequence[Trace]) -> None:
        # One writer serves every client, so each trace is written in the scope it was made in.
        for org in dict.fromkeys(trace.org for trace in batch):
            with org_scope(org):
                await self._write_one_org([trace for trace in batch if trace.org == org])

    async def _write_one_org(self, batch: Sequence[Trace]) -> None:
        async with self.pool.connection() as conn:
            for trace in batch:
                body = trace.to_dict()
                await conn.execute(
                    """INSERT INTO traces (trace_id, thread_id, user_id, query, started_at, intent, latency_ms, cost_usd, grounded, body)
                       VALUES (%s,%s,%s,%s,to_timestamp(%s),%s,%s,%s,%s,%s::jsonb)
                       ON CONFLICT (trace_id) DO UPDATE SET body=EXCLUDED.body, latency_ms=EXCLUDED.latency_ms,
                       cost_usd=EXCLUDED.cost_usd, grounded=EXCLUDED.grounded""",
                    (trace.trace_id, trace.thread_id, trace.user_id, trace.query, trace.started_at, trace.meta.get("intent"),
                     body["totals"]["latency_ms"], body["totals"]["cost_usd"], bool(trace.meta.get("grounded")), json.dumps(body, default=str)),
                )

    async def _write_loop(self) -> None:
        while True:
            first = await self._queue.get()
            batch = [first]
            while len(batch) < self._batch_size:
                try:
                    batch.append(self._queue.get_nowait())
                except asyncio.QueueEmpty:
                    break
            try:
                await self._write(batch)
            except Exception:  # counted: a lost trace must not stop the writer
                from ..obs.metrics import TRACE_QUEUE_ERRORS
                TRACE_QUEUE_ERRORS.inc()
            finally:
                for _ in batch:
                    self._queue.task_done()

    async def flush(self) -> None:
        await self._queue.join()

    async def close(self) -> None:
        await self.flush()
        if self._writer_task:
            self._writer_task.cancel()
            try:
                await self._writer_task
            except asyncio.CancelledError:
                return
            self._writer_task = None

    async def save(self, trace: Trace) -> None:
        if self.exporter is not None:
            self.exporter.submit(trace.to_dict())
        trace.org = current_org()
        if self._writer_task is None:
            self._writer_task = asyncio.create_task(self._write_loop())
        try:
            self._queue.put_nowait(trace)
        except asyncio.QueueFull:
            self._queue.get_nowait()
            self._queue.task_done()
            self.dropped += 1
            from ..obs.metrics import TRACE_QUEUE_DROPPED
            TRACE_QUEUE_DROPPED.inc()
            self._queue.put_nowait(trace)

    cursor = staticmethod(TraceStore.cursor)

    async def list(self, limit: int = 50, *, before: str | None = None, user_id: str | None = None) -> builtins.list[dict[str, Any]]:
        await self.flush()
        cursor = _decode_cursor(before) if before else None
        clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            clauses.append("user_id = %s")
            params.append(user_id)
        if cursor:
            clauses.append("(started_at, trace_id) < (to_timestamp(%s), %s)")
            params.extend(cursor)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        async with self.pool.connection() as conn:
            cur = await conn.execute(f"""SELECT trace_id, thread_id, user_id, query, EXTRACT(EPOCH FROM started_at) AS started_at,
                         intent, latency_ms, cost_usd, grounded FROM traces{where} ORDER BY started_at DESC, trace_id DESC LIMIT %s""", (*params, limit))
            rows = await cur.fetchall()
        keys = ["trace_id", "thread_id", "user_id", "query", "started_at", "intent", "latency_ms", "cost_usd", "grounded"]
        return [dict(zip(keys, row, strict=False)) for row in rows]

    async def get(self, trace_id: str) -> dict[str, Any] | None:
        await self.flush()  # read your own queued writes
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT body FROM traces WHERE trace_id=%s", (trace_id,))
            row = await cur.fetchone()
            return row[0] if row else None

    async def owner(self, trace_id: str) -> str | None:
        await self.flush()  # read your own queued writes
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT user_id FROM traces WHERE trace_id=%s", (trace_id,))
            row = await cur.fetchone()
            return row[0] if row else None

    async def threads_of(self, user_id: str) -> builtins.list[str]:
        await self.flush()  # read your own queued writes
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT DISTINCT thread_id FROM traces WHERE user_id=%s", (user_id,))
            return [row[0] for row in await cur.fetchall()]

    async def delete_user(self, user_id: str) -> int:
        await self.flush()  # a queued trace written after the delete would survive erasure
        async with self.pool.connection() as conn:
            cur = await conn.execute("DELETE FROM traces WHERE user_id=%s", (user_id,))
            return cur.rowcount

    async def add_feedback(self, trace_id: str, rating: int, comment: str | None) -> None:
        await self.flush()  # read your own queued writes
        async with self.pool.connection() as conn:
            await conn.execute("INSERT INTO feedback (trace_id, rating, comment) VALUES (%s,%s,%s)", (trace_id, rating, comment))

    async def unreviewed(self, limit: int = 50, *, user_ids: builtins.list[str] | None = None) -> builtins.list[dict[str, Any]]:
        await self.flush()
        only, params = ("AND t.user_id = ANY(%s)", [user_ids]) if user_ids is not None else ("", [])
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT t.trace_id, t.body, MAX(f.comment) FROM feedback f JOIN traces t ON t.trace_id=f.trace_id "
                f"WHERE f.rating < 0 AND f.trace_id NOT IN (SELECT trace_id FROM feedback_reviews) {only} "
                "GROUP BY t.trace_id, t.body ORDER BY MAX(f.created_at) DESC LIMIT %s", (*params, limit))
            return [{"trace_id": r[0], "body": r[1], "comment": r[2]} for r in await cur.fetchall()]

    async def decide_feedback(self, trace_id: str, decision: str, eval_case: dict[str, Any] | None) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """INSERT INTO feedback_reviews (trace_id, decision, eval_case) VALUES (%s,%s,%s::jsonb)
                   ON CONFLICT (trace_id) DO UPDATE SET decision=EXCLUDED.decision, eval_case=EXCLUDED.eval_case, decided_at=now()""",
                (trace_id, decision, json.dumps(eval_case) if eval_case else None))

    async def eval_cases(self) -> builtins.list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT eval_case FROM feedback_reviews WHERE decision='approved' ORDER BY decided_at")
            return [r[0] for r in await cur.fetchall()]
