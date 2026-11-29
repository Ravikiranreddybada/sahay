import asyncio
from contextlib import asynccontextmanager

import pytest

from sahay.channels.whatsapp import Inbound


@pytest.mark.asyncio
async def test_p0d4_inbound_enqueue_does_not_block_event_loop():
    from sahay.channels.inbound_jobs import AsyncInboundJobs

    class Cursor:
        rowcount = 1

    class SlowConnection:
        async def execute(self, sql, params):
            await asyncio.sleep(0.05)
            return Cursor()

    class Pool:
        @asynccontextmanager
        async def connection(self):
            yield SlowConnection()

    jobs = AsyncInboundJobs(Pool())
    task = asyncio.create_task(jobs.enqueue([Inbound('id', '919800000001', 'message')]))
    await asyncio.sleep(0.01)
    assert not task.done()
    assert await task == 1
