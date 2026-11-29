"""Process entrypoint for the durable WhatsApp outbox worker.

Example (run as a separate ECS/Kubernetes worker deployment):
``python -m sahay.channels.run_worker``.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import uuid

from ..config import get_settings
from ..factory import build_agent, build_channels
from .worker import OutboxWorker
from .whatsapp import Inbound


async def _renew_inbound(jobs, msg_id: str, owner: str) -> None:
    while True:
        await asyncio.sleep(30)
        if not await jobs.renew(msg_id, owner):
            raise RuntimeError(f"inbound job {msg_id} lost its lease")


async def process_inbound_job(jobs, channels, job: dict, owner: str) -> None:
    """Complete or release a claimed intake job when shutdown cancels its handler."""
    try:
        await channels.whatsapp.handle(Inbound(job["msg_id"], job["phone"], job["body"]), already_queued=True)
    except asyncio.CancelledError:
        await jobs.fail(job["msg_id"], owner, "worker shutdown", job["attempts"])
        raise
    except Exception as exc:
        logging.exception("inbound WhatsApp processing failed")
        await jobs.fail(job["msg_id"], owner, str(exc), job["attempts"])
    else:
        await jobs.finish(job["msg_id"], owner)


async def _main() -> None:
    settings = get_settings()
    async with build_agent(settings) as agent:
        channels = build_channels(agent, settings, settings.data_dir)
        worker = OutboxWorker(channels.outbox, channels.whatsapp.deliver_outbox)
        if not settings.database_url:
            await worker.run()
            return
        from .inbound_jobs import AsyncInboundJobs

        jobs = AsyncInboundJobs(agent.db_pool)
        await jobs.check_schema()
        owner = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        last_reminder = 0.0
        try:
            while True:
                job = await jobs.claim(owner)
                if job:
                    heartbeat = asyncio.create_task(_renew_inbound(jobs, job["msg_id"], owner))
                    try:
                        await process_inbound_job(jobs, channels, job, owner)
                    finally:
                        heartbeat.cancel()
                        try:
                            await heartbeat
                        except asyncio.CancelledError:
                            pass
                found_outbound = await worker.dispatch_once()
                # Only one worker in the cluster sweeps reminders at a time.
                now = asyncio.get_running_loop().time()
                if settings.reminder_interval_s > 0 and now - last_reminder >= settings.reminder_interval_s:
                    import psycopg
                    with psycopg.connect(settings.database_url) as lock_conn:
                        with lock_conn.cursor() as cur:
                            cur.execute("SELECT pg_try_advisory_lock(727275)")
                            if cur.fetchone()[0]:
                                try:
                                    await channels.reminders.sweep()
                                finally:
                                    cur.execute("SELECT pg_advisory_unlock(727275)")
                    last_reminder = now
                if not job and not found_outbound:
                    await asyncio.sleep(1)
        finally:
            logging.info("inbound worker stopped")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_main())


if __name__ == "__main__":
    main()
