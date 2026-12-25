"""Delete everything a client has when it leaves: people, chats, records of use, documents, connections and their keys.

    SAHAY_PLATFORM_LIVE=true python -m sahay.tenancy.remove_org c-0123456789ab --name "City Hospital"

Both the id and the name must match, because this cannot be undone. The rows go in one transaction. A chat that
was already running can still write a row afterwards, so the command waits and deletes again until nothing is left.
Backups keep the rows until each backup expires; see docs/11-platform/operations.md.
"""

from __future__ import annotations

import argparse
import asyncio
from typing import Any

from ..config import Settings, get_settings
from ..store import lock
from ..store.pool import create_pool
from ..store.tenant import org_scope
from . import live

_REFERENCED = "SELECT DISTINCT confrelid::regclass::text FROM pg_constraint WHERE contype = 'f'"


async def _delete_once(pool: Any, org_id: str) -> dict[str, int]:
    from psycopg import sql

    gone: dict[str, int] = {}
    with org_scope(org_id):
        async with pool.connection() as conn:
            if found := await lock.problems(conn):  # without the lock a row could belong to nobody
                raise RuntimeError("the database is not safe for clients: " + "; ".join(found))
            parents = {name for (name,) in await (await conn.execute(_REFERENCED)).fetchall()}
            tables = sorted(await lock.client_tables(conn), key=lambda name: (name in parents, name))
            await conn.execute("SELECT set_config('sahay.audit_maintenance', 'on', true)")  # the access list goes too
            gone["llm_usage"] = (await conn.execute("DELETE FROM llm_usage WHERE subject IN (SELECT sub FROM org_people WHERE org_id = %s)",
                                                    (org_id,))).rowcount
            for name in tables:
                cur = await conn.execute(sql.SQL("DELETE FROM {} WHERE org_id = %s").format(sql.Identifier(name)), (org_id,))
                gone[name] = cur.rowcount
    return {name: count for name, count in gone.items() if count}


async def _clear_cache(redis: Any, org_id: str) -> int:
    keys = [key async for key in redis.scan_iter(match=f"sahay:sc:{org_id}:*", count=500)]
    return int(await redis.delete(*keys)) if keys else 0


async def remove(pool: Any, org_id: str, *, settle_s: float, redis: Any = None) -> dict[str, int]:
    """Delete until a pass finds nothing. Returns the number of rows for each table."""
    if not live.is_live(org_id):
        raise ValueError("only a live client can be removed")
    total = await _delete_once(pool, org_id)
    for _ in range(5):
        await asyncio.sleep(settle_s)
        late = await _delete_once(pool, org_id)
        if redis is not None and (cached := await _clear_cache(redis, org_id)):
            total["cached answers"] = total.get("cached answers", 0) + cached
        if not late:
            return total
        total = {name: total.get(name, 0) + late.get(name, 0) for name in total | late}
    raise RuntimeError("new rows still arrive for this client; stop the API and run this again")


async def run(s: Settings, org_id: str, name: str) -> dict[str, int]:
    from ..store.sql import PostgresSql

    pool = create_pool(s)
    await pool.open(wait=True)
    redis = None
    try:
        with org_scope(org_id):
            org = await live.get(PostgresSql(pool), org_id)
        if org is None or org.name != name:
            raise SystemExit("No live client has this id and this name. Nothing was deleted.")
        if s.redis_url:
            from redis.asyncio import from_url

            redis = from_url(s.redis_url, decode_responses=True)
        return await remove(pool, org_id, settle_s=s.edge_timeout_s, redis=redis)
    finally:
        if redis is not None:
            await redis.aclose()
        await pool.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("org_id")
    parser.add_argument("--name", required=True, help="the exact name of the client, as a second check")
    args = parser.parse_args()
    s = get_settings()
    if not s.platform_live or not s.database_url:
        raise SystemExit("Set SAHAY_PLATFORM_LIVE=true and SAHAY_DATABASE_URL to the live database.")
    for table, count in sorted(asyncio.run(run(s, args.org_id, args.name)).items()):
        print(f"{table}: {count}")
    print("The client is deleted. Older backups still hold its rows until they expire.")


if __name__ == "__main__":
    main()
