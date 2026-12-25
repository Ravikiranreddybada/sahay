"""Carries the client organisation from the hub to a tool server.

A tool server runs in its own task, or on another machine, so it cannot see the caller's context.
The hub sends the organisation as request metadata; the server restores it around the call. A model
cannot set it: it is not a tool argument, and the hub is the only caller a server accepts.
"""

from __future__ import annotations

from typing import Any

from ..store.tenant import EVERY, current_org, org_scope

META_KEY = "sahay.org"


def org_meta() -> Any:
    org = current_org()
    return {META_KEY: org} if org and org != EVERY else None


async def restore_org(ctx: Any, call_next: Any) -> Any:
    org = (ctx.meta or {}).get(META_KEY)
    with org_scope(org if isinstance(org, str) and org != EVERY else None):
        return await call_next(ctx)
