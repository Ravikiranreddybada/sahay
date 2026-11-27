"""One AsyncConnectionPool per process.

Every store module borrows connections from this single pool instead of holding its own
blocking `psycopg.connect` behind a thread lock, so a connection loss (failover, idle
reaper) is handled by the pool's own health check and reconnect logic rather than crashing
every call until the process restarts.
"""

from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

_pool: AsyncConnectionPool | None = None


def get_pool() -> AsyncConnectionPool:
    if _pool is None:
        raise RuntimeError("connection pool not opened; call open_pool() during app startup")
    return _pool


async def open_pool(database_url: str, min_size: int, max_size: int) -> AsyncConnectionPool:
    global _pool
    if _pool is not None:
        return _pool
    pool = AsyncConnectionPool(
        database_url,
        min_size=min_size,
        max_size=max_size,
        check=AsyncConnectionPool.check_connection,
        open=False,
    )
    await pool.open(wait=True, timeout=10)
    _pool = pool
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
