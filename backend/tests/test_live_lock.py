"""The database itself keeps clients apart. PostgreSQL only: set SAHAY_TEST_PG_URL (a role that may create databases)."""

import argparse
import asyncio
import os
import tempfile
import uuid
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi.testclient import TestClient

from sahay.config import Settings, get_settings
from sahay.store import lock
from sahay.store.migrate import apply_migrations
from sahay.store.pool import create_pool
from sahay.store.sql import PostgresSql
from sahay.store.tenant import org_scope
from sahay.tenancy import create_org
from tests.test_client_records import hospital as hospital  # noqa: F401 - fixture

PG = os.environ.get("SAHAY_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG, reason="set SAHAY_TEST_PG_URL to run against Postgres")


@pytest.fixture(scope="module")
def database():
    """A new database owned by an ordinary role: the role of the test server ignores every policy."""
    import psycopg

    name, role = f"lock_{uuid.uuid4().hex[:8]}", f"app_{uuid.uuid4().hex[:8]}"
    parts = urlsplit(PG)
    with psycopg.connect(PG, autocommit=True) as admin:
        admin.execute(f"CREATE ROLE {role} LOGIN PASSWORD 'app' NOSUPERUSER NOBYPASSRLS")
        admin.execute(f"CREATE DATABASE {name} OWNER {role}")
    with psycopg.connect(urlunsplit(parts._replace(path=f"/{name}")), autocommit=True) as admin:
        admin.execute("CREATE EXTENSION IF NOT EXISTS vector")
    url = urlunsplit(parts._replace(netloc=f"{role}:app@{parts.hostname}:{parts.port}", path=f"/{name}"))
    apply_migrations(url)
    yield url
    with psycopg.connect(PG, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE {name} WITH (FORCE)")
        admin.execute(f"DROP ROLE {role}")


@pytest.fixture(scope="module")
def locked(database):
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from sahay.store.checkpoint import setup_checkpointer

    async def run():
        async with AsyncPostgresSaver.from_conn_string(database) as saver:
            await setup_checkpointer(database, saver)
        first = await lock.apply_lock(database)
        assert await lock.apply_lock(database) == []  # safe to repeat
        return first

    assert "org_connections" in asyncio.run(run())
    return database


def with_sql(url, work):
    async def run():
        pool = create_pool(Settings(database_url=url))
        await pool.open(wait=True)
        try:
            return await work(PostgresSql(pool), pool)
        finally:
            await pool.close()

    return asyncio.run(run())


REFILL = "INSERT INTO refill_requests (request_id, user_id, medicine, status, created_at) VALUES (?,?,'Dolo 650','waiting','2026-01-01')"


def test_a_query_that_forgets_the_organisation_returns_nothing(locked):
    async def work(sql, _pool):
        for org in ("c-aaa", "c-bbb"):
            with org_scope(org):
                await sql.execute("domain", REFILL, (f"R-{org}", "same-user"))
        seen = {}
        for scope in ("c-aaa", "c-bbb", None, "*"):
            with org_scope(scope):
                seen[scope] = {r["request_id"] for r in await sql.fetch("domain", "SELECT request_id FROM refill_requests")}
        return seen

    seen = with_sql(locked, work)
    assert seen == {"c-aaa": {"R-c-aaa"}, "c-bbb": {"R-c-bbb"}, None: set(), "*": {"R-c-aaa", "R-c-bbb"}}


def test_one_client_cannot_change_move_or_write_rows_of_another(locked):
    import psycopg

    async def work(sql, _pool):
        with org_scope("c-one"):
            await sql.execute("domain", REFILL, ("R-one", "u"))
        with org_scope("c-two"):
            assert await sql.execute("domain", "UPDATE refill_requests SET status='x' WHERE request_id='R-one'") == 0
            assert await sql.execute("domain", "DELETE FROM refill_requests WHERE request_id='R-one'") == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                await sql.execute("domain", REFILL.replace("(request_id,", "(org_id, request_id,").replace("VALUES (", "VALUES ('c-one',"),
                                  ("R-two", "u"))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            await sql.execute("domain", REFILL, ("R-nobody", "u"))  # no organisation, no write

    with_sql(locked, work)


def test_the_scope_does_not_stay_on_a_pooled_connection(locked):
    async def work(_sql, pool):
        with org_scope("c-stay"):
            async with pool.connection() as conn:
                await conn.execute("SELECT 1")
        async with pool.connection() as conn:
            return (await (await conn.execute("SELECT current_setting('app.org', true)")).fetchone())[0]

    assert with_sql(locked, work) in (None, "")


def test_start_is_refused_with_a_powerful_role_or_an_unlocked_table(locked):
    async def bad_role():
        pool = create_pool(Settings(database_url=PG))
        await pool.open(wait=True)
        try:
            await lock.verify(pool)
        finally:
            await pool.close()

    with pytest.raises(RuntimeError, match="ignores row-level security"):
        asyncio.run(bad_role())

    async def new_table(_sql, pool):
        await lock.verify(pool)
        async with pool.connection() as conn:
            await conn.execute("CREATE TABLE later_feature (id TEXT)")
        try:
            with pytest.raises(RuntimeError, match="later_feature"):
                await lock.verify(pool)
        finally:
            async with pool.connection() as conn:
                await conn.execute("DROP TABLE later_feature")

    with_sql(locked, new_table)


@pytest.fixture(scope="module")
def app_client(locked):
    mp = pytest.MonkeyPatch()
    for key, value in {"SAHAY_DATA_DIR": tempfile.mkdtemp(prefix="sahay-lock-"), "SAHAY_REMINDER_INTERVAL_S": "0", "SAHAY_PLATFORM_LIVE": "true",
                       "SAHAY_DATABASE_URL": locked, "SAHAY_REDIS_URL": "", "SAHAY_RATE_LIMIT_PER_MIN": "1000",
                       "SAHAY_IP_RATE_LIMIT_PER_MIN": "1000"}.items():
        mp.setenv(key, value)
    get_settings.cache_clear()
    from sahay.main import app

    with TestClient(app) as c:
        yield c
    mp.undo()
    get_settings.cache_clear()


def test_the_whole_api_works_on_a_locked_database(app_client):
    from tests.test_live_people import add, sign_in

    c = app_client

    def create(name, owner):
        async def work(sql, pool):
            return await create_org.create(sql, argparse.Namespace(name=name, kind="clinic", city="Pune", owner_email=owner, owner_name="Own Er"), 3600)
        return with_sql(get_settings().database_url, work)

    owners = {}
    for name in ("alpha", "beta"):
        org_id, token = create(f"{name} clinic", f"o@{name}.test")
        owners[name] = sign_in(c, f"o@{name}.test")
        assert c.post("/v1/join", headers=owners[name], json={"token": token}).status_code == 200
    add(c, owners["alpha"], "s@alpha.test", "staff")
    assert len(c.get("/v1/org/people", headers=owners["alpha"]).json()["people"]) == 2
    assert len(c.get("/v1/org/people", headers=owners["beta"]).json()["people"]) == 1
    assert c.post("/v1/org/settings", headers=owners["alpha"], json={"greeting": "Hello Alpha"}).status_code == 200
    assert c.get("/v1/org", headers=owners["beta"]).json()["greeting"] != "Hello Alpha"
    assert c.get("/v1/org/queue", headers=owners["beta"]).json() == {"refills": [], "care_requests": []}


def test_documents_and_chat_work_on_a_locked_database(app_client):
    """The whole path with the real saved state: PostgreSQL search, a chat turn, its checkpoint and the next turn."""
    from tests.test_client_documents import check_documents

    check_documents(app_client, "pg")


def test_hospital_records_work_on_a_locked_database(app_client, hospital):  # noqa: F811
    """The tools run in other threads and tasks; each one must still know its organisation."""
    from tests.test_client_records import check_records

    check_records(app_client, "Locked Hospital")
