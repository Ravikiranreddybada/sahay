"""One settings document per visitor and organisation.

The scope is the private key of a demo visitor inside one organisation (``<visitor>-<org>``), so
an administrator's changes are seen by that visitor only. It is always read from the signed
session's account id, never from a request body.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from ..store.sql import SqlBackend
from .catalog import ACCENTS, AGENTS, DEFAULT_ORG, ORGS, Org, tools_of

_SCOPED = re.compile(r"^(?:U100[123]|viewer)-([0-9a-f]{12}-[a-z]{3,16})$")
MAX_GREETING = 160


def scope_key(visitor: str, org_id: str) -> str:
    """The demo key for a visitor in an organisation. The default organisation keeps the bare visitor."""
    return visitor if org_id == DEFAULT_ORG else f"{visitor}-{org_id}"


def scope_of(account: str) -> str | None:
    match = _SCOPED.match(account)
    return match[1] if match else None


async def _saved(sql: SqlBackend | None, scope: str | None) -> dict[str, Any]:
    if sql is None or scope is None:
        return {}
    rows = await sql.fetch("domain", "SELECT body FROM org_settings WHERE scope=?", (scope,))
    return json.loads(rows[0]["body"]) if rows else {}


def _merge(org: Org, saved: dict[str, Any]) -> dict[str, Any]:
    accent = saved.get("accent", org.accent)
    on = [a for a in saved.get("agents", org.agents) if a in AGENTS and not AGENTS[a].locked]
    return {
        "id": org.id, "name": org.name, "kind": org.kind, "city": org.city, "tagline": org.tagline,
        "accent": accent, "accent_hex": ACCENTS[accent], "greeting": saved.get("greeting") or org.greeting,
        "prompts": list(org.prompts), "customised": bool(saved),
        "agents": [{"id": a.id, "name": a.name, "summary": a.summary, "locked": a.locked,
                    "enabled": a.locked or a.id in on} for a in AGENTS.values()],
    }


def public_profile(org_id: str) -> dict[str, Any]:
    return _merge(ORGS[org_id], {})


async def load(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any]:
    """The organisation as this visitor configured it."""
    return _merge(ORGS[org_id], await _saved(sql, scope_of(account)))


async def turn_context(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any] | None:
    """What one chat turn needs to know about its organisation; None for the default one."""
    if org_id == DEFAULT_ORG:
        return None
    profile = await load(sql, account, org_id)
    on = [a["id"] for a in profile["agents"] if a["enabled"]]
    return {"id": org_id, "name": profile["name"], "kind": profile["kind"], "city": profile["city"],
            "agents": on, "tools": sorted(tools_of(on))}


async def report_template(sql: SqlBackend | None, account: str) -> dict[str, Any] | None:
    """The saved report choices of this visitor, or None for the default."""
    return (await _saved(sql, scope_of(account))).get("report")


async def save(sql: SqlBackend, account: str, org_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    """Merge the changes into the saved choices. A value of None removes that choice."""
    scope = scope_of(account)
    if scope is None:
        raise ValueError("this session has no organisation to configure")
    body = {k: v for k, v in {**await _saved(sql, scope), **changes}.items() if v is not None}
    await sql.execute(
        "domain",
        "INSERT INTO org_settings (scope, org_id, body, updated_at) VALUES (?,?,?,?) "
        "ON CONFLICT (scope) DO UPDATE SET body=excluded.body, updated_at=excluded.updated_at",
        (scope, org_id, json.dumps(body), time.time()))
    return await load(sql, account, org_id)


async def reset(sql: SqlBackend, account: str) -> None:
    await sql.execute("domain", "DELETE FROM org_settings WHERE scope=?", (scope_of(account) or "",))


async def purge_old(sql: SqlBackend, ttl_s: int) -> int:
    return await sql.execute("domain", "DELETE FROM org_settings WHERE updated_at < ?", (time.time() - ttl_s,))
