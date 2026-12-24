"""What each live client used today, and its daily limit across all of its people."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from ..reliability.budget import Reservation, UserBudget
from ..store.sql import SqlBackend
from ..store.tenant import org_scope

log = logging.getLogger("sahay.usage")
_ADD = ("INSERT INTO org_usage (org_id, day, turns, calls, tokens_in, tokens_out, cost_usd) VALUES (?,?,?,?,?,?,?) "
        "ON CONFLICT (org_id, day) DO UPDATE SET turns=org_usage.turns+excluded.turns, calls=org_usage.calls+excluded.calls, "
        "tokens_in=org_usage.tokens_in+excluded.tokens_in, tokens_out=org_usage.tokens_out+excluded.tokens_out, "
        "cost_usd=org_usage.cost_usd+excluded.cost_usd")


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


async def add(sql: SqlBackend, org_id: str, *, turns: int = 0, calls: int = 0, tokens_in: int = 0, tokens_out: int = 0,
              cost_usd: float = 0.0) -> None:
    """Count for the usage page. A failed count is logged and never stops an answer: the limit itself is kept elsewhere."""
    try:
        with org_scope(org_id):
            await sql.execute("domain", _ADD, (org_id, _today(), turns, calls, tokens_in, tokens_out, cost_usd))
    except Exception as exc:  # noqa: BLE001
        log.error("usage was not counted: %s", type(exc).__name__)


async def recent(sql: SqlBackend, org_id: str, days: int = 30) -> list[dict[str, Any]]:
    first = (datetime.now(UTC).date() - timedelta(days=days - 1)).isoformat()
    return await sql.fetch("domain", "SELECT day, turns, calls, tokens_in, tokens_out, cost_usd FROM org_usage "
                           "WHERE org_id=? AND day >= ? ORDER BY day", (org_id, first))


class ClientBudget:
    """The person's own daily limit and then the client's. Same shape as ``UserBudget`` for the model router."""

    def __init__(self, person: UserBudget, client: UserBudget, org_id: str) -> None:
        self._person, self._client, self._org_id = person, client, org_id

    async def reserve(self, user: str, tokens: int, cost_usd: float, *, emergency: bool = False) -> tuple[Reservation, Reservation] | None:
        own = await self._person.reserve(user, tokens, cost_usd, emergency=emergency)
        if own is None:
            return None
        shared = await self._client.reserve(f"org:{self._org_id}", tokens, cost_usd, emergency=emergency)
        if shared is None:
            await self._person.commit(user, own, 0, 0)
            return None
        return own, shared

    async def commit(self, user: str, held: tuple[Reservation, Reservation], tokens: int, cost_usd: float) -> None:
        await self._person.commit(user, held[0], tokens, cost_usd)
        await self._client.commit(f"org:{self._org_id}", held[1], tokens, cost_usd)
