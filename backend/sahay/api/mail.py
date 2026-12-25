"""Queue one e-mail from a route and say what happened. A failed queue never undoes the work before it."""

from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import Request

from ..auth import Principal
from ..channels.email import Letter, invitation
from ..tenancy import live

EmailResult = Literal["queued", "simulated", "failed"]
log = logging.getLogger("sahay.mail")


async def send_or_say(req: Request, to: str, letter: Letter, *, kind: str, user_id: str, key: str) -> EmailResult:
    try:
        return await req.app.state.channels.email.send(to, letter, kind=kind, user_id=user_id, dedupe_key=key)
    except Exception as exc:  # noqa: BLE001 - the link exists, so staff can still hand it over
        log.error("e-mail was not queued: %s", type(exc).__name__)
        return "failed"


async def send_invitation(req: Request, p: Principal, made: dict[str, Any], to: str) -> EmailResult:
    s = req.app.state.settings
    org = await live.get(req.app.state.agent.deps.sql, p.org)
    assert org is not None  # the caller is staff of this organisation
    letter = invitation(org.name, f"{s.web_public_url.rstrip('/')}/join#{made['token']}", max(1, s.invite_ttl_s // 86_400))
    return await send_or_say(req, to, letter, kind="invitation", user_id=p.sub, key=f"invite:{made['invite_id']}")
