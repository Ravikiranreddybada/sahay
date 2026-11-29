import asyncio
from contextlib import asynccontextmanager

import pytest

from sahay.obs.tracing import Trace


@pytest.mark.asyncio
async def test_p0d2_trace_write_does_not_block_event_loop():
    from sahay.obs.tracing import AsyncPostgresTraceStore

    started, release = asyncio.Event(), asyncio.Event()

    class SlowConnection:
        async def execute(self, sql, params):
            started.set()
            await release.wait()

    class Pool:
        @asynccontextmanager
        async def connection(self):
            yield SlowConnection()

    trace = Trace(trace_id='id', thread_id='thread', user_id='user', query='redacted')
    store = AsyncPostgresTraceStore(Pool())
    writing = asyncio.create_task(store.save(trace))
    await writing
    await started.wait()
    assert writing.done()
    release.set()
    await store.close()


@pytest.mark.asyncio
async def test_p0d2_postgres_trace_roundtrip():
    import os
    import uuid
    from pathlib import Path

    from sahay.config import Settings
    from sahay.obs.tracing import AsyncPostgresTraceStore
    from sahay.store.pool import create_pool

    url = os.getenv('SAHAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('SAHAY_TEST_DATABASE_URL not set; nonblocking test runs without Postgres')
    pool = create_pool(Settings(database_url=url))
    await pool.open(wait=True)
    trace_id = uuid.uuid4().hex
    user_id = 'test-' + uuid.uuid4().hex
    try:
        async with pool.connection() as conn:
            migration = Path(__file__).parents[1] / 'migrations' / '002_observability_handoffs.sql'
            await conn.execute(migration.read_text())
        store = AsyncPostgresTraceStore(pool)
        trace = Trace(trace_id=trace_id, thread_id='thread', user_id=user_id, query='redacted')
        await store.save(trace)
        assert (await store.get(trace_id))['trace_id'] == trace_id
        assert await store.owner(trace_id) == user_id
        assert await store.threads_of(user_id) == ['thread']
        assert any(row['trace_id'] == trace_id for row in await store.list())
        await store.add_feedback(trace_id, 1, 'ok')
        assert await store.delete_user(user_id) == 1
        assert await store.get(trace_id) is None
    finally:
        async with pool.connection() as conn:
            await conn.execute('DELETE FROM traces WHERE trace_id=%s', (trace_id,))
        await pool.close()
