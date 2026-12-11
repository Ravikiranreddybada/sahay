"""Daily model-call quota held in the database, so it survives restarts without Redis."""

from __future__ import annotations

from datetime import UTC, datetime

from .sql import SqlBackend

_ALL = "*"


class CallQuota:
    """`take` counts one model call; False means a daily limit is used up."""

    def __init__(self, sql: SqlBackend, *, total: int, per_user: int) -> None:
        self.sql, self.total, self.per_user = sql, total, per_user

    async def _count(self, day: str, subject: str, limit: int) -> bool:
        await self.sql.execute("domain", "INSERT INTO llm_usage (day, subject, calls) VALUES (?,?,0) "
                               "ON CONFLICT (day, subject) DO NOTHING", (day, subject))
        return await self.sql.execute("domain", "UPDATE llm_usage SET calls=calls+1 WHERE day=? AND subject=? "
                                      "AND calls < ?", (day, subject, limit)) == 1

    async def take(self, user_id: str | None) -> bool:
        day = datetime.now(UTC).date().isoformat()
        # the account is counted first, so a blocked account cannot use up everyone's total
        if user_id and self.per_user and not await self._count(day, user_id, self.per_user):
            return False
        return not self.total or await self._count(day, _ALL, self.total)
