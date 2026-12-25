"""One staff member signs in to one app. The token is sealed for that person and that connection.

A sign-in can be finished once, within ten minutes, by the same person who started it. A token never goes to the
browser, to the model, to a log or to an export.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import time
from typing import Any
from urllib.parse import quote, urlencode

from ..store import access_audit
from ..store.sql import SqlBackend, Statement
from .apps import APPS, App
from .outbound import OutboundError, outbound
from .store import Connection
from .vault import Vault, VaultError

log = logging.getLogger("sahay.connections")
SIGN_IN_S, CALL_S = 600, 15.0
EARLY_S = 90.0  # refresh this long before the end
REFRESH_S = 25.0  # one refresh at a time; another request waits this long at most
ANSWERS = frozenset({200, 201, 400, 401})  # an OAuth refusal has a reason in its body


class SignInError(Exception):
    """The text is ours and safe to show."""


AGAIN = "Sign in to this app again."


def may_write(conn: Connection) -> bool:
    return conn.config.get("access") == "write"


def audit(sub: str, conn: Connection, action: str, reason: str = "") -> Statement:
    return access_audit.INSERT, access_audit.event(actor=sub, subject=conn.connection_id, action=f"app.{action}", scope="apps",
                                                   outcome="allowed", reason=reason or conn.provider)


def _hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


def _box(conn: Connection, sub: str) -> str:
    return f"{conn.connection_id}:{sub}"


async def start(sql: SqlBackend, vault: Vault, conn: Connection, sub: str, redirect_uri: str) -> str:
    """The address of the app's own sign-in page."""
    app, state, verifier = APPS[conn.provider], secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    await sql.transaction("domain", [
        ("DELETE FROM app_sign_ins WHERE org_id=? AND sub=? AND connection_id=?", (conn.org_id, sub, conn.connection_id)),
        ("INSERT INTO app_sign_ins (state_hash, org_id, sub, connection_id, sealed, expires_at) VALUES (?,?,?,?,?,?)",
         (_hash(state), conn.org_id, sub, conn.connection_id, vault.seal(conn.org_id, _box(conn, sub), verifier), time.time() + SIGN_IN_S)),
    ])
    asks = {"response_type": "code", "client_id": conn.config["client_id"], "redirect_uri": redirect_uri, "state": state,
            "scope": " ".join(app.wanted(may_write(conn))), **app.extra}
    if app.pkce:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        asks |= {"code_challenge": challenge, "code_challenge_method": "S256"}
    return f"{app.authorize_url}?{urlencode(asks)}"


async def claim(sql: SqlBackend, org_id: str, sub: str, state: str) -> tuple[str, str]:
    """The connection and the sealed verifier of this sign-in. The delete lets only one request use it."""
    key = (_hash(state), org_id, sub, time.time())
    where = "state_hash=? AND org_id=? AND sub=? AND expires_at > ?"
    rows = await sql.fetch("domain", f"SELECT connection_id, sealed FROM app_sign_ins WHERE {where}", key)
    if not rows or not await sql.execute("domain", f"DELETE FROM app_sign_ins WHERE {where}", key):
        raise SignInError("This sign-in is too old or was started by another person. Start it again.")
    return rows[0]["connection_id"], rows[0]["sealed"]


def exchange(app: App, client_id: str, secret: str, form: dict[str, str], key: tuple[str, int]) -> dict[str, Any]:
    """One call to the token address. A refusal is returned as {"error": …}; both Slack and Google name it so."""
    basic = base64.b64encode(f"{quote(client_id, safe='')}:{quote(secret, safe='')}".encode()).decode()
    body = outbound().request("POST", app.token_url, key=key, deadline=time.monotonic() + CALL_S, form=form,
                              headers={"Authorization": f"Basic {basic}"}, statuses=ANSWERS).body
    if not isinstance(body, dict):
        raise OutboundError("answer")
    return body


async def finish(sql: SqlBackend, vault: Vault, conn: Connection, sub: str, sealed_verifier: str, code: str, redirect_uri: str) -> None:
    app = APPS[conn.provider]
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri}
    if app.pkce:
        form["code_verifier"] = vault.open(conn.org_id, _box(conn, sub), sealed_verifier)
    body = await asyncio.to_thread(exchange, app, conn.config["client_id"], _secret(vault, conn), form, conn.key)
    if not isinstance(body.get("access_token"), str):
        raise SignInError(f"{app.name} refused the sign-in. Try again, or ask your owner to check the connection.")
    given = set(str(body.get("scope", "")).replace(",", " ").split())
    if missing := set(app.wanted(may_write(conn))) - given:
        log.info("sign-in without %d permissions", len(missing))
        raise SignInError(f"{app.name} did not get every permission. Sign in again and leave all boxes ticked.")
    await _save(sql, vault, conn, sub, body, None)
    await sql.execute("domain", *audit(sub, conn, "connect"))


def _secret(vault: Vault, conn: Connection) -> str:
    return vault.open(conn.org_id, conn.connection_id, conn.sealed)


async def _save(sql: SqlBackend, vault: Vault, conn: Connection, sub: str, body: dict[str, Any], old_refresh: str | None) -> None:
    lasts = body.get("expires_in")
    ends = time.time() + float(lasts) if isinstance(lasts, int | float) and lasts > 0 else None
    sealed = vault.seal(conn.org_id, _box(conn, sub), json.dumps({"access": body["access_token"], "refresh": body.get("refresh_token") or old_refresh}))
    if old_refresh is not None:  # only an update: a person who left meanwhile must not get a new row
        await sql.execute("domain", "UPDATE app_grants SET sealed=?, expires_at=?, refreshing_until=0 WHERE org_id=? AND sub=? AND connection_id=?",
                          (sealed, ends, conn.org_id, sub, conn.connection_id))
        return
    await sql.transaction("domain", [
        ("DELETE FROM app_grants WHERE org_id=? AND sub=? AND connection_id=?", (conn.org_id, sub, conn.connection_id)),
        ("INSERT INTO app_grants (org_id, sub, connection_id, sealed, expires_at, created_at) VALUES (?,?,?,?,?,?)",
         (conn.org_id, sub, conn.connection_id, sealed, ends, time.time()))])


async def signed_in(sql: SqlBackend, org_id: str, sub: str) -> set[str]:
    rows = await sql.fetch("domain", "SELECT connection_id FROM app_grants WHERE org_id=? AND sub=?", (org_id, sub))
    return {r["connection_id"] for r in rows}


async def _grant(sql: SqlBackend, vault: Vault, conn: Connection, sub: str) -> tuple[dict[str, str | None], float | None]:
    rows = await sql.fetch("domain", "SELECT sealed, expires_at FROM app_grants WHERE org_id=? AND sub=? AND connection_id=?",
                           (conn.org_id, sub, conn.connection_id))
    if not rows:
        raise SignInError(AGAIN)
    try:
        return json.loads(vault.open(conn.org_id, _box(conn, sub), rows[0]["sealed"])), rows[0]["expires_at"]
    except VaultError:
        raise SignInError(AGAIN) from None


async def access_token(sql: SqlBackend, vault: Vault, conn: Connection, sub: str) -> str:
    """A token that still works. Two requests at one time make one refresh, because a refresh token may work only once."""
    give_up = time.time() + REFRESH_S
    while True:
        token, ends = await _grant(sql, vault, conn, sub)
        if ends is None or ends - EARLY_S > time.time():
            return str(token["access"])
        if not token["refresh"]:
            raise SignInError(AGAIN)
        now = time.time()
        if await sql.execute("domain", "UPDATE app_grants SET refreshing_until=? WHERE org_id=? AND sub=? AND connection_id=? AND refreshing_until < ? "
                             "AND expires_at=?", (now + REFRESH_S, conn.org_id, sub, conn.connection_id, now, ends)):
            await _refresh(sql, vault, conn, sub, token["refresh"])
            continue
        if time.time() > give_up:
            raise SignInError("The app is busy. Try again in a minute.")
        await asyncio.sleep(0.3)


async def _refresh(sql: SqlBackend, vault: Vault, conn: Connection, sub: str, refresh: str) -> None:
    try:
        body = await asyncio.to_thread(exchange, APPS[conn.provider], conn.config["client_id"], _secret(vault, conn),
                                       {"grant_type": "refresh_token", "refresh_token": refresh}, conn.key)
    except OutboundError:
        await sql.execute("domain", "UPDATE app_grants SET refreshing_until=0 WHERE org_id=? AND sub=? AND connection_id=?",
                          (conn.org_id, sub, conn.connection_id))
        raise SignInError("The app did not answer. Try again in a minute.") from None
    if not isinstance(body.get("access_token"), str):
        await forget(sql, conn.org_id, sub, conn.connection_id)
        raise SignInError(AGAIN)
    await _save(sql, vault, conn, sub, body, refresh)


async def forget(sql: SqlBackend, org_id: str, sub: str, connection_id: str) -> None:
    await sql.transaction("domain", [(f"DELETE FROM {table} WHERE org_id=? AND sub=? AND connection_id=?", (org_id, sub, connection_id))
                                     for table in ("app_grants", "app_sign_ins", "app_actions")])


async def disconnect(sql: SqlBackend, vault: Vault, conn: Connection, sub: str) -> None:
    """Delete the token here first, then ask the app to end it. The delete does not depend on the app."""
    try:
        token, _ = await _grant(sql, vault, conn, sub)
    except SignInError:
        token = {}
    await forget(sql, conn.org_id, sub, conn.connection_id)
    await sql.execute("domain", *audit(sub, conn, "disconnect"))
    if token:
        await asyncio.to_thread(_revoke, APPS[conn.provider], token, conn.key)


def _revoke(app: App, token: dict[str, str | None], key: tuple[str, int]) -> None:
    best = str(token.get("refresh") or token["access"])
    how: dict[str, Any] = ({"headers": {"Authorization": f"Bearer {token['access']}"}} if app.id == "slack" else {"form": {"token": best}})
    try:
        outbound().request("POST", app.revoke_url, key=key, deadline=time.monotonic() + CALL_S, statuses=ANSWERS, **how)
    except OutboundError as exc:
        log.warning("the app did not end a token: %s", exc.kind)
