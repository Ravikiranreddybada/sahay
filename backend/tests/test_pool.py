import os

import pytest

from sahay.config import Settings


def test_p0d1_sizes_come_from_settings():
    from sahay.store.pool import create_pool

    settings = Settings(database_url='postgresql://localhost/sahay', db_max_connections=80,
                        db_expected_replicas=4, db_pool_min_size=2)
    pool = create_pool(settings)
    assert pool.min_size == 2
    assert pool.max_size == 20


@pytest.mark.asyncio
async def test_p0d1_pool_rolls_back_on_exception():
    from sahay.store.pool import create_pool

    url = os.getenv('SAHAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('SAHAY_TEST_DATABASE_URL not set; sizing test runs without Postgres')
    import uuid

    table = "pool_test_" + uuid.uuid4().hex
    pool = create_pool(Settings(database_url=url, db_max_connections=1, db_expected_replicas=1))
    await pool.open(wait=True)
    try:
        async with pool.connection() as conn:
            await conn.execute(f'CREATE TABLE {table} (value integer)')
        with pytest.raises(ValueError):
            async with pool.connection() as conn:
                await conn.execute(f'INSERT INTO {table} VALUES (1)')
                raise ValueError('rollback')
        async with pool.connection() as conn:
            assert (await (await conn.execute(f'SELECT count(*) FROM {table}')).fetchone())[0] == 0
            await conn.execute(f'DROP TABLE {table}')
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_p0d1_pool_reconnects_after_connection_killed():
    from sahay.store.pool import create_pool

    url = os.getenv('SAHAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('SAHAY_TEST_DATABASE_URL not set; sizing test runs without Postgres')
    import psycopg

    pool = create_pool(Settings(database_url=url, db_max_connections=1, db_expected_replicas=1))
    await pool.open(wait=True)
    try:
        async with pool.connection() as conn:
            pid = (await (await conn.execute('SELECT pg_backend_pid()')).fetchone())[0]
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as killer:
            await killer.execute('SELECT pg_terminate_backend(%s)', (pid,))
        async with pool.connection() as conn:
            assert (await (await conn.execute('SELECT 1')).fetchone())[0] == 1
    finally:
        await pool.close()


def test_p0d1_connection_health_check_is_enabled():
    from psycopg_pool import AsyncConnectionPool

    from sahay.store.pool import create_pool

    pool = create_pool(Settings(database_url='postgresql://localhost/sahay'))
    assert pool._check is AsyncConnectionPool.check_connection
    assert pool.closed


def test_p0d1_pool_rejects_invalid_connection_budgets():
    from sahay.store.pool import create_pool

    for max_connections, replicas, minimum in [(1, 2, 0), (10, 0, 1), (4, 2, 3)]:
        with pytest.raises(ValueError):
            create_pool(Settings(database_url='postgresql://localhost/sahay',
                                 db_max_connections=max_connections,
                                 db_expected_replicas=replicas, db_pool_min_size=minimum))


@pytest.mark.asyncio
async def test_p0d1_pool_closed_if_agent_initialization_fails(tmp_path, monkeypatch):
    from sahay import factory
    from sahay.store import pool as pool_module

    class Pool:
        closed = False

        async def open(self):
            self.closed = False

        async def close(self):
            self.closed = True

    pool = Pool()
    monkeypatch.setattr(pool_module, 'create_pool', lambda settings: pool)

    def fail_store(url):
        raise RuntimeError('initialization failed')

    monkeypatch.setattr(factory, 'PostgresDomainStore', fail_store)
    settings = Settings(env='dev', database_url='postgresql://localhost/sahay')
    with pytest.raises(RuntimeError, match='initialization failed'):
        async with factory.build_agent(settings, data_dir=tmp_path):
            pytest.fail('agent should not start')
    assert pool.closed
