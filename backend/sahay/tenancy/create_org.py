"""Create a live client and the invitation for its first owner. No deploy is needed.

    SAHAY_PLATFORM_LIVE=true python -m sahay.tenancy.create_org --name "City Hospital" --kind hospital --city Pune \\
        --owner-email owner@example.com --owner-name "First Owner"
"""

from __future__ import annotations

import argparse
import asyncio

from ..config import get_settings
from ..mcp_servers.store import DomainStore
from ..store.pool import create_pool
from ..store.sql import PostgresSql, SqlBackend, SqliteSql
from ..store.tenant import org_scope
from . import live, people


async def create(sql: SqlBackend, args: argparse.Namespace, ttl_s: int) -> tuple[str, str]:
    with org_scope("*"):
        org = await live.create(sql, name=args.name, kind=args.kind, city=args.city)
    with org_scope(org.id):
        made = await people.invite(sql, org_id=org.id, actor="platform", email=args.owner_email.strip().casefold(),
                                   name=args.owner_name.strip(), role="owner", patient_id=None, ttl_s=ttl_s)
    return org.id, made["token"]


async def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--kind", required=True, choices=live.KINDS)
    parser.add_argument("--city", required=True)
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--owner-name", required=True)
    args = parser.parse_args()
    s = get_settings()
    if not s.platform_live:
        raise SystemExit("Set SAHAY_PLATFORM_LIVE=true. A client never goes into the demo database.")
    if s.database_url:
        pool = create_pool(s)
        await pool.open(wait=True)
        try:
            org_id, token = await create(PostgresSql(pool), args, s.invite_ttl_s)
        finally:
            await pool.close()
    else:
        DomainStore(s.domain_db, reseed_stale=False).db.close()  # makes the tables on a laptop
        org_id, token = await create(SqliteSql({"domain": s.domain_db}), args, s.invite_ttl_s)
    print(f"client {org_id}\nowner link: {s.web_public_url.rstrip('/')}/join#{token}\nSend this link to the owner only. It works once.")


if __name__ == "__main__":
    asyncio.run(_main())
