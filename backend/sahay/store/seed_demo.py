"""Copy the synthetic demo personas into an empty Postgres database (public demo only).

    python -m sahay.store.seed_demo

Run after the migrations. Does nothing outside dev demo-login mode, or when users already exist.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from ..config import get_settings
from ..mcp_servers.store import DomainStore


def main() -> None:
    settings = get_settings()
    if settings.env not in {"dev", "demo"} or not settings.dev_login or not settings.database_url:
        print("demo seed skipped: needs SAHAY_ENV=dev or demo, SAHAY_DEV_LOGIN=true and SAHAY_DATABASE_URL")
        return
    import psycopg

    with tempfile.TemporaryDirectory() as folder:
        source = DomainStore(Path(folder) / "demo.sqlite").db
        # One transaction: a half-seeded database would never be completed on the next start.
        with psycopg.connect(settings.database_url) as target:
            target.execute("SELECT pg_advisory_xact_lock(727275)")
            if target.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                print("demo seed skipped: users already exist")
                return
            tables = source.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%' AND name != 'meta'"
            ).fetchall()
            for (table,) in tables:
                cursor = source.execute(f"SELECT * FROM {table}")
                rows = [tuple(row) for row in cursor.fetchall()]
                if not rows:
                    continue
                columns = [column[0] for column in cursor.description]
                sql = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))}) "
                       "ON CONFLICT DO NOTHING")
                with target.cursor() as writer:
                    writer.executemany(sql, rows)
    print("demo seed done")


if __name__ == "__main__":
    main()
