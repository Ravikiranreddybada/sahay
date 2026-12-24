"""The database itself keeps clients apart. PostgreSQL only: set SAHAY_TEST_PG_URL (a role that may create databases)."""

import argparse
import asyncio
import os
import shutil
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


def test_the_usage_page_counts_only_its_own_client(app_client, hospital):  # noqa: F811
    from tests.test_client_connections import say
    from tests.test_client_records import linked

    _, one, patient, _ = linked(app_client, "Usage Hospital")
    _, two, _, _ = linked(app_client, "Quietuse Hospital")
    say(app_client, patient, "What medicines am I taking?")
    used, none = (app_client.get("/v1/org/usage", headers=h).json() for h in (one, two))
    assert used["total"]["turns"] == 1 and none["total"]["turns"] == 0
    assert used["limits"]["turns_per_min"] == 120 and "Plavix" not in str(used)
    assert app_client.get("/v1/org/usage", headers=patient).status_code == 403


def _everything(url, org_id, words):
    """Each table that still has a row of this client, or any row that holds one of the words."""
    import psycopg

    found = set()
    with psycopg.connect(url) as conn:
        names = [n for (n,) in conn.execute("SELECT relname FROM pg_class WHERE relkind='r' AND relnamespace=current_schema()::regnamespace")]
        for name in names:
            for (row,) in conn.execute(f'SELECT t::text FROM "{name}" t').fetchall():
                if any(word in row for word in (org_id, *words)):
                    found.add(name)
    return found


def _wait_for(ready, seconds=10):
    import time

    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.1)


def _admin(url):
    admin = urlsplit(PG)
    return urlunsplit(urlsplit(url)._replace(netloc=admin.netloc))


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="needs the PostgreSQL command line tools")
def test_a_backup_can_be_restored_and_a_client_can_be_deleted_completely(app_client, locked, hospital):  # noqa: F811
    """One proof for both: back up, delete one client, and see its rows only in the restored copy."""
    import subprocess

    import psycopg

    from sahay.connections.vault import Vault
    from sahay.store.restore_check import differences
    from sahay.tenancy import remove_org
    from tests.test_client_connections import say
    from tests.test_client_records import linked
    from tests.test_live_people import sign_in

    c, admin = app_client, _admin(locked)
    org_id, owner, patient, _ = linked(c, "Leaving Hospital")
    other, _, other_patient, _ = linked(c, "Staying Hospital", "MRN-2")
    for who, text in ((patient, "What medicines am I taking?"), (other_patient, "What medicines am I taking?")):
        assert say(c, who, text)["status"] == "answered"
    _wait_for(lambda: "traces" in _everything(admin, org_id, []))  # the trace writer runs behind the answer
    words = [sign_in_sub(sign_in(c, "o@leaving.test")), sign_in_sub(patient)]
    before = _everything(admin, org_id, words)
    assert {"live_orgs", "org_people", "org_patients", "org_connections", "checkpoints", "access_audit"} <= before, before

    copy = f"copy_{uuid.uuid4().hex[:8]}"
    role = urlsplit(locked).username
    with psycopg.connect(PG, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {copy} OWNER {role}")
    copy_admin, copy_app = (urlunsplit(urlsplit(u)._replace(path=f"/{copy}")) for u in (admin, locked))
    try:
        ordinary = subprocess.run(["pg_dump", "-Fc", "-f", os.devnull, locked], capture_output=True, text=True)
        assert ordinary.returncode != 0 and "row-level security" in ordinary.stderr  # the documented reason for a second role
        dump = subprocess.run(["pg_dump", admin], capture_output=True, check=True).stdout
        dump = dump.replace(b"SET transaction_timeout = 0;\n", b"")  # written by version 17 tools, unknown to a version 16 server
        restored = subprocess.run(["psql", "-q", "-v", "ON_ERROR_STOP=1", copy_admin], input=dump, capture_output=True)
        assert restored.returncode == 0, restored.stderr[-500:]
        assert asyncio.run(differences(admin, copy_admin, copy_app)) == []

        async def leave(_sql, pool):
            return await remove_org.remove(pool, org_id, settle_s=0.2)

        gone = with_sql(locked, leave)
        assert gone["live_orgs"] == 1 and gone["access_audit"] >= 1
        assert _everything(admin, org_id, words) == set()
        assert _everything(copy_admin, org_id, words) == before
        assert any("live_orgs" in d for d in asyncio.run(differences(admin, copy_admin, copy_app)))  # the check does see a difference
        with psycopg.connect(copy_admin) as conn:  # the key in the backup still opens, so the restored client works
            row = conn.execute("SELECT connection_id, secret FROM org_connections WHERE org_id=%s", (org_id,)).fetchone()
        assert "PRIVATE KEY" in Vault.from_settings(get_settings()).open(org_id, *row)
    finally:
        with psycopg.connect(PG, autocommit=True) as conn:
            conn.execute(f"DROP DATABASE {copy} WITH (FORCE)")
    assert c.get("/v1/org", headers=owner).status_code == 404
    assert say(c, other_patient, "What medicines am I taking?", "t9")["status"] == "answered" and _everything(admin, other, [])


def sign_in_sub(headers):
    import base64
    import json

    body = headers["Authorization"].split()[1].split(".")
    part = next(p for p in body if b'"sub"' in base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))["sub"]


def test_only_a_named_live_client_can_be_deleted(locked):
    from sahay.tenancy import remove_org

    settings = Settings(database_url=locked, platform_live=True)
    with pytest.raises(SystemExit, match="Nothing was deleted"):
        asyncio.run(remove_org.run(settings, "c-000000000000", "City Hospital"))
    with pytest.raises(ValueError, match="live client"):
        asyncio.run(remove_org.remove(None, "sunrise", settle_s=0))
