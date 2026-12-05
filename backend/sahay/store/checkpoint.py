"""Postgres checkpointer setup shared by the API and the worker process."""

from __future__ import annotations

from typing import Any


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
