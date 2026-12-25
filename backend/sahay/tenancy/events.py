"""What happened at a client, and who is told: the client's own systems by webhook, and staff by e-mail.

The chat never waits for this. A job looks for new requests and writes each one down once, so a crash or a second
worker cannot lose one or tell it twice. An event has an id, a kind and a time. It never holds a patient, a medicine
or a text: the receiver opens Sahay to read those.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from ..channels.email import Letter, staff_alert
from ..connections.outbound import OutboundError, check_url, outbound
from ..connections.vault import VaultError
from ..store.sql import SqlBackend, Statement, store_call
from ..store.tenant import every_org, org_scope
from . import people

log = logging.getLogger("sahay.events")
KINDS = {"care_request.created": "a care request", "refill.requested": "a refill request", "work_report.ready": "a work report"}
EVENTS_EVERY_S = 20.0
LOOK_BACK_S = 2 * 86_400.0
KEEP_S = 30 * 86_400.0
MAX_HOOKS = 3
MAX_TRIES = 8
FIRST_WAIT_S, LONGEST_WAIT_S = 60.0, 6 * 3600.0
SEND_S = 10.0
AT_ONCE = 4  # each send holds a thread; one slow address must not take them all
SECRET_PREFIX = "whsec_"
SAID = {"address": "The address is not a public HTTPS address.", "auth": "The address refused the message (401 or 403).",
        "missing": "The address does not exist (404).", "refused": "The address did not accept the message.",
        "limit": "The address asked us to slow down (429).", "unavailable": "The address did not answer.",
        "answer": "The address sent a wrong answer.", "secret": "The saved secret cannot be opened. Delete this webhook and add it again."}


class TooMany(Exception):
    pass


async def run_once(deps: Any, email: Any, settings: Any) -> bool:
    if deps.sql is None or deps.clients is None:
        return False
    sql: SqlBackend = deps.sql
    old = (time.time() - KEEP_S,)
    with every_org():
        rows = await sql.fetch("domain", "SELECT org_id, MIN(created_at) AS since FROM (SELECT org_id, created_at FROM webhooks "
                               "UNION ALL SELECT org_id, created_at FROM staff_alerts) AS listeners GROUP BY org_id", ())
        await sql.transaction("domain", [("DELETE FROM webhook_sends WHERE event_id IN (SELECT event_id FROM org_events WHERE at < ?)", old),
                                         ("DELETE FROM org_events WHERE at < ?", old)])
    for row in rows:
        with org_scope(row["org_id"]):
            try:
                await _collect(deps, row["org_id"], max(row["since"], time.time() - LOOK_BACK_S))
                await _tell_staff(sql, email, settings, row["org_id"])
            except Exception as exc:  # noqa: BLE001 - one client's problem never stops the next; the next pass tries again
                log.error("events of %s failed: %s", row["org_id"], type(exc).__name__)
    return bool(await deliver_due(deps))


# ---------------------------------------------------------------- find
def _moment(text: str) -> float:
    made = datetime.fromisoformat(text)
    return (made if made.tzinfo else made.replace(tzinfo=UTC)).timestamp()  # the server writes UTC


async def _found(deps: Any, org_id: str, since: float) -> list[tuple[str, str, bool, float]]:
    """Kind, id, urgent and time of each new thing. Nothing else is read."""
    sql: SqlBackend = deps.sql
    tickets = await store_call(deps.handoffs.since, await people.patient_accounts(sql, org_id), since)
    first = datetime.fromtimestamp(since, UTC).strftime("%Y-%m-%dT%H:%M:%S")
    refills = await sql.fetch("domain", "SELECT r.request_id, r.created_at FROM refill_requests r JOIN org_people p ON p.sub = r.user_id "
                              "WHERE p.org_id=? AND p.role='patient' AND r.created_at >= ?", (org_id, first))
    reports = await sql.fetch("domain", "SELECT report_id, created_at FROM org_reports WHERE org_id=? AND created_at >= ?", (org_id, since))
    return [*(("care_request.created", t["ticket_id"], t["reason"].startswith("emergency:"), t["created_at"]) for t in tickets),
            *(("refill.requested", r["request_id"], False, _moment(r["created_at"])) for r in refills),
            *(("work_report.ready", r["report_id"], False, r["created_at"]) for r in reports)]


async def _collect(deps: Any, org_id: str, since: float) -> None:
    sql: SqlBackend = deps.sql
    found = await _found(deps, org_id, since)
    known = {(r["kind"], r["ref"]) for r in await sql.fetch("domain", "SELECT kind, ref FROM org_events WHERE org_id=?", (org_id,))}
    hooks = await sql.fetch("domain", "SELECT hook_id, created_at FROM webhooks WHERE org_id=?", (org_id,))
    for kind, ref, urgent, at in found:
        if (kind, ref) in known:
            continue
        # The id follows from what happened, so two workers that find it together write the same row.
        event_id = "EV-" + hashlib.sha256(f"{org_id}|{kind}|{ref}".encode()).hexdigest()[:20]
        statements: list[Statement] = [(
            "INSERT INTO org_events (event_id, org_id, kind, ref, urgent, at) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING",
            (event_id, org_id, kind, ref, int(urgent), at))]
        statements += [("INSERT INTO webhook_sends (event_id, hook_id, org_id, next_at) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                        (event_id, h["hook_id"], org_id, time.time())) for h in hooks if at >= h["created_at"]]
        await sql.transaction("domain", statements)


# ---------------------------------------------------------------- staff alerts
async def _tell_staff(sql: SqlBackend, email: Any, settings: Any, org_id: str) -> None:
    events = await sql.fetch("domain", "SELECT event_id, kind, urgent, at FROM org_events WHERE org_id=? AND told=0 ORDER BY at", (org_id,))
    if not events:
        return
    readers = await sql.fetch("domain", "SELECT a.level, a.created_at, p.sub, p.person_id, p.email, p.role FROM staff_alerts a "
                              "JOIN org_people p ON p.sub = a.sub AND p.org_id = a.org_id WHERE a.org_id=?", (org_id,))
    link = f"{settings.web_public_url.rstrip('/')}/workspace?view=requests"
    for event in events:
        wanted = [r for r in readers if event["kind"] != "work_report.ready"  # a report has its own e-mail
                  and r["role"] in people.STAFF and event["at"] >= r["created_at"] and (event["urgent"] or r["level"] == "all")]
        letter = staff_alert(KINDS[event["kind"]], bool(event["urgent"]), link)
        told = [await _queued(email, r, letter, event["event_id"]) for r in wanted]
        if not all(told):
            continue  # the next pass tries again; the key stops a second e-mail to the others
        await sql.execute("domain", "UPDATE org_events SET told=1 WHERE org_id=? AND event_id=?", (org_id, event["event_id"]))


async def _queued(email: Any, reader: dict[str, Any], letter: Letter, event_id: str) -> bool:
    """False when it is worth to try again. One reader's problem never stops the others."""
    try:
        await email.send(reader["email"], letter, kind="staff_alert", user_id=reader["sub"], dedupe_key=f"alert:{event_id}:{reader['person_id']}")
    except ValueError:
        log.error("an alert has no usable address: %s", reader["person_id"])
    except Exception as exc:  # noqa: BLE001 - the queue can be down for a moment
        log.error("an alert was not queued: %s", type(exc).__name__)
        return False
    return True


async def alert_level(sql: SqlBackend, org_id: str, sub: str) -> str:
    rows = await sql.fetch("domain", "SELECT level FROM staff_alerts WHERE org_id=? AND sub=?", (org_id, sub))
    return rows[0]["level"] if rows else "off"


async def set_alerts(sql: SqlBackend, org_id: str, sub: str, level: str) -> None:
    if level == "off":
        await sql.execute("domain", "DELETE FROM staff_alerts WHERE org_id=? AND sub=?", (org_id, sub))
        return
    await sql.execute("domain", "INSERT INTO staff_alerts (org_id, sub, level, created_at) VALUES (?,?,?,?) "
                      "ON CONFLICT (org_id, sub) DO UPDATE SET level=excluded.level", (org_id, sub, level, time.time()))


# ---------------------------------------------------------------- webhooks
async def hooks_of(sql: SqlBackend, org_id: str) -> list[dict[str, Any]]:
    """Each webhook with its last message. The secret is never read back."""
    rows = await sql.fetch("domain", "SELECT hook_id, url, created_at FROM webhooks WHERE org_id=? ORDER BY created_at", (org_id,))
    out = []
    for row in rows:
        last = await sql.fetch("domain", "SELECT s.status, s.detail, s.tries, e.kind, e.at FROM webhook_sends s JOIN org_events e "
                               "ON e.event_id = s.event_id WHERE s.org_id=? AND s.hook_id=? ORDER BY e.at DESC LIMIT 1", (org_id, row["hook_id"]))
        out.append({**row, "last": last[0] if last else None})
    return out


async def add_hook(sql: SqlBackend, vault: Any, org_id: str, sub: str, url: str) -> dict[str, str]:
    """Returns the signing secret once. Raises OutboundError for an address that cannot be used."""
    url = check_url(url)
    if len(await hooks_of(sql, org_id)) >= MAX_HOOKS:
        raise TooMany
    hook_id, secret = "WH-" + uuid.uuid4().hex[:12], SECRET_PREFIX + base64.b64encode(secrets.token_bytes(32)).decode()
    await sql.execute("domain", "INSERT INTO webhooks (hook_id, org_id, url, secret, created_by, created_at) VALUES (?,?,?,?,?,?)",
                      (hook_id, org_id, url, vault.seal(org_id, hook_id, secret), sub, time.time()))
    return {"hook_id": hook_id, "secret": secret}


async def remove_hook(sql: SqlBackend, org_id: str, hook_id: str) -> bool:
    counts = await sql.transaction("domain", [("DELETE FROM webhook_sends WHERE org_id=? AND hook_id=?", (org_id, hook_id)),
                                              ("DELETE FROM webhooks WHERE org_id=? AND hook_id=?", (org_id, hook_id))])
    return counts[1] == 1


def signed(secret: str, message_id: str, at: int, body: bytes) -> dict[str, str]:
    """The headers of the Standard Webhooks format, so a client can check them with a ready library."""
    key = base64.b64decode(secret.removeprefix(SECRET_PREFIX))
    mark = base64.b64encode(hmac.new(key, f"{message_id}.{at}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"webhook-id": message_id, "webhook-timestamp": str(at), "webhook-signature": f"v1,{mark}", "Content-Type": "application/json"}


async def send(vault: Any, hook: dict[str, Any], event: dict[str, Any]) -> str:
    """Send one message. Returns "" when the address took it, or the kind of the problem."""
    try:
        secret = vault.open(hook["org_id"], hook["hook_id"], hook["secret"])
    except VaultError:
        return "secret"
    body = json.dumps({"type": event["kind"], "timestamp": datetime.fromtimestamp(event["at"], UTC).isoformat(timespec="seconds"),
                       "data": {"id": event["ref"], "urgent": bool(event["urgent"]), "organisation": hook["org_id"]}}).encode()
    headers = signed(secret, event["event_id"], int(time.time()), body)

    def post() -> None:  # the time starts here, in the thread, not while the message waits for one
        outbound().post(hook["url"], body, key=(hook["hook_id"], 1), deadline=time.monotonic() + SEND_S, headers=headers)

    try:
        await asyncio.to_thread(post)
    except OutboundError as exc:
        return exc.kind
    return ""


async def test_message(sql: SqlBackend, vault: Any, org_id: str, hook_id: str) -> str | None:
    """None when there is no such webhook."""
    rows = await sql.fetch("domain", "SELECT hook_id, org_id, url, secret FROM webhooks WHERE org_id=? AND hook_id=?", (org_id, hook_id))
    if not rows:
        return None
    return await send(vault, rows[0], {"event_id": "EV-test-" + uuid.uuid4().hex[:8], "kind": "test", "ref": "test", "urgent": 0, "at": time.time()})


async def deliver_due(deps: Any) -> int:
    sql: SqlBackend = deps.sql
    with every_org():
        due = await sql.fetch(
            "domain", "SELECT s.event_id, s.hook_id, s.org_id, s.tries, w.url, w.secret, e.kind, e.ref, e.urgent, e.at FROM webhook_sends s "
            "JOIN webhooks w ON w.hook_id = s.hook_id JOIN org_events e ON e.event_id = s.event_id "
            "WHERE s.status='waiting' AND s.next_at <= ? ORDER BY s.next_at LIMIT 50", (time.time(),))
    free = asyncio.Semaphore(AT_ONCE)

    async def one(row: dict[str, Any]) -> None:
        async with free:
            await _deliver(deps, row)

    done = await asyncio.gather(*(one(row) for row in due), return_exceptions=True)
    for problem in (x for x in done if isinstance(x, BaseException)):
        log.error("a webhook could not be handled: %s", type(problem).__name__)
    return len(due)


async def _deliver(deps: Any, row: dict[str, Any]) -> None:
    sql: SqlBackend = deps.sql
    mine = (row["event_id"], row["hook_id"])
    tries = row["tries"] + 1
    wait = min(FIRST_WAIT_S * 2 ** row["tries"], LONGEST_WAIT_S)
    with org_scope(row["org_id"]):
        if not await sql.execute("domain", "UPDATE webhook_sends SET tries=?, next_at=? WHERE event_id=? AND hook_id=? AND tries=? AND status='waiting'",
                                 (tries, time.time() + wait, *mine, row["tries"])):
            return  # another worker has it
        problem = await send(deps.clients.vault, row, row)
        status = "sent" if not problem else "failed" if tries >= MAX_TRIES else "waiting"
        await sql.execute("domain", "UPDATE webhook_sends SET status=?, detail=?, done_at=? WHERE event_id=? AND hook_id=?",
                          (status, SAID.get(problem, ""), time.time() if status != "waiting" else None, *mine))
