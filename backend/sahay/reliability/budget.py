"""Daily per-user token and cost limits with atomic Redis reservations."""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Any

from ..obs import metrics

log = logging.getLogger("sahay.budget")

_budget_context: contextvars.ContextVar[tuple[str | None, bool]] = contextvars.ContextVar("sahay_user_budget", default=(None, False))


def set_budget_context(user_hash: str, *, emergency: bool) -> None:
    _budget_context.set((user_hash, emergency))


def current_budget_context() -> tuple[str | None, bool]:
    return _budget_context.get()


@dataclass(frozen=True)
class Reservation:
    day: str
    tokens: int
    cost_usd: float
    exempt: bool = False


class UserBudget:
    _RESERVE = """
    local t=tonumber(redis.call('HGET',KEYS[1],'tokens') or '0')
    local c=tonumber(redis.call('HGET',KEYS[1],'cost') or '0')
    local rt=tonumber(redis.call('HGET',KEYS[1],'reserved_tokens') or '0')
    local rc=tonumber(redis.call('HGET',KEYS[1],'reserved_cost') or '0')
    local nt=tonumber(ARGV[1]); local nc=tonumber(ARGV[2])
    if t+rt+nt>tonumber(ARGV[3]) or c+rc+nc>tonumber(ARGV[4]) then return {0,t,c} end
    redis.call('HINCRBY',KEYS[1],'reserved_tokens',nt)
    redis.call('HINCRBYFLOAT',KEYS[1],'reserved_cost',nc)
    redis.call('EXPIRE',KEYS[1],ARGV[5])
    return {1,t+rt+nt,c+rc+nc}
    """
    _COMMIT = """
    redis.call('HINCRBY',KEYS[1],'reserved_tokens',-tonumber(ARGV[1]))
    redis.call('HINCRBYFLOAT',KEYS[1],'reserved_cost',-tonumber(ARGV[2]))
    redis.call('HINCRBY',KEYS[1],'tokens',tonumber(ARGV[3]))
    redis.call('HINCRBYFLOAT',KEYS[1],'cost',tonumber(ARGV[4]))
    local t=tonumber(redis.call('HGET',KEYS[1],'tokens') or '0')
    local c=tonumber(redis.call('HGET',KEYS[1],'cost') or '0')
    return {t,c}
    """

    def __init__(self, redis: Any | None, *, daily_tokens: int, daily_cost_usd: float, clock=time.time) -> None:
        self.redis = redis
        self.daily_tokens = daily_tokens
        self.daily_cost_usd = daily_cost_usd
        self.clock = clock
        self._state: dict[tuple[str, str], list[float]] = {}
        self._lock = asyncio.Lock()

    def _day(self) -> str:
        return time.strftime("%Y%m%d", time.gmtime(self.clock()))

    def _key(self, user: str, day: str) -> str:
        return f"sahay:budget:{day}:{hashlib.sha256(user.encode()).hexdigest()}"

    async def reserve(self, user: str, tokens: int, cost_usd: float, *, emergency: bool = False) -> Reservation | None:
        day = self._day()
        if emergency:
            return Reservation(day, 0, 0, True)
        key = self._key(user, day)
        if self.redis is not None:
            try:
                ok, used_tokens, used_cost = await self.redis.eval(
                    self._RESERVE, 1, key, tokens, cost_usd, self.daily_tokens, self.daily_cost_usd, 172800
                )
            except Exception as exc:  # fail closed: without the counter nobody knows what was spent
                log.error("AI budget store unavailable; the model is not called: %s", type(exc).__name__)
                return None
            if not ok:
                return None
            if int(used_tokens) >= int(self.daily_tokens * 0.8) or float(used_cost) >= self.daily_cost_usd * 0.8:
                metrics.USER_BUDGET_ALERTS.inc()
        else:
            async with self._lock:
                state = self._state.setdefault((day, user), [0, 0.0, 0, 0.0])
                if state[0] + state[2] + tokens > self.daily_tokens or state[1] + state[3] + cost_usd > self.daily_cost_usd:
                    return None
                state[2] += tokens
                state[3] += cost_usd
                if state[0] + state[2] >= self.daily_tokens * 0.8 or state[1] + state[3] >= self.daily_cost_usd * 0.8:
                    metrics.USER_BUDGET_ALERTS.inc()
        return Reservation(day, tokens, cost_usd)

    async def commit(self, user: str, reservation: Reservation, tokens: int, cost_usd: float) -> None:
        if reservation.exempt:
            return
        key = self._key(user, reservation.day)
        if self.redis is not None:
            await self.redis.eval(self._COMMIT, 1, key, reservation.tokens, reservation.cost_usd, tokens, cost_usd)
            return
        async with self._lock:
            state = self._state.setdefault((reservation.day, user), [0, 0.0, 0, 0.0])
            state[2] = max(0, state[2] - reservation.tokens)
            state[3] = max(0, state[3] - reservation.cost_usd)
            state[0] += tokens
            state[1] += cost_usd
