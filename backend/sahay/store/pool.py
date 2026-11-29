"""Shared async database connection pool for one application process."""

from psycopg_pool import AsyncConnectionPool

from ..config import Settings


def create_pool(settings: Settings) -> AsyncConnectionPool:
    """Allocate at most max_connections / expected replicas connections per process."""
    if not settings.database_url:
        raise ValueError("database_url is required for the Postgres pool")
    if settings.db_max_connections < 1 or settings.db_expected_replicas < 1:
        raise ValueError("database connection budget and replica count must be positive")
    max_size = settings.db_max_connections // settings.db_expected_replicas
    if max_size < 1 or not 0 <= settings.db_pool_min_size <= max_size:
        raise ValueError("invalid database pool sizing")
    return AsyncConnectionPool(
        conninfo=settings.database_url,
        min_size=settings.db_pool_min_size,
        max_size=max_size,
        check=AsyncConnectionPool.check_connection,
        open=False,
    )
