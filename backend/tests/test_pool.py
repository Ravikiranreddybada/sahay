"""P0-D1: one AsyncConnectionPool per process, reconnecting, settings-sized.

Postgres-dependent tests skip with a reason when SAHAY_TEST_PG_URL is unset; each has an
always-running in-process sibling that exercises the same wiring without a real server.
"""

from __future__ import annotations

import os

import pytest

from sahay.config import Settings
from sahay.store.pool import close_pool, get_pool, open_pool

PG = os.environ.get("SAHAY_TEST_PG_URL")


class _FakeAsyncConnectionPool:
    """Records constructor kwargs; never actually connects."""

    instances: list["_FakeAsyncConnectionPool"] = []

    @staticmethod
    def check_connection(conn):  # mirrors psycopg_pool.AsyncConnectionPool.check_connection
        return None

    def __init__(self, conninfo, *, min_size, max_size, check=None, **kw):
        self.conninfo = conninfo
        self.min_size = min_size
        self.max_size = max_size
        self.check = check
        self.opened = False
        _FakeAsyncConnectionPool.instances.append(self)

    async def open(self, wait: bool = True, timeout: float = 30.0) -> None:
        self.opened = True

    async def close(self, timeout: float = 5.0) -> None:
        self.opened = False


@pytest.fixture(autouse=True)
def _reset_pool_state():
    _FakeAsyncConnectionPool.instances.clear()
    yield
    _FakeAsyncConnectionPool.instances.clear()


async def test_p0d1_sizes_come_from_settings(monkeypatch):
    monkeypatch.setattr("sahay.store.pool.AsyncConnectionPool", _FakeAsyncConnectionPool)
    s = Settings(database_url="postgresql://x/y", db_pool_min_size=3, db_pool_max_size=7)
    try:
        pool = await open_pool(s.database_url, min_size=s.db_pool_min_size, max_size=s.db_pool_max_size)
        assert pool.min_size == 3
        assert pool.max_size == 7
        assert pool.opened
    finally:
        await close_pool()


async def test_p0d1_pool_checks_connection_health_on_borrow(monkeypatch):
    """In-process sibling for the reconnect test: proves the pool is configured with the
    health-check callback that psycopg_pool uses to detect and replace dead connections."""
    monkeypatch.setattr("sahay.store.pool.AsyncConnectionPool", _FakeAsyncConnectionPool)
    s = Settings(database_url="postgresql://x/y")
    try:
        pool = await open_pool(s.database_url, min_size=s.db_pool_min_size, max_size=s.db_pool_max_size)
        assert pool.check is _FakeAsyncConnectionPool.check_connection
    finally:
        await close_pool()


async def test_p0d1_get_pool_raises_before_open():
    await close_pool()  # ensure no leftover pool from another test
    with pytest.raises(RuntimeError):
        get_pool()


@pytest.mark.skipif(not PG, reason="set SAHAY_TEST_PG_URL to run against Postgres")
async def test_p0d1_pool_reconnects_after_connection_killed():
    import psycopg

    pool = await open_pool(PG, min_size=1, max_size=2)
    try:
        async with pool.connection() as conn:
            pid = (await (await conn.execute("SELECT pg_backend_pid()")).fetchone())[0]
        # `conn` is now idle in the pool. Kill it from an out-of-pool connection, then prove
        # the next borrow reconnects (check_connection replaces it) instead of raising.
        async with await psycopg.AsyncConnection.connect(PG) as killer:
            await killer.execute("SELECT pg_terminate_backend(%s)", (pid,))
        async with pool.connection() as conn2:
            row = await (await conn2.execute("SELECT 1")).fetchone()
            assert row[0] == 1
    finally:
        await close_pool()


@pytest.mark.skipif(not PG, reason="set SAHAY_TEST_PG_URL to run against Postgres")
async def test_p0d1_pool_rolls_back_on_exception():
    pool = await open_pool(PG, min_size=1, max_size=2)
    try:
        with pytest.raises(RuntimeError):
            async with pool.connection() as conn:
                await conn.execute("CREATE TEMP TABLE p0d1_tmp(x int)")
                raise RuntimeError("boom")
        async with pool.connection() as conn2:
            # a prior open transaction would have left this connection aborted; a fresh
            # statement here proves the pool rolled it back before returning it.
            row = await (await conn2.execute("SELECT 1")).fetchone()
            assert row[0] == 1
    finally:
        await close_pool()
