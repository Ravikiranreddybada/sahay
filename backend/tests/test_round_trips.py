"""Work that must not multiply round trips to a distant database or model provider."""

from __future__ import annotations

import os

import pytest

from sahay.reliability.bulkhead import RetryBudget
from sahay.reliability.degradation import DegradationController
from sahay.store import pool as pool_module

DATABASE_URL = os.getenv("SAHAY_TEST_DATABASE_URL")
needs_postgres = pytest.mark.skipif(not DATABASE_URL, reason="SAHAY_TEST_DATABASE_URL is not configured")


def test_first_calls_after_a_restart_can_retry():
    budget = RetryBudget(window=100, retry_fraction=0.1, min_retries=2)
    budget.record_request()
    for _ in range(2):
        assert budget.allow_retry()
        budget.record_retry()
    assert not budget.allow_retry()


async def test_degradation_level_is_read_once_per_refresh():
    class Redis:
        reads = 0

        async def get(self, key):
            Redis.reads += 1
            return b"2"

    controller = DegradationController(Redis())
    assert [await controller.get_level() for _ in range(5)] == [2] * 5
    assert Redis.reads == 1


async def test_a_recently_checked_quiet_connection_is_not_checked_again(monkeypatch):
    checks = []

    class Conn:
        pass

    async def full_check(conn):
        checks.append(conn)

    spoke = False
    monkeypatch.setattr(pool_module.AsyncConnectionPool, "check_connection", full_check)
    monkeypatch.setattr(pool_module, "_server_spoke", lambda conn: spoke)
    conn = Conn()
    await pool_module.check_if_stale(conn)
    await pool_module.check_if_stale(conn)
    assert len(checks) == 1
    spoke = True  # the server closed the connection
    await pool_module.check_if_stale(conn)
    assert len(checks) == 2


@pytest.fixture
async def sql():
    from sahay.config import Settings
    from sahay.store.sql import PostgresSql

    pool = pool_module.create_pool(Settings(database_url=DATABASE_URL, db_max_connections=1, db_expected_replicas=1))
    await pool.open(wait=True)
    backend = PostgresSql(pool)
    await backend.execute("domain", "CREATE TABLE IF NOT EXISTS round_trip_test (id int PRIMARY KEY, n int)")
    try:
        yield backend
    finally:
        await backend.execute("domain", "DROP TABLE round_trip_test")
        await pool.close()


@needs_postgres
async def test_single_statements_commit_and_an_error_leaves_the_connection_usable(sql):
    assert await sql.execute("domain", "INSERT INTO round_trip_test VALUES (?,?)", (1, 1)) == 1
    with pytest.raises(Exception, match="duplicate key"):
        await sql.execute("domain", "INSERT INTO round_trip_test VALUES (?,?)", (1, 1))
    assert await sql.fetch("domain", "SELECT n FROM round_trip_test") == [{"n": 1}]


@needs_postgres
async def test_a_pipelined_transaction_counts_rows_and_rolls_back_as_one(sql):
    insert = "INSERT INTO round_trip_test VALUES (?,?)"
    counts = await sql.transaction("domain", [(insert, (1, 1)), (insert, (2, 1)), ("UPDATE round_trip_test SET n=? WHERE n=?", (5, 1))])
    assert counts == [1, 1, 2]
    with pytest.raises(Exception, match="duplicate key"):
        await sql.transaction("domain", [(insert, (3, 1)), (insert, (1, 1))])
    assert len(await sql.fetch("domain", "SELECT id FROM round_trip_test")) == 2
