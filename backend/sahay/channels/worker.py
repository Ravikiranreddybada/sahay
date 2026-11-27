"""Dedicated durable-outbox worker.

Run this process separately from the API in production.  It leases one message
at a time, so multiple workers can run safely; a crashed worker's lease expires
and another worker retries the message with bounded backoff.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from .outbox import Outbox

log = logging.getLogger("sahay.outbox_worker")
Sender = Callable[[dict[str, Any]], Awaitable[None]]


class OutboxWorker:
    def __init__(self, outbox: Outbox, sender: Sender, *, worker_id: str | None = None, lease_s: float = 30) -> None:
        self.outbox = outbox
        self.sender = sender
        self.worker_id = worker_id or f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        self.lease_s = lease_s

    async def dispatch_once(self) -> bool:
        """Deliver one due message, returning whether work was found."""
        message = self.outbox.claim(self.worker_id, lease_s=self.lease_s)
        if message is None:
            return False
        try:
            await self.sender(message)
        except Exception as exc:  # worker isolation: retry without killing the process
            log.warning("outbox delivery failed id=%s: %s", message["id"], exc)
            self.outbox.mark_retry(message["id"], self.worker_id, str(exc))
        else:
            self.outbox.mark_sent(message["id"], self.worker_id)
        return True

    async def run(self, *, poll_interval_s: float = 1) -> None:
        """Run until cancelled by the process supervisor."""
        while True:
            found = await self.dispatch_once()
            if not found:
                await asyncio.sleep(poll_interval_s)
