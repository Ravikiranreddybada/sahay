import asyncio
from contextlib import asynccontextmanager

import pytest


@pytest.mark.asyncio
async def test_p0d3_handoff_write_does_not_block_event_loop():
    from sahay.store.handoff import AsyncPostgresHandoffQueue

    class SlowConnection:
        async def execute(self, sql, params):
            await asyncio.sleep(0.05)

    class Pool:
        @asynccontextmanager
        async def connection(self):
            yield SlowConnection()

    queue = AsyncPostgresHandoffQueue(Pool())
    task = asyncio.create_task(queue.create(thread_id='thread', user_id='user', priority='P2', reason='test', packet={}))
    await asyncio.sleep(0.01)
    assert not task.done()
    assert (await task).startswith('HND-')
