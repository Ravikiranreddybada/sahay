from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from sahay.obs.tracing import AsyncPostgresTraceStore, Trace, TraceStore, trace_call


@pytest.mark.asyncio
async def test_d9_turn_not_blocked_by_slow_trace_store() -> None:
    class Slow:
        def save(self, _trace):
            time.sleep(0.05)

    ticks = 0
    task = asyncio.create_task(trace_call(Slow().save, Trace("a", "t", "u", "q")))
    while not task.done():
        ticks += 1
        await asyncio.sleep(0.001)
    await task
    assert ticks >= 5


@pytest.mark.asyncio
async def test_d9_queue_full_drops_and_counts() -> None:
    entered, release = asyncio.Event(), asyncio.Event()

    class Connection:
        async def execute(self, *_args):
            entered.set()
            await release.wait()

    class Pool:
        class Context:
            async def __aenter__(self):
                return Connection()
            async def __aexit__(self, *_args):
                return None
        def connection(self):
            return self.Context()

    store = AsyncPostgresTraceStore(Pool(), queue_size=1)
    await store.save(Trace("one", "t", "u", "q"))
    await entered.wait()
    await store.save(Trace("two", "t", "u", "q"))
    await store.save(Trace("three", "t", "u", "q"))
    assert store.dropped == 1
    release.set()
    await store.close()


def test_d9_keyset_pagination_stable(tmp_path: Path) -> None:
    store = TraceStore(str(tmp_path / "trace.sqlite"))
    for i in range(5):
        trace = Trace(f"trace-{i}", "thread", "user", "redacted")
        trace.started_at = 10.0
        store.save(trace)
    first = store.list(limit=2)
    second = store.list(limit=2, before=store.cursor(first[-1]))
    assert {r["trace_id"] for r in first}.isdisjoint(r["trace_id"] for r in second)
    assert len(first) == len(second) == 2


def test_d9_filter_by_user(tmp_path: Path) -> None:
    store = TraceStore(str(tmp_path / "trace.sqlite"))
    store.save(Trace("one", "thread", "user-a", "redacted"))
    store.save(Trace("two", "thread", "user-b", "redacted"))
    assert [row["user_id"] for row in store.list(user_id="user-a")] == ["user-a"]
