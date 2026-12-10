"""Real Postgres job intake and leasing across independent connections."""

import os
import uuid

import pytest

from sahay.channels.whatsapp import Inbound

PG = os.environ.get("SAHAY_TEST_PG_URL")


@pytest.mark.skipif(not PG, reason="set SAHAY_TEST_PG_URL for integration test")
async def test_inbound_jobs_dedupe_retry_and_fencing():
    from psycopg_pool import AsyncConnectionPool

    from sahay.channels.inbound_jobs import AsyncInboundJobs
    from sahay.channels.outbox import apply_postgres_migrations

    apply_postgres_migrations(PG)
    pool = AsyncConnectionPool(PG, open=False)
    await pool.open(wait=True)
    first, second = AsyncInboundJobs(pool), AsyncInboundJobs(pool)
    msg_id = f"test-{uuid.uuid4().hex}"
    try:
        message = Inbound(msg_id, "919800000001", "Where is my order?")
        assert await first.enqueue([message, message]) == 1
        claimed = await second.claim("worker-a")
        assert claimed and claimed["msg_id"] == msg_id
        assert not await first.finish(msg_id, "worker-b")
        assert await second.fail(msg_id, "worker-a", "transient", claimed["attempts"])
        # Make the retry due without waiting on a wall clock.
        async with pool.connection() as conn:
            await conn.execute("UPDATE whatsapp_inbound_jobs SET available_at=now() WHERE msg_id=%s", (msg_id,))
        retry = await first.claim("worker-b")
        assert retry and retry["msg_id"] == msg_id
        assert await first.finish(msg_id, "worker-b")
        assert await first.enqueue([message]) == 0
    finally:
        async with pool.connection() as conn:
            await conn.execute("DELETE FROM whatsapp_inbound_jobs WHERE msg_id=%s", (msg_id,))
        await pool.close()
