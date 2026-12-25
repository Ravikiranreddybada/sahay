"""Process entrypoint for the durable message worker (WhatsApp and e-mail).

Example (run as a separate ECS/Kubernetes worker deployment):
``python -m sahay.channels.run_worker``.

With Postgres it runs independent loops - inbound intake, outbound delivery, vaccine
reminders, retention and erasure retry. Each has its own error handling and backoff, so a
failing provider or table slows only its own loop.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import socket
import uuid
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack, suppress
from typing import Any

from ..config import get_settings
from ..factory import build_agent, build_channels, create_redis_client
from ..obs import metrics
from ..store.checkpoint import open_checkpointer
from ..store.erasure import retry_pending
from ..store.lock import verify as verify_lock
from ..store.pool import create_pool
from ..store.retention import run_if_enabled
from ..store.tenant import every_org
from ..tenancy import events, jobs
from .dispatch import by_channel
from .whatsapp import Inbound
from .worker import OutboxWorker

log = logging.getLogger("sahay.worker")
INBOUND_LEASE_S = 120
HEARTBEAT_S = 30.0
MAX_BACKOFF_S = 60.0
REMINDER_LOCK_ID = 727275
ERASURE_RETRY_INTERVAL_S = 60.0


class LeaseLost(RuntimeError):
    """This worker no longer owns the inbound message it is processing."""


async def _renew_inbound(jobs: Any, msg_id: str, owner: str, handler: asyncio.Task[Any], lost: asyncio.Event,
                         heartbeat_s: float, lease_s: int) -> None:
    """Keep the lease alive; cancel the handler - not the process - once it cannot be kept."""
    loop = asyncio.get_running_loop()
    renewed_at = loop.time()
    while True:
        await asyncio.sleep(heartbeat_s)
        try:
            if await jobs.renew(msg_id, owner, lease_s):
                renewed_at = loop.time()
                continue
        except Exception as exc:  # noqa: BLE001 - tolerate a blip while the lease is still ours
            log.warning("inbound lease renewal failed: %s", type(exc).__name__)
            if loop.time() - renewed_at + heartbeat_s < lease_s:
                continue
        log.error("inbound lease lost; cancelling its handler")
        lost.set()
        handler.cancel()
        return


async def process_inbound_job(jobs: Any, channels: Any, job: dict, owner: str, *, heartbeat_s: float = HEARTBEAT_S,
                              lease_s: int = INBOUND_LEASE_S) -> None:
    """Complete or release a claimed intake job when shutdown cancels its handler."""
    msg_id = job["msg_id"]
    lost = asyncio.Event()

    async def fence() -> None:
        if lost.is_set() or not await jobs.renew(msg_id, owner, lease_s):
            lost.set()
            raise LeaseLost(msg_id)

    handler = asyncio.create_task(channels.whatsapp.handle(
        Inbound(msg_id, job["phone"], job["body"]), already_queued=True, fence=fence))
    heartbeat = asyncio.create_task(_renew_inbound(jobs, msg_id, owner, handler, lost, heartbeat_s, lease_s))
    try:
        await handler
    except asyncio.CancelledError:
        current = asyncio.current_task()
        if lost.is_set() and not (current and current.cancelling()):
            return  # another worker owns the message now
        handler.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await handler
        await jobs.fail(msg_id, owner, "worker shutdown", job["attempts"])
        raise
    except LeaseLost:
        log.error("inbound reply dropped: lease lost before it was written")
    except Exception as exc:
        log.error("inbound WhatsApp processing failed: %s", type(exc).__name__)
        await jobs.fail(msg_id, owner, type(exc).__name__, job["attempts"])
    else:
        await jobs.finish(msg_id, owner)
    finally:
        heartbeat.cancel()
        with suppress(asyncio.CancelledError):
            await heartbeat


async def supervise(name: str, step: Callable[[], Awaitable[bool]], *, idle_s: float,
                    max_backoff_s: float = MAX_BACKOFF_S) -> None:
    """Run `step` forever. It returns True when it found work, so the next one starts at once."""
    failures = 0
    while True:
        try:
            busy = await step()
        except Exception as exc:  # noqa: BLE001 - one loop's failure must not stop the others
            failures += 1
            metrics.WORKER_LOOP_ERRORS.labels(name).inc()
            log.error("worker loop %s failed: %s", name, type(exc).__name__)
            await asyncio.sleep(min(max_backoff_s, 2 ** min(failures, 6)))
            continue
        failures = 0
        if not busy:
            await asyncio.sleep(idle_s)


async def sweep_reminders_once(pool: Any, reminders: Any) -> bool:
    """Only one worker in the cluster sweeps at a time. The lock ends with the transaction."""
    async with pool.connection() as conn:
        async with conn.transaction():
            cur = await conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (REMINDER_LOCK_ID,))
            if (await cur.fetchone())[0]:
                await reminders.sweep()
    return False


async def _run_until_stopped(loops: list[Awaitable[None]]) -> None:
    stop = asyncio.Event()
    running = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        with suppress(NotImplementedError):  # not available on every platform
            running.add_signal_handler(signum, stop.set)
    tasks = [asyncio.ensure_future(loop) for loop in loops]
    waiter = asyncio.create_task(stop.wait())
    try:
        done, _ = await asyncio.wait([waiter, *tasks], return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()  # a loop that ended by raising ends the process with that error
    finally:
        for task in (waiter, *tasks):
            task.cancel()
        await asyncio.gather(waiter, *tasks, return_exceptions=True)
        log.info("worker stopped")


async def _main() -> None:
    settings = get_settings()
    if settings.worker_metrics_port:
        from prometheus_client import start_http_server

        start_http_server(settings.worker_metrics_port)
    async with AsyncExitStack() as stack:
        redis = None
        if settings.redis_url:
            redis = create_redis_client(settings)
            stack.push_async_callback(redis.aclose)
        pool = None
        if settings.database_url:
            pool = create_pool(settings)
            await pool.open()
            stack.push_async_callback(pool.close)
        if settings.platform_live:
            stack.enter_context(every_org())  # the worker serves every client: queues, retention, erasure
            if pool is not None:
                await verify_lock(pool)
        # The same durable conversation state as the API, so a confirmation that is
        # waiting survives a restart and any worker can resume it.
        checkpointer = await stack.enter_async_context(open_checkpointer(settings, pool))
        agent = await stack.enter_async_context(build_agent(settings, checkpointer=checkpointer, redis=redis, pool=pool))
        channels = build_channels(agent, settings, settings.data_dir)
        worker = OutboxWorker(channels.outbox, by_channel({"whatsapp": channels.whatsapp.deliver_outbox, "email": channels.email.deliver_outbox}),
                              lease_s=settings.outbox_lease_s)
        if not settings.database_url:
            # Dev: the API process runs reminders and maintenance against the same SQLite files.
            await _run_until_stopped([supervise("outbound", worker.dispatch_once, idle_s=1)])
            return
        from .inbound_jobs import AsyncInboundJobs

        intake = AsyncInboundJobs(agent.db_pool)
        await intake.check_schema()
        owner = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"

        async def inbound() -> bool:
            job = await intake.claim(owner, INBOUND_LEASE_S)
            if job is None:
                return False
            await process_inbound_job(intake, channels, job, owner)
            return True

        async def retention() -> bool:
            assert agent.deps.sql is not None
            await run_if_enabled(agent.deps.sql, settings, agent.flags)
            return False

        async def erasure() -> bool:
            await retry_pending(agent)
            return False

        async def scheduled() -> bool:
            return await jobs.run_once(agent.deps, channels.email, settings)

        async def told() -> bool:
            return await events.run_once(agent.deps, channels.email, settings)

        loops: list[Awaitable[None]] = [
            supervise("inbound", inbound, idle_s=1),
            supervise("outbound", worker.dispatch_once, idle_s=1),
            supervise("retention", retention, idle_s=settings.retention_interval_s),
            supervise("erasure", erasure, idle_s=ERASURE_RETRY_INTERVAL_S),
            supervise("scheduled", scheduled, idle_s=jobs.JOBS_EVERY_S),
            supervise("events", told, idle_s=events.EVENTS_EVERY_S),
        ]
        if settings.reminder_interval_s > 0:
            loops.append(supervise("reminders", lambda: sweep_reminders_once(agent.db_pool, channels.reminders),
                                   idle_s=settings.reminder_interval_s))
        await _run_until_stopped(loops)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_main())


if __name__ == "__main__":
    main()
