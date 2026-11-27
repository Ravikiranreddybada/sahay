"""Real Postgres job intake and leasing across independent connections."""

import os
import uuid

import pytest

from sahay.channels.whatsapp import Inbound

PG = os.environ.get("SAHAY_TEST_PG_URL")


@pytest.mark.skipif(not PG, reason="set SAHAY_TEST_PG_URL for integration test")
def test_inbound_jobs_dedupe_retry_and_fencing():
    from sahay.channels.inbound_jobs import InboundJobs
    from sahay.channels.outbox import apply_postgres_migrations

    apply_postgres_migrations(PG)
    first, second = InboundJobs(PG), InboundJobs(PG)
    msg_id = f"test-{uuid.uuid4().hex}"
    try:
        message = Inbound(msg_id, "919800000001", "Where is my order?")
        assert first.enqueue([message, message]) == 1
        claimed = second.claim("worker-a")
        assert claimed and claimed["msg_id"] == msg_id
        assert not first.finish(msg_id, "worker-b")
        assert second.fail(msg_id, "worker-a", "transient", claimed["attempts"])
        # Make the retry due without waiting on a wall clock.
        with second.db.transaction(), second.db.cursor() as cur:
            cur.execute("UPDATE whatsapp_inbound_jobs SET available_at=now() WHERE msg_id=%s", (msg_id,))
        retry = first.claim("worker-b")
        assert retry and retry["msg_id"] == msg_id
        assert first.finish(msg_id, "worker-b")
        assert first.enqueue([message]) == 0
    finally:
        with first.db.transaction(), first.db.cursor() as cur:
            cur.execute("DELETE FROM whatsapp_inbound_jobs WHERE msg_id=%s", (msg_id,))
        first.close()
        second.close()
