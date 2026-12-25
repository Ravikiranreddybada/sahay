"""Postgres checkpointer setup shared by the API and the worker process."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from ..config import Settings


async def setup_checkpointer(database_url: str, checkpointer: Any) -> None:
    """Every worker of every replica starts at once. Two concurrent `setup()` calls race on
    CREATE TABLE and one worker dies with UniqueViolation (found on the first real
    `docker compose up`). A Postgres advisory lock lets exactly one run the migrations."""
    import psycopg

    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
        await conn.execute("SELECT pg_advisory_lock(727274)")
        try:
            await checkpointer.setup()
        finally:
            await conn.execute("SELECT pg_advisory_unlock(727274)")


@asynccontextmanager
async def open_checkpointer(settings: Settings, pool: Any = None) -> AsyncIterator[Any]:
    """The durable conversation store: SQLite on a laptop, Postgres elsewhere.

    A live deployment reads and writes through the shared pool, because only the pool names the client
    organisation that its locked tables need.
    """
    if not settings.database_url:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_db)) as saver:
            yield saver
        return
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with AsyncPostgresSaver.from_conn_string(settings.database_url) as saver:
        await setup_checkpointer(settings.database_url, saver)
        if not settings.platform_live:
            yield saver
            return
    yield AsyncPostgresSaver(pool)
