"""Small jobs that the worker runs in production, and the API process in dev."""

from __future__ import annotations

import time
from typing import Any

from ..reports import links
from ..store.sql import SqlBackend
from ..store.tenant import every_org
from . import schedules

JOBS_EVERY_S = 120.0


async def run_once(deps: Any, email: Any, settings: Any) -> bool:
    if deps.sql is None or deps.clients is None:  # no live clients on this server
        return False
    ran = await schedules.run_due(deps, email, settings)
    await tidy(deps.sql)
    return bool(ran)


async def tidy(sql: SqlBackend) -> None:
    now = time.time()
    with every_org():
        await links.purge_old(sql)
        await sql.execute("domain", "DELETE FROM app_sign_ins WHERE expires_at < ?", (now,))
        await sql.execute("domain", "DELETE FROM app_actions WHERE expires_at < ?", (now - 86_400,))
