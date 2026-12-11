"""The signed-in person's account."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from fastapi import Depends, HTTPException, Request

from .. import auth
from ..auth import Principal
from ..mcp_servers import servers
from ..store import family, sandbox
from ..store.erasure import Context as ErasureContext
from ..store.erasure import erase_user
from ._handlers import FamilyIn, _agent, _demo_accounts, app


@app.get("/v1/me")
async def me(p: Principal = Depends(auth.member)) -> dict[str, Any]:
    rows = await asyncio.to_thread(servers.store().q, "SELECT name, city, plan FROM users WHERE user_id=?", (p.sub,))
    return {"user_id": p.sub, **(rows[0] if rows else {})}


async def _account_profile(req: Request, p: Principal) -> tuple[str, str]:
    """(name, city) of an email demo account; onboarding is only for those."""
    rows = await _agent(req).deps.sql.fetch("domain", "SELECT name, city FROM demo_accounts WHERE id=?", (p.sub,))
    if not rows or not req.app.state.settings.dev_login:
        raise HTTPException(400, "Sample records and family can be added to an email account only.")
    return rows[0]["name"], rows[0]["city"]


@app.post("/v1/me/sample-records")
async def add_sample(req: Request, p: Principal = Depends(auth.member)) -> dict[str, bool]:
    name, city = await _account_profile(req, p)
    try:
        await family.add_sample_records(_agent(req).deps.sql, p.sub, name, city)
    except family.FamilyError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    return {"added": True}


@app.post("/v1/me/family")
async def add_family(body: FamilyIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, str]:
    name, city = await _account_profile(req, p)
    try:
        return await family.add_family_member(_agent(req).deps.sql, p.sub, name, city, member=body.name.strip(),
                                              relation=body.relation, born=body.born)
    except family.FamilyError as exc:
        raise HTTPException(exc.status, exc.message) from exc


@app.delete("/v1/me/account")
async def delete_account(req: Request, p: Principal = Depends(auth.recent_member)) -> dict[str, Any]:
    """Close an email account: conversations, records, uploads, then the name, email and password."""
    if not re.fullmatch(r"M\d{6}", p.sub):
        raise HTTPException(400, "This is a shared demo family, not an account. Its copy is removed automatically.")
    agent = _agent(req)
    outcome = await erase_user(ErasureContext(p.sub, agent), attempts=req.app.state.settings.erasure_attempts)
    if not outcome["complete"]:
        raise HTTPException(503, "Some data could not be deleted, so the account was kept. Please try again.")
    await sandbox.purge_domain(agent.deps.sql, p.sub)
    deleted = await _demo_accounts(req).delete(p.sub)
    await auth.revoke_subject(getattr(req.app.state, "redis", None), p.sub,
                              time.time() + req.app.state.settings.token_ttl_s, agent.deps.sql)
    return {"deleted": deleted, **outcome}


# ------------------------------------------------------------------------------- chat (member)
