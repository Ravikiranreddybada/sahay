"""Prove that a restored copy of the live database is complete and still locked.

    python -m sahay.store.restore_check --source "$ADMIN_SOURCE_URL" --copy "$ADMIN_COPY_URL" --app "$APP_COPY_URL"

Make the backup and the copy with a role that ignores row-level security (superuser or BYPASSRLS): ``pg_dump`` stops
with an error for the ordinary role. ``--app`` is the ordinary role on the copy; the lock must hold for it.
Run it while nothing writes to the source, or against the source as it was at the time of the backup.
"""

from __future__ import annotations

import argparse
from typing import Any

from . import lock

_TABLES = ("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
           "WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p') ORDER BY 1")


def contents(url: str) -> dict[str, tuple[int, str]]:
    """For each table: the number of rows, and one value made from all of them in any order."""
    import psycopg
    from psycopg import sql

    with psycopg.connect(url) as conn:
        conn.execute("SET row_security = off")  # an error, and not a short answer, when this role cannot see every row
        names = [name for (name,) in conn.execute(_TABLES).fetchall()]
        found: dict[str, tuple[int, str]] = {}
        for name in names:
            row: Any = conn.execute(sql.SQL("SELECT count(*), coalesce(md5(string_agg(h, '' ORDER BY h)), '') "
                                            "FROM (SELECT md5(t::text) AS h FROM {} t) x").format(sql.Identifier(name))).fetchone()
            found[name] = (row[0], row[1])
    return found


async def _lock_problems(url: str) -> list[str]:
    import psycopg

    async with await psycopg.AsyncConnection.connect(url) as conn:
        return await lock.problems(conn)


async def differences(source: str, copy: str, app: str) -> list[str]:
    """Everything that is wrong with the copy. Empty when the restore is good."""
    before, after = contents(source), contents(copy)
    wrong = [f"{name}: {before.get(name, ('no table',))[0]} row(s) in the source, {after.get(name, ('no table',))[0]} in the copy"
             + (", or other contents" if name in before and name in after else "")
             for name in sorted(before.keys() | after.keys()) if before.get(name) != after.get(name)]
    return [*wrong, *await _lock_problems(app)]


def main() -> None:
    import asyncio

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "copy", "app"):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args()
    if wrong := asyncio.run(differences(args.source, args.copy, args.app)):
        raise SystemExit("The copy is NOT good:\n" + "\n".join(wrong))
    print("The copy has every row of the source, and its lock holds.")


if __name__ == "__main__":
    main()
