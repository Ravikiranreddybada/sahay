"""Small async SQL layer shared by the services that span more than one store.

Production runs every statement on the process-owned Postgres pool. Development keeps one
SQLite file per bounded context (domain, traces, handoffs, channels, checkpoints), so a
statement names the database it belongs to; Postgres ignores that name.

Statements use ``?`` placeholders and must not contain a literal ``?`` or ``%``.
"""

from __future__ import annotations

import asyncio
import inspect
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path
from typing import Any, Protocol

from .pool import statement_connection

Statement = tuple[str, Sequence[Any]]


async def store_call(method: Any, *args: Any, **kwargs: Any) -> Any:
    """Await an async store method, or run a synchronous (SQLite) one off the event loop."""
    if inspect.iscoroutinefunction(method):
        return await method(*args, **kwargs)
    return await asyncio.to_thread(method, *args, **kwargs)


class SqlBackend(Protocol):
    dialect: str

    async def fetch(self, db: str, sql: str, args: Sequence[Any] = ()) -> list[dict[str, Any]]: ...

    async def execute(self, db: str, sql: str, args: Sequence[Any] = ()) -> int: ...

    async def transaction(self, db: str, statements: Sequence[Statement]) -> list[int]: ...

    async def table_exists(self, db: str, table: str) -> bool: ...


class PostgresSql:
    dialect = "postgres"

    def __init__(self, pool: Any) -> None:
        self.pool = pool

    @staticmethod
    def _sql(sql: str) -> str:
        return sql.replace("?", "%s")

    async def fetch(self, db: str, sql: str, args: Sequence[Any] = ()) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        async with statement_connection(self.pool) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(self._sql(sql), tuple(args) or None)
                return [dict(row) for row in await cur.fetchall()]

    async def execute(self, db: str, sql: str, args: Sequence[Any] = ()) -> int:
        async with statement_connection(self.pool) as conn:
            cur = await conn.execute(self._sql(sql), tuple(args) or None)
            return cur.rowcount

    async def transaction(self, db: str, statements: Sequence[Statement]) -> list[int]:
        # Pipelined: the statements travel together instead of one round trip each. Row counts
        # are known once the pipeline has synced.
        async with self.pool.connection() as conn:
            async with conn.pipeline(), conn.transaction():
                cursors = [await conn.execute(self._sql(sql), tuple(args) or None) for sql, args in statements]
        return [cur.rowcount for cur in cursors]

    async def table_exists(self, db: str, table: str) -> bool:
        rows = await self.fetch(db, "SELECT to_regclass(?) IS NOT NULL AS present", (table,))
        return bool(rows and rows[0]["present"])


class SqliteSql:
    """One short-lived connection per call, so it never shares a cursor with the stores."""

    dialect = "sqlite"

    def __init__(self, paths: dict[str, Path]) -> None:
        self.paths = {name: Path(path) for name, path in paths.items()}

    def _connect(self, db: str) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.paths[db]), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _fetch(self, db: str, sql: str, args: Sequence[Any]) -> list[dict[str, Any]]:
        with closing(self._connect(db)) as connection:
            return [dict(row) for row in connection.execute(sql, tuple(args)).fetchall()]

    def _transaction(self, db: str, statements: Sequence[Statement]) -> list[int]:
        with closing(self._connect(db)) as connection, connection:
            return [connection.execute(sql, tuple(args)).rowcount for sql, args in statements]

    async def fetch(self, db: str, sql: str, args: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._fetch, db, sql, args)

    async def execute(self, db: str, sql: str, args: Sequence[Any] = ()) -> int:
        return (await asyncio.to_thread(self._transaction, db, [(sql, args)]))[0]

    async def transaction(self, db: str, statements: Sequence[Statement]) -> list[int]:
        return await asyncio.to_thread(self._transaction, db, statements)

    async def table_exists(self, db: str, table: str) -> bool:
        if db not in self.paths or not self.paths[db].exists():
            return False
        rows = await self.fetch(db, "SELECT 1 AS present FROM sqlite_master WHERE type='table' AND name=?", (table,))
        return bool(rows)
