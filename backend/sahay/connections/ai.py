"""The AI provider of each client: its own key, breakers, limits and models.

All clients share two HTTP clients. The key travels with each request, so nothing of one client stays
on a connection that another client uses, and memory does not grow with the number of clients.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

import httpx
import httpx2

from ..config import Settings
from ..llm.anthropic_llm import AnthropicLLM
from ..llm.base import LLM
from ..llm.gemini_llm import GeminiLLM
from ..llm.router import ModelRouter, use_client_router
from ..reliability.budget import UserBudget
from ..store.sql import SqlBackend
from ..tenancy import live, usage
from . import store
from .vault import Vault, VaultError

log = logging.getLogger("sahay.connections")
MAX_ROUTERS = 256  # kept in memory; an older one is built again from the database when it is needed
CALLS_PER_CLIENT = 16
TIMEOUT_S = 20.0


@dataclass
class Http:
    """No proxy settings from the environment, no redirects: a key goes to the provider's own address only."""

    plain: httpx.AsyncClient = field(default_factory=lambda: httpx.AsyncClient(
        timeout=TIMEOUT_S, trust_env=False, follow_redirects=False, limits=httpx.Limits(max_connections=200)))
    anthropic: httpx2.AsyncClient = field(default_factory=lambda: httpx2.AsyncClient(
        timeout=TIMEOUT_S, trust_env=False, follow_redirects=False, limits=httpx2.Limits(max_connections=200)))

    async def close(self) -> None:
        await self.plain.aclose()
        await self.anthropic.aclose()


def adapter(provider: str, secret: str, http: Http) -> LLM:
    if provider == "gemini":
        return GeminiLLM(client=http.plain, api_key=secret)
    if provider == "anthropic":
        return AnthropicLLM(TIMEOUT_S, api_key=secret, http_client=http.anthropic)
    raise ValueError("not an AI provider")


def _settings_for(settings: Settings, conn: store.Connection) -> Settings:
    fast, smart = conn.config["fast"], conn.config["smart"]
    names = ({"gemini_model_fast": fast, "gemini_model_smart": smart, "gemini_model_fallback": fast} if conn.provider == "gemini"
             else {"model_fast": fast, "model_smart": smart, "model_fallback": fast})
    return settings.model_copy(update={**names, "local_llm_enabled": False, "degrade_to_offline": True})


class ClientRouters:
    def __init__(self, settings: Settings, sql: SqlBackend, vault: Vault, user_budget: UserBudget, redis: Any = None,
                 http: Http | None = None) -> None:
        self.settings, self.sql, self.vault, self.redis = settings, sql, vault, redis
        self.http = http or Http()
        self._user_budget = user_budget
        self._routers: OrderedDict[tuple[str, int], ModelRouter] = OrderedDict()
        self._budgets: OrderedDict[str, UserBudget] = OrderedDict()

    async def enter(self, org_id: str) -> None:
        """Send the model calls of this task to the client's own provider. Without one, the offline engine answers."""
        use_client_router(None)
        if not live.is_live(org_id):
            return
        conn = await store.active(self.sql, org_id, "ai")
        if conn is not None:
            use_client_router(await self._router(conn))

    async def _router(self, conn: store.Connection) -> ModelRouter | None:
        if conn.key in self._routers:
            self._routers.move_to_end(conn.key)
            return self._routers[conn.key]
        try:
            secret = self.vault.open(conn.org_id, conn.connection_id, conn.sealed)
        except VaultError as exc:
            log.error("connection %s: %s", conn.connection_id, exc)
            return None

        async def refused() -> None:
            await store.record_test(self.sql, conn, "platform", "failed", "The provider refused this key during a chat. Check the key.")

        budget = usage.ClientBudget(self._user_budget, await self._org_budget(conn.org_id), conn.org_id)

        async def used(tokens_in: int, tokens_out: int, cost: float) -> None:
            await usage.add(self.sql, conn.org_id, calls=1, tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost)

        router = ModelRouter(_settings_for(self.settings, conn), provider=adapter(conn.provider, secret, self.http),
                             budget=budget, client=conn.org_id, on_refused=refused, on_used=used, calls=CALLS_PER_CLIENT)  # type: ignore[arg-type]
        self._routers[conn.key] = router
        while len(self._routers) > MAX_ROUTERS:
            self._routers.popitem(last=False)
        return router

    async def _org_budget(self, org_id: str) -> UserBudget:
        limits = await live.limits(self.sql, org_id)
        budget = UserBudget(self.redis, daily_tokens=int(limits.get("daily_tokens", self.settings.org_daily_tokens)),
                            daily_cost_usd=limits.get("daily_cost_usd", self.settings.org_daily_cost_usd))
        if org_id in self._budgets:  # a new limit applies; what was used today stays counted
            budget._state = self._budgets[org_id]._state
        self._budgets[org_id] = budget
        self._budgets.move_to_end(org_id)
        while len(self._budgets) > MAX_ROUTERS:
            self._budgets.popitem(last=False)
        return budget

    def forget(self, conn: store.Connection) -> None:
        """After a test or a delete on this process. Another replica reads the row at its next turn."""
        self._routers.pop(conn.key, None)
