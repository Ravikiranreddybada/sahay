"""Shared monotonic turn deadline used to bound nested dependency calls."""

from __future__ import annotations

import asyncio
import contextvars
from typing import Awaitable, TypeVar

T = TypeVar("T")
_deadline: contextvars.ContextVar[float | None] = contextvars.ContextVar("sahay_deadline", default=None)


def set_deadline(value: float | None) -> None:
    _deadline.set(value)


def current_deadline() -> float | None:
    return _deadline.get()


def remaining(deadline: float | None = None, *, now: float | None = None) -> float | None:
    deadline = _deadline.get() if deadline is None else deadline
    if deadline is None:
        return None
    if now is None:
        now = asyncio.get_running_loop().time()
    return max(0.0, deadline - now)


def bounded_timeout(
    *, configured: float, deadline: float | None, now: float, minimum: float = 0.0, emergency: bool = False
) -> float | None:
    if emergency or deadline is None:
        return configured
    left = max(0.0, deadline - now)
    if left < minimum:
        return None
    return min(configured, left)


async def run_bounded(awaitable: Awaitable[T], *, deadline: float | None) -> T:
    timeout = remaining(deadline)
    if timeout is None:
        return await awaitable
    if timeout <= 0:
        if hasattr(awaitable, "close"):
            awaitable.close()  # type: ignore[attr-defined]
        raise TimeoutError("turn deadline exceeded")
    async with asyncio.timeout(timeout):
        return await awaitable
