"""Shared async database connection pool for one application process."""

from __future__ import annotations

import select
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from weakref import WeakKeyDictionary

from psycopg_pool import AsyncConnectionPool

from ..config import Settings
from .tenant import current_org

# A hosted database can be 60 ms away, so every avoidable round trip is time a person waits.
RECHECK_AFTER_S = 30.0
_checked_at: WeakKeyDictionary[Any, float] = WeakKeyDictionary()


def _server_spoke(conn: Any) -> bool:
    """True when an idle connection has unread bytes: the server closed it or sent a notice."""
    poller = select.poll()
    poller.register(conn.fileno(), select.POLLIN)
    return bool(poller.poll(0))


async def check_if_stale(conn: Any) -> None:
    """Ask the server only when the connection looks closed or has not been checked for a while."""
    now = time.monotonic()
    if now - _checked_at.get(conn, float("-inf")) < RECHECK_AFTER_S and not _server_spoke(conn):
        return
    await AsyncConnectionPool.check_connection(conn)
    _checked_at[conn] = now


class ScopedPool(AsyncConnectionPool):
    """Names the current organisation at the start of each transaction, in that same transaction.

    ``set_config(..., true)`` ends with the transaction, so a pooled connection never carries one
    client's scope into the next request. Without a scope nothing is sent: a locked table then
    shows no rows, and the demo pays no extra round trip.
    """

    @asynccontextmanager
    async def connection(self, timeout: float | None = None) -> AsyncIterator[Any]:
        async with super().connection(timeout) as conn:
            if org := current_org():
                await conn.execute("SELECT set_config('app.org', %s, true)", (org,))
            yield conn


@asynccontextmanager
async def statement_connection(pool: Any) -> AsyncIterator[Any]:
    """A pooled connection for ONE statement, which commits by itself: no BEGIN/COMMIT round trips.

    Use ``pool.connection()`` when two statements must succeed or fail together.
    """
    async with pool.connection() as conn:
        if current_org():  # the scope lives in this transaction, so the statement must join it
            yield conn
            return
        await conn.set_autocommit(True)
        try:
            yield conn
        finally:
            if not conn.closed:
                await conn.set_autocommit(False)


def create_pool(settings: Settings) -> AsyncConnectionPool:
    """Allocate at most max_connections / expected replicas connections per process."""
    if not settings.database_url:
        raise ValueError("database_url is required for the Postgres pool")
    if settings.db_max_connections < 1 or settings.db_expected_replicas < 1:
        raise ValueError("database connection budget and replica count must be positive")
    max_size = settings.db_max_connections // settings.db_expected_replicas
    if max_size < 1 or not 0 <= settings.db_pool_min_size <= max_size:
        raise ValueError("invalid database pool sizing")
    return ScopedPool(
        conninfo=settings.database_url,
        min_size=settings.db_pool_min_size,
        max_size=max_size,
        check=check_if_stale,
        open=False,
    )
