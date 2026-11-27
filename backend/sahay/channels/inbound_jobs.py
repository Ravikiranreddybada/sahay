"""Shared, leased intake for signed WhatsApp webhooks.

The HTTP request commits a unique message ID before acknowledging Meta. A worker
claims it with SKIP LOCKED, retries transient failures, and records exhaustion.
"""

from __future__ import annotations

import threading
from typing import Any

from .whatsapp import Inbound


class InboundJobs:
    def __init__(self, database_url: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self._lock = threading.Lock()
        self.db = psycopg.connect(database_url, row_factory=dict_row)
        with self.db.cursor() as cur:
            cur.execute("SELECT to_regclass('whatsapp_inbound_jobs') AS table_name")
            if cur.fetchone()["table_name"] is None:
                self.db.close()
                raise RuntimeError("Apply Postgres migrations before starting the WhatsApp API or worker")
        self.db.commit()

    def enqueue(self, messages: list[Inbound]) -> int:
        count = 0
        with self._lock, self.db.transaction(), self.db.cursor() as cur:
            for message in messages:
                if not message.msg_id or not message.phone:
                    continue
                cur.execute(
                    "INSERT INTO whatsapp_inbound_jobs (msg_id, phone, body) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (message.msg_id, message.phone, message.text),
                )
                count += cur.rowcount
        return count

    def claim(self, owner: str, lease_s: int = 120) -> dict[str, Any] | None:
        with self._lock, self.db.transaction(), self.db.cursor() as cur:
            cur.execute(
                """WITH candidate AS (
                     SELECT msg_id FROM whatsapp_inbound_jobs
                     WHERE status IN ('pending','retry') AND available_at <= now()
                       AND (lease_until IS NULL OR lease_until < now())
                     ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
                   ) UPDATE whatsapp_inbound_jobs j
                   SET lease_owner=%s, lease_until=now() + make_interval(secs => %s), attempts=j.attempts+1
                   FROM candidate WHERE j.msg_id=candidate.msg_id
                   RETURNING j.msg_id, j.phone, j.body, j.attempts""",
                (owner, lease_s),
            )
            row = cur.fetchone()
        return dict(row) if row else None

    def finish(self, msg_id: str, owner: str) -> bool:
        with self._lock, self.db.transaction(), self.db.cursor() as cur:
            cur.execute(
                """UPDATE whatsapp_inbound_jobs SET status='done', completed_at=now(), lease_owner=NULL, lease_until=NULL
                   WHERE msg_id=%s AND lease_owner=%s""", (msg_id, owner),
            )
            return cur.rowcount == 1

    def renew(self, msg_id: str, owner: str, lease_s: int = 120) -> bool:
        """Keep a long model turn fenced to its worker while it is executing."""
        with self._lock, self.db.transaction(), self.db.cursor() as cur:
            cur.execute(
                """UPDATE whatsapp_inbound_jobs SET lease_until=now() + make_interval(secs => %s)
                   WHERE msg_id=%s AND lease_owner=%s AND status IN ('pending','retry')""",
                (lease_s, msg_id, owner),
            )
            return cur.rowcount == 1

    def fail(self, msg_id: str, owner: str, error: str, attempts: int, max_attempts: int = 5) -> bool:
        status = "dead" if attempts >= max_attempts else "retry"
        delay = min(3600, 2 ** min(attempts, 12))
        with self._lock, self.db.transaction(), self.db.cursor() as cur:
            cur.execute(
                """UPDATE whatsapp_inbound_jobs SET status=%s, last_error=%s,
                     available_at=now() + make_interval(secs => %s), lease_owner=NULL, lease_until=NULL
                   WHERE msg_id=%s AND lease_owner=%s""",
                (status, error[:300], delay, msg_id, owner),
            )
            return cur.rowcount == 1

    def close(self) -> None:
        self.db.close()
