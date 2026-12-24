"""Lock every client table by organisation with PostgreSQL row-level security.

Run once on a LIVE database after each migration: ``python -m sahay.store.lock``. It is a command and
not a migration on purpose: the public demo shares the migrations, and its rows have no organisation.

After the lock, a statement sees a row only when ``app.org`` names the row's organisation. ``FORCE``
makes the rule hold for the table owner too. A superuser, or a role with BYPASSRLS, ignores every
policy, so ``verify`` refuses such a role and a live API does not start with one.
"""

from __future__ import annotations

import asyncio
from typing import Any

from ..config import get_settings

# Tables that hold no client data. Everything else in the schema must be locked.
OPEN_TABLES: dict[str, str] = {
    "schema_migrations": "migration bookkeeping",
    "checkpoint_migrations": "migration bookkeeping",
    "meta": "seed date",
    "lab_catalog": "shared price list of the demo",
    "hospitals": "shared network list of the demo",
    "rag_chunks": "Sahay's own approved medical documents",
    "rag_index_meta": "version of those documents",
    "revoked_sessions": "session ids and end times",
    "llm_usage": "platform call counts",
    "mcp_clients": "registered outside apps; refused on a live deployment",
    "mcp_requests": "outside app sign-in; refused on a live deployment",
    "inbound_seen": "message ids",
}

_SCOPE = "current_setting('app.org', true)"
_OWNER = f"coalesce(nullif(nullif({_SCOPE}, ''), '*'), 'default')"
_RULE = f"org_id = {_SCOPE} OR {_SCOPE} = '*'"
_TABLES = ("SELECT c.relname, c.relrowsecurity AND c.relforcerowsecurity, "
           "EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid AND p.polname = 'one_org') "
           "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
           "WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p') ORDER BY c.relname")


async def _client_tables(conn: Any) -> dict[str, bool]:
    """Each table that must be locked, and whether it is."""
    rows = await (await conn.execute(_TABLES)).fetchall()
    return {name: bool(forced and policy) for name, forced, policy in rows if name not in OPEN_TABLES}


async def apply_lock(database_url: str) -> list[str]:
    """Lock all client tables in one transaction. Safe to repeat. Returns the tables it changed."""
    import psycopg
    from psycopg import sql

    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        todo = [name for name, locked in (await _client_tables(conn)).items() if not locked]
        for name in todo:
            table = sql.Identifier(name)
            await conn.execute(sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS org_id TEXT").format(table))
            await conn.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN org_id SET DEFAULT " + _OWNER).format(table))
            await conn.execute(sql.SQL("UPDATE {} SET org_id = 'default' WHERE org_id IS NULL").format(table)
                               if name != "access_audit" else "SELECT 1")
            await conn.execute(sql.SQL("DROP POLICY IF EXISTS one_org ON {}").format(table))
            await conn.execute(sql.SQL(f"CREATE POLICY one_org ON {{}} USING ({_RULE}) WITH CHECK ({_RULE})").format(table))
            await conn.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY").format(table))
        await conn.execute("CREATE INDEX IF NOT EXISTS traces_org_time_idx ON traces (org_id, started_at)")
    return todo


async def problems(conn: Any) -> list[str]:
    """Why this connection must not serve clients. Empty when the lock holds."""
    role = await (await conn.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")).fetchone()
    found = ["the database role ignores row-level security; use a role without SUPERUSER and BYPASSRLS"] if role[0] else []
    unlocked = [name for name, locked in (await _client_tables(conn)).items() if not locked]
    return [*found, *([f"tables without a lock: {', '.join(unlocked)}; run python -m sahay.store.lock"] if unlocked else [])]


async def verify(pool: Any) -> None:
    """Stop a live start when one client could read another's rows."""
    async with pool.connection() as conn:
        if found := await problems(conn):
            raise RuntimeError("the database is not safe for clients: " + "; ".join(found))


async def _main() -> None:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from .checkpoint import setup_checkpointer

    settings = get_settings()
    if not settings.database_url or not settings.platform_live:
        raise SystemExit("Set SAHAY_DATABASE_URL to the live database and SAHAY_PLATFORM_LIVE=true. Never lock the demo database.")
    async with AsyncPostgresSaver.from_conn_string(settings.database_url) as saver:
        await setup_checkpointer(settings.database_url, saver)
    changed = await apply_lock(settings.database_url)
    print(f"locked {len(changed)} table(s)")


if __name__ == "__main__":
    asyncio.run(_main())
