"""One registry of every store that holds something keyed to a member, for erase and export.

`erase_user` runs every registered store, reports each outcome, retries a failing store, and
queues whatever still failed so the worker tries again. Nothing is swallowed: a store that
could not be erased is reported as `failed`, and `complete` is false.

"Erase" removes conversation data. Records that have to survive (orders, claims, medical
records, consent receipts, emergency tickets, disclaimer acceptances) are reported as
`retained` with the reason. A new member-keyed table must be added to a store here.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from . import access_audit
from .sql import SqlBackend, store_call

log = logging.getLogger("sahay.erasure")


@dataclass
class StoreReport:
    store: str
    status: str  # erased | retained | failed
    count: int = 0
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Context:
    user_id: str
    agent: Any

    @property
    def sql(self) -> SqlBackend:
        return self.agent.deps.sql

    @property
    def traces(self) -> Any:
        return self.agent.deps.traces

    async def phones(self) -> list[str]:
        found: set[str] = set()
        for table in ("users", "whatsapp_links"):
            if await self.sql.table_exists("domain", table):
                rows = await self.sql.fetch("domain", f"SELECT phone FROM {table} WHERE user_id=?", (self.user_id,))
                found.update(row["phone"] for row in rows if row["phone"])
        return sorted(found)


class UserStore:
    """One place member data lives. `erase` returns a report; raising marks it failed."""

    name = ""
    retention_reason = "required record"

    async def erase(self, ctx: Context) -> StoreReport:
        """Default for records that must survive: keep them and say why."""
        return StoreReport(self.name, "retained", 0, "kept: " + self.retention_reason)

    async def export(self, ctx: Context) -> Any:
        return []


async def _rows(ctx: Context, db: str, table: str, sql: str, args: tuple[Any, ...]) -> list[dict[str, Any]]:
    if not await ctx.sql.table_exists(db, table):
        return []
    return await ctx.sql.fetch(db, sql, args)


def _like_prefix(prefix: str) -> str:
    return prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def checkpoint_thread_keys(ctx: Context) -> set[str]:
    """This member's conversation keys, read from the checkpoint store itself, so a thread
    that never produced a trace is still found."""
    saver = ctx.agent.graph.checkpointer
    prefix = ctx.agent.thread_key(ctx.user_id, "")
    memory = getattr(saver, "storage", None)
    if memory is not None:  # InMemorySaver
        return {key for key in list(memory) if key.startswith(prefix)}
    query = "SELECT DISTINCT thread_id FROM checkpoints WHERE thread_id LIKE ? ESCAPE '\\'"
    if ctx.sql.dialect == "postgres":
        rows = await ctx.sql.fetch("checkpoints", query, (_like_prefix(prefix),))
        return {row["thread_id"] for row in rows}
    await saver.setup()
    async with saver.lock, saver.conn.execute(query, (_like_prefix(prefix),)) as cursor:
        return {row[0] for row in await cursor.fetchall()}


class Conversations(UserStore):
    name = "conversation_checkpoints"

    async def _thread_keys(self, ctx: Context) -> set[str]:
        keys = await checkpoint_thread_keys(ctx)
        traced = await store_call(ctx.traces.threads_of, ctx.user_id)
        return keys | {ctx.agent.thread_key(ctx.user_id, thread) for thread in traced}

    async def erase(self, ctx: Context) -> StoreReport:
        done, failed = 0, 0
        for key in sorted(await self._thread_keys(ctx)):
            try:
                await ctx.agent.graph.checkpointer.adelete_thread(key)
                done += 1
            except Exception as exc:  # noqa: BLE001 - try the other threads, then report
                log.error("checkpoint delete failed: %s", type(exc).__name__)
                failed += 1
        if failed:
            return StoreReport(self.name, "failed", done, f"{failed} thread(s) could not be deleted")
        return StoreReport(self.name, "erased", done)

    async def export(self, ctx: Context) -> Any:
        prefix = ctx.agent.thread_key(ctx.user_id, "")
        threads = sorted(key[len(prefix):] for key in await self._thread_keys(ctx) if key.startswith(prefix))
        return [await ctx.agent.thread(ctx.user_id, thread) for thread in threads]


class Traces(UserStore):
    name = "traces_and_feedback"

    async def erase(self, ctx: Context) -> StoreReport:
        return StoreReport(self.name, "erased", await store_call(ctx.traces.delete_user, ctx.user_id))

    async def export(self, ctx: Context) -> Any:
        traces = await _rows(ctx, "traces", "traces",
                             "SELECT trace_id, thread_id, query, started_at, intent FROM traces WHERE user_id=? "
                             "ORDER BY started_at", (ctx.user_id,))
        feedback = await _rows(ctx, "traces", "feedback",
                               "SELECT f.trace_id, f.rating, f.comment, f.created_at FROM feedback f JOIN traces t "
                               "ON t.trace_id=f.trace_id WHERE t.user_id=?", (ctx.user_id,))
        return {"traces": traces, "feedback": feedback}


class Handoffs(UserStore):
    name = "handoffs"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("handoffs", "handoffs"):
            return StoreReport(self.name, "erased")
        erased = await ctx.sql.execute(
            "handoffs", "DELETE FROM handoffs WHERE user_id=? AND substr(reason, 1, 10) <> 'emergency:'", (ctx.user_id,))
        kept = await ctx.sql.fetch("handoffs", "SELECT COUNT(*) AS n FROM handoffs WHERE user_id=?", (ctx.user_id,))
        retained = int(kept[0]["n"])
        detail = f"{retained} emergency ticket(s) stay with care operations" if retained else None
        return StoreReport(self.name, "erased", erased, detail)

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "handoffs", "handoffs",
                           "SELECT ticket_id, thread_id, priority, reason, packet, status, created_at FROM handoffs "
                           "WHERE user_id=? ORDER BY created_at", (ctx.user_id,))


class OutboundMessages(UserStore):
    name = "outbox"

    @staticmethod
    async def _where(ctx: Context) -> tuple[str, tuple[Any, ...]]:
        phones = await ctx.phones()
        clause = "user_id=?"
        if phones:
            clause += f" OR recipient IN ({','.join('?' for _ in phones)})"
        return clause, (ctx.user_id, *phones)

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("channels", "outbox"):
            return StoreReport(self.name, "erased")
        clause, args = await self._where(ctx)
        return StoreReport(self.name, "erased",
                           await ctx.sql.execute("channels", f"DELETE FROM outbox WHERE {clause}", args))

    async def export(self, ctx: Context) -> Any:
        clause, args = await self._where(ctx)
        return await _rows(ctx, "channels", "outbox",
                           f"SELECT id, channel, kind, body, status, created_at FROM outbox WHERE {clause} "
                           "ORDER BY created_at", args)


class InboundMessages(UserStore):
    """Postgres intake queue and its message-id dedupe rows (dev SQLite has no queue)."""

    name = "inbound_messages"

    async def erase(self, ctx: Context) -> StoreReport:
        phones = await ctx.phones()
        if not phones or not await ctx.sql.table_exists("channels", "whatsapp_inbound_jobs"):
            return StoreReport(self.name, "erased")
        marks = ",".join("?" for _ in phones)
        counts = await ctx.sql.transaction("channels", [
            (f"DELETE FROM inbound_seen WHERE msg_id IN (SELECT msg_id FROM whatsapp_inbound_jobs WHERE phone IN ({marks}))",
             phones),
            (f"DELETE FROM whatsapp_inbound_jobs WHERE phone IN ({marks})", phones),
        ])
        return StoreReport(self.name, "erased", counts[1])

    async def export(self, ctx: Context) -> Any:
        phones = await ctx.phones()
        if not phones:
            return []
        marks = ",".join("?" for _ in phones)
        return await _rows(ctx, "channels", "whatsapp_inbound_jobs",
                           f"SELECT body, status, created_at FROM whatsapp_inbound_jobs WHERE phone IN ({marks}) "
                           "ORDER BY created_at", tuple(phones))


class WriteReplays(UserStore):
    name = "idempotency_results"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "idempotency_owners"):
            return StoreReport(self.name, "erased")
        counts = await ctx.sql.transaction("domain", [
            ("DELETE FROM idempotency WHERE key IN (SELECT key FROM idempotency_owners WHERE user_id=?)", (ctx.user_id,)),
            ("DELETE FROM idempotency_owners WHERE user_id=?", (ctx.user_id,)),
        ])
        return StoreReport(self.name, "erased", counts[0],
                           "results saved before ownership was recorded are removed by retention")

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "idempotency_owners",
                           "SELECT i.result, i.created_at FROM idempotency i JOIN idempotency_owners o ON o.key=i.key "
                           "WHERE o.user_id=?", (ctx.user_id,))


class ReminderHistory(UserStore):
    name = "reminder_log"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "reminder_log"):
            return StoreReport(self.name, "erased")
        count = await ctx.sql.execute(
            "domain", "UPDATE reminder_log SET user_id='', child_id='', vaccine='' WHERE user_id=?", (ctx.user_id,))
        return StoreReport(self.name, "erased", count,
                           "identifiers removed; an opaque key stays so a reminder is not sent twice")

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "reminder_log",
                           "SELECT child_id, vaccine, due_date, offset_days, sent_at FROM reminder_log WHERE user_id=?",
                           (ctx.user_id,))


class WhatsAppState(UserStore):
    name = "whatsapp_pending_codes"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "whatsapp_link_codes"):
            return StoreReport(self.name, "erased")
        counts = await ctx.sql.transaction("domain", [
            ("DELETE FROM whatsapp_link_codes WHERE user_id=?", (ctx.user_id,)),
            ("DELETE FROM whatsapp_confirm_nonces WHERE user_id=?", (ctx.user_id,)),
        ])
        return StoreReport(self.name, "erased", sum(counts), "the verified number stays linked until you unlink it")

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "whatsapp_links",
                           "SELECT phone, verified_at FROM whatsapp_links WHERE user_id=?", (ctx.user_id,))


class AccessAudit(UserStore):
    name = "access_audit"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "access_audit"):
            return StoreReport(self.name, "erased")
        members = await _rows(ctx, "domain", "members", "SELECT member_id FROM members WHERE account_user_id=?",
                              (ctx.user_id,))
        identifiers = sorted({ctx.user_id, *(row["member_id"] for row in members)})
        settings = ctx.agent.deps.settings
        key = settings.audit_pseudonym_key or "audit|" + settings.auth_secret
        count = await access_audit.pseudonymise(ctx.sql, identifiers, key)
        return StoreReport(self.name, "erased", count, "pseudonymised; the access events stay")

    async def export(self, ctx: Context) -> Any:
        if not await ctx.sql.table_exists("domain", "access_audit"):
            return []
        return await access_audit.export(ctx.sql, ctx.user_id)


class ConsentRecords(UserStore):
    name = "consent_receipts"
    retention_reason = "proof of what was consented to and when"

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "consent_receipts",
                           "SELECT receipt_id, consent_id, member_id, action, scopes, wording_version, channel, "
                           "created_at FROM consent_receipts WHERE grantee_user_id=? ORDER BY created_at", (ctx.user_id,))


class Disclaimers(UserStore):
    name = "disclaimer_acceptances"
    retention_reason = "proof of which notice you accepted"

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "disclaimer_acceptances",
                           "SELECT wording_version, accepted_at FROM disclaimer_acceptances WHERE user_id=?",
                           (ctx.user_id,))


class McpConnections(UserStore):
    """Outside apps the person connected, and any code still waiting to be exchanged."""

    name = "mcp_connections"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "mcp_tokens"):
            return StoreReport(self.name, "erased", 0)
        counts = await ctx.sql.transaction("domain", [("DELETE FROM mcp_codes WHERE user_id=?", (ctx.user_id,)),
                                                      ("DELETE FROM mcp_tokens WHERE user_id=?", (ctx.user_id,))])
        return StoreReport(self.name, "erased", sum(counts))

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "mcp_tokens",
                           "SELECT t.scopes, t.created_at, t.expires_at, c.info FROM mcp_tokens t JOIN mcp_clients c "
                           "ON c.client_id=t.client_id WHERE t.user_id=? AND t.kind='refresh'", (ctx.user_id,))


class MedicineReminders(UserStore):
    """Reminder times the person chose, and what they marked as taken or skipped."""

    name = "medicine_reminders"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "med_schedules"):
            return StoreReport(self.name, "erased", 0)
        counts = await ctx.sql.transaction("domain", [("DELETE FROM med_doses WHERE user_id=?", (ctx.user_id,)),
                                                      ("DELETE FROM med_schedules WHERE user_id=?", (ctx.user_id,))])
        return StoreReport(self.name, "erased", sum(counts))

    async def export(self, ctx: Context) -> Any:
        return {"schedules": await _rows(ctx, "domain", "med_schedules",
                                         "SELECT member, medicine, times, refill_on, created_at FROM med_schedules WHERE user_id=?",
                                         (ctx.user_id,)),
                "doses": await _rows(ctx, "domain", "med_doses",
                                     "SELECT schedule_id, day, time, status FROM med_doses WHERE user_id=?", (ctx.user_id,))}


class BriefLinks(UserStore):
    """Links to a visit brief that the person made. The token is stored hashed and is not exported."""

    name = "brief_links"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "brief_shares"):
            return StoreReport(self.name, "erased", 0)
        count = await ctx.sql.execute("domain", "DELETE FROM brief_shares WHERE user_id=?", (ctx.user_id,))
        return StoreReport(self.name, "erased", count)

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "brief_shares",
                           "SELECT member, created_at, expires_at, opened FROM brief_shares WHERE user_id=?", (ctx.user_id,))


class StaffApps(UserStore):
    """Sign-ins to Slack, Gmail and Calendar, and work on a schedule. The tokens and the questions are sealed and are not exported."""

    name = "staff_apps"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "app_grants"):
            return StoreReport(self.name, "erased", 0)
        counts = await ctx.sql.transaction("domain", [
            *((f"DELETE FROM {table} WHERE sub=?", (ctx.user_id,)) for table in ("app_grants", "app_sign_ins", "app_actions", "staff_alerts")),
            ("DELETE FROM schedules WHERE created_by=?", (ctx.user_id,)),
            ("UPDATE org_reports SET made_by='' WHERE made_by=?", (ctx.user_id,))])  # the report itself has no person in it
        return StoreReport(self.name, "erased", sum(counts))

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "app_grants", "SELECT connection_id, created_at FROM app_grants WHERE sub=?", (ctx.user_id,))


class MemoryNotes(UserStore):
    """What the person asked to be remembered across chats."""

    name = "memory_notes"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "memory_notes"):
            return StoreReport(self.name, "erased", 0)
        return StoreReport(self.name, "erased",
                           await ctx.sql.execute("domain", "DELETE FROM memory_notes WHERE user_id=?", (ctx.user_id,)))

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "memory_notes", "SELECT text, created_at FROM memory_notes WHERE user_id=?",
                           (ctx.user_id,))


class RefillRequests(UserStore):
    """Requests to refill a medicine that wait for a pharmacist."""

    name = "refill_requests"

    async def erase(self, ctx: Context) -> StoreReport:
        if not await ctx.sql.table_exists("domain", "refill_requests"):
            return StoreReport(self.name, "erased", 0)
        return StoreReport(self.name, "erased",
                           await ctx.sql.execute("domain", "DELETE FROM refill_requests WHERE user_id=?", (ctx.user_id,)))

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "refill_requests",
                           "SELECT request_id, medicine, status, created_at FROM refill_requests WHERE user_id=?", (ctx.user_id,))


class Membership(UserStore):
    """The sign-in's place in a live client. The client decides who has access, so the client removes it."""

    name = "organisation_membership"
    retention_reason = "your organisation manages your access; ask them to remove it"

    async def export(self, ctx: Context) -> Any:
        return await _rows(ctx, "domain", "org_people", "SELECT role, email, name, joined_at FROM org_people WHERE sub=?", (ctx.user_id,))


class UploadedDocuments(UserStore):
    """Encrypted upload drafts and confirmed documents."""

    name = "uploaded_documents"

    async def erase(self, ctx: Context) -> StoreReport:
        count = await asyncio.to_thread(ctx.agent.document_intake.erase, ctx.user_id)
        return StoreReport(self.name, "erased", count)

    async def export(self, ctx: Context) -> Any:
        return await asyncio.to_thread(ctx.agent.document_intake.export, ctx.user_id)


class DomainRecords(UserStore):
    """The account's own records. Family members' records belong to them."""

    name = "account_records"
    retention_reason = "orders, claims, bookings and medical records are kept for legal retention"
    QUERIES: dict[str, tuple[str, str]] = {
        "profile": ("users", "SELECT name, city, plan, language, phone FROM users WHERE user_id=?"),
        "children": ("children", "SELECT child_id, name, dob FROM children WHERE user_id=?"),
        "vaccine_doses": ("vaccine_doses", "SELECT d.child_id, d.vaccine, d.due_date, d.given_on FROM vaccine_doses d "
                          "JOIN children c ON c.child_id=d.child_id WHERE c.user_id=?"),
        "family_members": ("members", "SELECT member_id, name, relation FROM members WHERE account_user_id=? "
                           "AND relation!='self'"),
        "consents_held": ("consents", "SELECT consent_id, member_id, scopes, granted_at, expires_at, revoked "
                          "FROM consents WHERE grantee_user_id=?"),
        "medications": ("medications", "SELECT name, instructions, prescriber, started_on, status FROM medications "
                        "WHERE member_id=?"),
        "lab_results": ("lab_results", "SELECT analyte, value, unit, lab, collected_on FROM lab_results WHERE member_id=?"),
        "appointments": ("appointments", "SELECT doctor, specialty, time, mode FROM appointments WHERE member_id=?"),
        "orders": ("orders", "SELECT order_id, items, status, amount, placed_at FROM orders WHERE user_id=?"),
        "claims": ("claims", "SELECT claim_id, hospital, status, claimed, approved FROM claims WHERE user_id=?"),
        "lab_bookings": ("lab_bookings", "SELECT booking_id, test, status FROM lab_bookings WHERE user_id=?"),
        "consultations": ("consults", "SELECT booking_id, slot_id, created_at FROM consults WHERE user_id=?"),
        "surgeries": ("surgeries", "SELECT procedure, hospital, stage, next_step, admission_date FROM surgeries "
                      "WHERE user_id=?"),
        "reminders": ("reminders", "SELECT reminder_id, child_id, channel, active FROM reminders WHERE user_id=?"),
    }

    async def export(self, ctx: Context) -> Any:
        return {key: await _rows(ctx, "domain", table, sql, (ctx.user_id,))
                for key, (table, sql) in self.QUERIES.items()}


# Order matters: conversations are found partly through traces, and phone-keyed stores need
# the links that are still present.
REGISTRY: tuple[UserStore, ...] = (
    Conversations(), Traces(), Handoffs(), OutboundMessages(), InboundMessages(), WriteReplays(), ReminderHistory(), McpConnections(),
    MedicineReminders(), BriefLinks(), MemoryNotes(), RefillRequests(), Membership(), StaffApps(),
    WhatsAppState(), AccessAudit(), ConsentRecords(), Disclaimers(), UploadedDocuments(), DomainRecords(),
)


async def _erase_store(store: UserStore, ctx: Context, attempts: int) -> StoreReport:
    report = StoreReport(store.name, "failed")
    done = 0
    for _ in range(attempts):
        try:
            report = await store.erase(ctx)
        except Exception as exc:  # noqa: BLE001 - reported to the caller, never swallowed
            log.error("erasure failed store=%s: %s", store.name, type(exc).__name__)
            report = StoreReport(store.name, "failed", 0, type(exc).__name__)
        done += report.count
        if report.status != "failed":
            break
    report.count = done
    return report


async def _queue_retry(ctx: Context, pending: list[str], attempts: int) -> None:
    now = datetime.now(UTC)
    delay = timedelta(seconds=min(3600, 60 * 2 ** min(attempts, 6)))
    await ctx.sql.execute(
        "domain",
        "INSERT INTO erasure_requests (user_id, pending, attempts, requested_at, next_attempt_at) VALUES (?,?,?,?,?) "
        "ON CONFLICT (user_id) DO UPDATE SET pending=excluded.pending, attempts=excluded.attempts, "
        "next_attempt_at=excluded.next_attempt_at",
        (ctx.user_id, json.dumps(pending), attempts, now.isoformat(), (now + delay).isoformat()))


async def erase_user(ctx: Context, *, only: set[str] | None = None, attempts: int = 3,
                     previous_attempts: int = 0) -> dict[str, Any]:
    reports = [await _erase_store(store, ctx, attempts) for store in REGISTRY if only is None or store.name in only]
    failed = [report.store for report in reports if report.status == "failed"]
    queued = False
    try:
        if failed:
            await _queue_retry(ctx, failed, previous_attempts + 1)
            queued = True
        else:
            await ctx.sql.execute("domain", "DELETE FROM erasure_requests WHERE user_id=?", (ctx.user_id,))
    except Exception as exc:  # noqa: BLE001 - the response still says what failed
        log.error("erasure retry bookkeeping failed: %s", type(exc).__name__)
    return {"complete": not failed, "retry_queued": queued, "stores": [report.to_dict() for report in reports]}


async def retry_pending(agent: Any, *, limit: int = 20) -> int:
    """Re-run stores that failed earlier and are due. Returns how many members were retried."""
    sql = agent.deps.sql
    if not await sql.table_exists("domain", "erasure_requests"):
        return 0
    due = await sql.fetch(
        "domain", "SELECT user_id, pending, attempts FROM erasure_requests WHERE next_attempt_at <= ? "
        "ORDER BY next_attempt_at LIMIT ?", (datetime.now(UTC).isoformat(), limit))
    for row in due:
        await erase_user(Context(row["user_id"], agent), only=set(json.loads(row["pending"])),
                         attempts=agent.deps.settings.erasure_attempts, previous_attempts=int(row["attempts"]))
    return len(due)


async def export_user(ctx: Context) -> dict[str, Any]:
    """Everything every registered store holds. A store that cannot be read is named."""
    stores: dict[str, Any] = {}
    failed: list[str] = []
    for store in REGISTRY:
        try:
            stores[store.name] = await store.export(ctx)
        except Exception as exc:  # noqa: BLE001
            log.error("export failed store=%s: %s", store.name, type(exc).__name__)
            failed.append(store.name)
    return {"complete": not failed, "failed_stores": failed, "stores": stores}
