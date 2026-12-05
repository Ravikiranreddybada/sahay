"""Forward-only PostgreSQL migration runner with drift protection."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any


MIGRATION_LOCK_ID = 1_933_480_921


def migration_checksum(path: Path) -> str:
    """Return the immutable content identity stored for an applied migration."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _statements(sql: str) -> list[str]:
    """Split a CONCURRENTLY file into its statements.

    Postgres runs a multi-statement query as one transaction block, so each statement has to
    be sent on its own. Such files hold plain statements only: whole-line comments, and no
    semicolon inside a string or function body.
    """
    code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    return [f"{part.strip()};" for part in code.split(";") if part.strip()]


def _default_connect(database_url: str) -> Any:
    try:
        import psycopg
    except ImportError as exc:  # pragma: no cover - production extra
        raise RuntimeError("Postgres migrations require the production dependencies") from exc
    return psycopg.connect(database_url, autocommit=True)


def apply_migrations(
    database_url: str,
    migrations_dir: Path | None = None,
    *,
    connect: Callable[[str], Any] = _default_connect,
) -> None:
    """Apply each immutable SQL migration exactly once under a database lock."""
    directory = migrations_dir or Path(__file__).resolve().parents[2] / "migrations"
    migrations = sorted(directory.glob("*.sql"))
    with connect(database_url) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_ID,))
        try:
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS schema_migrations (
                       version TEXT PRIMARY KEY,
                       checksum TEXT,
                       applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                   )"""
            )
            cursor.execute("ALTER TABLE schema_migrations ADD COLUMN IF NOT EXISTS checksum TEXT")
            cursor.execute("SELECT version, checksum FROM schema_migrations")
            applied = dict(cursor.fetchall())

            for migration in migrations:
                version = migration.stem
                checksum = migration_checksum(migration)
                previous = applied.get(version)
                if version in applied:
                    if previous is None:
                        cursor.execute(
                            "UPDATE schema_migrations SET checksum=%s WHERE version=%s",
                            (checksum, version),
                        )
                    elif previous != checksum:
                        raise RuntimeError(f"migration checksum mismatch for {version}")
                    continue

                sql = migration.read_text()
                if "CONCURRENTLY" in sql.upper():
                    for statement in _statements(sql):
                        cursor.execute(statement)
                    cursor.execute(
                        "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                        (version, checksum),
                    )
                else:
                    with connection.transaction(), connection.cursor() as transaction_cursor:
                        transaction_cursor.execute(sql)
                        transaction_cursor.execute(
                            "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                            (version, checksum),
                        )
        finally:
            cursor.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_LOCK_ID,))
