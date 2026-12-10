"""Shared, leased intake for signed WhatsApp webhooks."""

from __future__ import annotations

from typing import Any

from .whatsapp import Inbound


class AsyncInboundJobs:
    def __init__(self, pool: Any) -> None:
        self.pool = pool

    async def check_schema(self) -> None:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT to_regclass('whatsapp_inbound_jobs')")
            if (await cur.fetchone())[0] is None:
                raise RuntimeError("Apply Postgres migrations before starting the WhatsApp API or worker")

    async def enqueue(self, messages: list[Inbound]) -> int:
        count = 0
        async with self.pool.connection() as conn:
            for message in messages:
                if not message.msg_id or not message.phone:
                    continue
                cur = await conn.execute(
                    "INSERT INTO whatsapp_inbound_jobs (msg_id, phone, body) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (message.msg_id, message.phone, message.text),
                )
                count += cur.rowcount
        return count

    async def claim(self, owner: str, lease_s: int = 120) -> dict[str, Any] | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """WITH candidate AS (
                     SELECT msg_id FROM whatsapp_inbound_jobs
                     WHERE status IN ('pending','retry') AND available_at <= now()
                       AND (lease_until IS NULL OR lease_until < now())
                     ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
                   ) UPDATE whatsapp_inbound_jobs j
                   SET lease_owner=%s, lease_until=now() + make_interval(secs => %s), attempts=j.attempts+1
                   FROM candidate WHERE j.msg_id=candidate.msg_id
                   RETURNING j.msg_id, j.phone, j.body, j.attempts""", (owner, lease_s))
            row = await cur.fetchone()
            return dict(zip(('msg_id', 'phone', 'body', 'attempts'), row, strict=False)) if row else None

    async def finish(self, msg_id: str, owner: str) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute("""UPDATE whatsapp_inbound_jobs SET status='done', completed_at=now(), lease_owner=NULL, lease_until=NULL
                   WHERE msg_id=%s AND lease_owner=%s""", (msg_id, owner))
            return cur.rowcount == 1

    async def renew(self, msg_id: str, owner: str, lease_s: int = 120) -> bool:
        async with self.pool.connection() as conn:
            cur = await conn.execute("""UPDATE whatsapp_inbound_jobs SET lease_until=now() + make_interval(secs => %s)
                   WHERE msg_id=%s AND lease_owner=%s AND status IN ('pending','retry')""", (lease_s, msg_id, owner))
            return cur.rowcount == 1

    async def fail(self, msg_id: str, owner: str, error: str, attempts: int, max_attempts: int = 5) -> bool:
        status = 'dead' if attempts >= max_attempts else 'retry'
        delay = min(3600, 2 ** min(attempts, 12))
        async with self.pool.connection() as conn:
            cur = await conn.execute("""UPDATE whatsapp_inbound_jobs SET status=%s, last_error=%s,
                     available_at=now() + make_interval(secs => %s), lease_owner=NULL, lease_until=NULL
                   WHERE msg_id=%s AND lease_owner=%s""", (status, error[:300], delay, msg_id, owner))
            return cur.rowcount == 1
