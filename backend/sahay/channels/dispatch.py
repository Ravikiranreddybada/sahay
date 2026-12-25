"""The worker's one sender: each outbox row goes to the channel that wrote it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .worker import Sender


def by_channel(senders: Mapping[str, Sender]) -> Sender:
    async def send(message: dict[str, Any]) -> None:
        sender = senders.get(message["channel"])
        if sender is None:
            raise ValueError(f"no sender for channel {message['channel']!r}")
        await sender(message)

    return send
