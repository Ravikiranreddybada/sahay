"""The settings of an organisation: one document per demo visitor, or one per live client.

The scope is the private key of a demo visitor inside one organisation (``<visitor>-<org>``), so
an administrator's changes are seen by that visitor only. It is always read from the signed
session's account id, never from a request body. A live client (``live.py``) has one document for
the whole organisation, in another table that no demo clean-up touches.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from ..store.sql import SqlBackend
from . import live
from .catalog import ACCENTS, AGENTS, DEFAULT_ORG, ORGS, Org, tools_of

_SCOPED = re.compile(r"^(?:U100[123]|viewer)-([0-9a-f]{12}-[a-z]{3,16})$")
MAX_GREETING = 160


def scope_key(visitor: str, org_id: str) -> str:
    """The demo key for a visitor in an organisation. The default organisation keeps the bare visitor."""
    return visitor if org_id == DEFAULT_ORG else f"{visitor}-{org_id}"


def scope_of(account: str) -> str | None:
    match = _SCOPED.match(account)
    return match[1] if match else None


async def organisation(sql: SqlBackend | None, org_id: str) -> Org:
    """One place that knows every organisation: the demo ones from code, the live ones from the database."""
    if org_id in ORGS:
        return ORGS[org_id]
    if sql is None or not live.is_live(org_id) or (org := await live.get(sql, org_id)) is None:
        raise LookupError("no such organisation")
    return org


async def _saved(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any]:
    if sql is None:
        return {}
    if live.is_live(org_id):
        return (await live.settings(sql, org_id))[0]
    if (scope := scope_of(account)) is None:
        return {}
    rows = await sql.fetch("domain", "SELECT body FROM org_settings WHERE scope=?", (scope,))
    return json.loads(rows[0]["body"]) if rows else {}


def _merge(org: Org, saved: dict[str, Any]) -> dict[str, Any]:
    accent = saved.get("accent", org.accent)
    known = {a.id: a.summary for a in AGENTS.values()}
    if live.is_live(org.id):  # an agent without a data source for live clients is not offered
        known = {a.id: live.LIVE_AGENTS.get(a.id, a.summary) for a in AGENTS.values() if a.locked or a.id in live.LIVE_AGENTS}
    on = [a for a in saved.get("agents", org.agents) if a in known and not AGENTS[a].locked]
    return {
        "id": org.id, "name": org.name, "kind": org.kind, "city": org.city, "tagline": org.tagline,
        "accent": accent, "accent_hex": ACCENTS[accent], "greeting": saved.get("greeting") or org.greeting,
        "prompts": list(org.prompts), "customised": bool(saved),
        "agents": [{"id": a.id, "name": a.name, "summary": known[a.id], "locked": a.locked,
                    "enabled": a.locked or a.id in on} for a in AGENTS.values() if a.id in known],
        "live": live.is_live(org.id),
    }


def public_profile(org_id: str) -> dict[str, Any]:
    return _merge(ORGS[org_id], {})


async def load(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any]:
    """The organisation as this visitor configured it."""
    return _merge(await organisation(sql, org_id), await _saved(sql, account, org_id))


async def turn_context(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any] | None:
    """What one chat turn needs to know about its organisation; None for the default one."""
    if org_id == DEFAULT_ORG:
        return None
    profile = await load(sql, account, org_id)
    on = [a["id"] for a in profile["agents"] if a["enabled"]]
    setup = {"setup": await live.setup_version(sql, org_id)} if sql is not None and live.is_live(org_id) else {}
    return {**setup, "id": org_id, "name": profile["name"], "kind": profile["kind"], "city": profile["city"],
            "agents": on, "tools": sorted(tools_of(on) & live.LIVE_TOOLS if live.is_live(org_id) else tools_of(on))}


async def report_template(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any] | None:
    """The saved report choices, or None for the default."""
    return (await _saved(sql, account, org_id)).get("report")


async def letterhead(sql: SqlBackend | None, account: str, org_id: str) -> dict[str, Any] | None:
    """What the organisation prints on its reports. It is never part of `load` or `turn_context`, so no model reads it."""
    return (await _saved(sql, account, org_id)).get("letterhead")


async def save(sql: SqlBackend, account: str, org_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    """Merge the changes into the saved choices. A value of None removes that choice."""
    body = {k: v for k, v in {**await _saved(sql, account, org_id), **changes}.items() if v is not None}
    if live.is_live(org_id):
        await live.save(sql, org_id, account, body)
        return await load(sql, account, org_id)
    scope = scope_of(account)
    if scope is None:
        raise ValueError("this session has no organisation to configure")
    await sql.execute(
        "domain",
        "INSERT INTO org_settings (scope, org_id, body, updated_at) VALUES (?,?,?,?) "
        "ON CONFLICT (scope) DO UPDATE SET body=excluded.body, updated_at=excluded.updated_at",
        (scope, org_id, json.dumps(body), time.time()))
    return await load(sql, account, org_id)


async def reset(sql: SqlBackend, account: str, org_id: str) -> None:
    if live.is_live(org_id):
        await live.save(sql, org_id, account, {})
        return
    await sql.execute("domain", "DELETE FROM org_settings WHERE scope=?", (scope_of(account) or "",))


async def purge_old(sql: SqlBackend, ttl_s: int) -> int:
    return await sql.execute("domain", "DELETE FROM org_settings WHERE updated_at < ?", (time.time() - ttl_s,))
