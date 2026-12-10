"""Short-lived in-process replay for an active streaming turn."""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class _Turn:
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    events: deque[tuple[int, bytes]] = field(default_factory=lambda: deque(maxlen=256))
    next_id: int = 1
    active: bool = True
    touched: float = field(default_factory=time.monotonic)


class SSEReplayBuffer:
    def __init__(self, *, heartbeat_s: float = 15.0, ttl_s: float = 120.0) -> None:
        self.heartbeat_s = heartbeat_s
        self.ttl_s = ttl_s
        self._turns: dict[str, _Turn] = {}
        self._lock = asyncio.Lock()

    async def _append(self, turn: _Turn, event: dict[str, Any]) -> None:
        async with turn.condition:
            event_id = turn.next_id
            turn.next_id += 1
            frame = (f"id: {event_id}\nevent: {event.get('type', 'message')}\ndata: "
                     f"{json.dumps(event, default=str, separators=(',', ':'))}\n\n").encode()
            turn.events.append((event_id, frame))
            turn.touched = time.monotonic()
            turn.condition.notify_all()

    async def _produce(self, turn: _Turn, producer: Callable[[], AsyncIterator[dict[str, Any]]]) -> None:
        try:
            async for event in producer():
                await self._append(turn, event)
        except Exception as exc:
            await self._append(turn, {"type": "error", "error": type(exc).__name__})
        finally:
            async with turn.condition:
                turn.active = False
                turn.touched = time.monotonic()
                turn.condition.notify_all()

    async def stream(
        self,
        key: str,
        producer: Callable[[], AsyncIterator[dict[str, Any]]],
        *,
        last_event_id: str | None = None,
    ) -> AsyncIterator[bytes]:
        now = time.monotonic()
        async with self._lock:
            self._turns = {k: t for k, t in self._turns.items() if now - t.touched < self.ttl_s or t.active}
            turn = self._turns.get(key)
            if turn is None or (not turn.active and not last_event_id):
                turn = self._turns[key] = _Turn()
                asyncio.create_task(self._produce(turn, producer))
        try:
            cursor = max(0, int(last_event_id)) if last_event_id and last_event_id.isdigit() else 0
        except ValueError:
            cursor = 0
        while True:
            heartbeat = False
            async with turn.condition:
                available = [(event_id, frame) for event_id, frame in turn.events if event_id > cursor]
                if available:
                    event_id, frame = available[0]
                    cursor = event_id
                elif not turn.active:
                    return
                else:
                    try:
                        await asyncio.wait_for(turn.condition.wait(), timeout=self.heartbeat_s)
                    except TimeoutError:
                        heartbeat = True
            if heartbeat:
                yield b": ping\n\n"
                continue
            if not available:
                continue
            yield frame
