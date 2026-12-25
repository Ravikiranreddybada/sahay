"""Move every saved secret to the newest key: ``python -m sahay.connections.rotate``.

1. Put the new key first in SAHAY_CONNECTION_KEYS and restart. 2. Run this. 3. Remove the old key and restart.
"""

from __future__ import annotations

import asyncio

from ..config import get_settings
from ..store.pool import create_pool
from ..store.sql import PostgresSql, SqlBackend, SqliteSql
from ..store.tenant import every_org
from .vault import Vault


async def rotate_all(sql: SqlBackend, vault: Vault) -> int:
    with every_org():
        fresh = []
        for table, name in (("org_connections", "connection_id"), ("webhooks", "hook_id")):
            rows = await sql.fetch("domain", f"SELECT {name} AS id, secret FROM {table} WHERE secret <> ''")
            # The old text is part of the condition, so a key that was replaced meanwhile is left alone.
            fresh += [(f"UPDATE {table} SET secret=? WHERE {name}=? AND secret=?", (vault.rotate(r["secret"]), r["id"], r["secret"]))
                      for r in rows]  # all must open first
        if fresh:
            await sql.transaction("domain", fresh)
    return len(fresh)


async def _main() -> None:
    s = get_settings()
    if not s.platform_live or not s.connection_keys:
        raise SystemExit("Set SAHAY_PLATFORM_LIVE=true and SAHAY_CONNECTION_KEYS.")
    if not s.database_url:
        print(f"moved {await rotate_all(SqliteSql({'domain': s.data_dir / 'domain.sqlite'}), Vault.from_settings(s))} secret(s)")
        return
    pool = create_pool(s)
    await pool.open(wait=True)
    try:
        print(f"moved {await rotate_all(PostgresSql(pool), Vault.from_settings(s))} secret(s)")
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(_main())
