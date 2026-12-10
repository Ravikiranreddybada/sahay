"""Batched retention: delete rows older than the per-table setting.

Off by default. It runs only while the `retention` feature flag is on, from the worker
process (or the dev API loop), or once by hand: ``python -m sahay.store.retention``.

Each batch is its own short transaction, so no table stays locked. Rows still doing a job
are kept: open handoffs, unsent messages, unfinished inbound jobs, and reminder-log rows for
doses that are still pending (deleting those would send the reminder again). Deleting a
trace also deletes its feedback (foreign key in Postgres, explicit rule in SQLite).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from ..config import Settings, get_settings
from ..flags import FeatureFlags
from . import access_audit
from .sql import SqlBackend

log = logging.getLogger("sahay.retention")


@dataclass(frozen=True)
class Rule:
    name: str
    db: str
    table: str
    column: str
    setting: str
    clock: str  # timestamp | iso (UTC text) | local_iso (naive local text)
    keep: str = ""  # extra SQL condition a row must meet before it may be deleted
    audit: bool = False


RULES: tuple[Rule, ...] = (
    Rule("feedback", "traces", "feedback", "created_at", "retention_feedback_days", "timestamp"),
    Rule("feedback_of_expired_traces", "traces", "feedback", "trace_id", "retention_traces_days", "trace_parent"),
    Rule("traces", "traces", "traces", "started_at", "retention_traces_days", "timestamp"),
    Rule("handoffs", "handoffs", "handoffs", "created_at", "retention_handoffs_days", "timestamp",
         keep="status = 'resolved'"),
    Rule("outbox", "channels", "outbox", "created_at", "retention_outbox_days", "timestamp",
         keep="status IN ('sent', 'simulated', 'dead')"),
    Rule("inbound_seen", "channels", "inbound_seen", "seen_at", "retention_inbound_seen_days", "timestamp"),
    Rule("inbound_jobs", "channels", "whatsapp_inbound_jobs", "created_at", "retention_inbound_jobs_days", "timestamp",
         keep="status IN ('done', 'dead')"),
    Rule("idempotency_owners", "domain", "idempotency_owners", "key", "retention_idempotency_days", "idem_parent"),
    Rule("idempotency", "domain", "idempotency", "created_at", "retention_idempotency_days", "local_iso"),
    Rule("reminder_log", "domain", "reminder_log", "sent_at", "retention_reminder_log_days", "local_iso",
         keep="NOT EXISTS (SELECT 1 FROM vaccine_doses d WHERE d.child_id = reminder_log.child_id "
              "AND d.vaccine = reminder_log.vaccine AND CAST(d.due_date AS TEXT) = reminder_log.due_date "
              "AND d.given_on IS NULL)"),
    Rule("access_audit", "domain", "access_audit", "occurred_at", "retention_access_audit_days", "iso", audit=True),
)


def _condition(rule: Rule, sql: SqlBackend, days: int) -> tuple[str, tuple[object, ...]]:
    if rule.clock == "local_iso":
        cutoff: object = (datetime.now() - timedelta(days=days)).isoformat()
    elif rule.clock == "iso" or sql.dialect == "postgres":
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    else:
        cutoff = time.time() - days * 86_400
    if rule.clock == "trace_parent":
        return "trace_id IN (SELECT trace_id FROM traces WHERE started_at < ?)", (cutoff,)
    if rule.clock == "idem_parent":
        local = (datetime.now() - timedelta(days=days)).isoformat()
        return "key IN (SELECT key FROM idempotency WHERE created_at < ?)", (local,)
    condition = f"{rule.column} < ?"
    if rule.keep:
        condition += f" AND {rule.keep}"
    return condition, (cutoff,)


async def run_retention(sql: SqlBackend, settings: Settings) -> dict[str, int]:
    """Apply every rule once. Returns rows deleted per rule; a failing rule does not stop the rest."""
    row_id = "ctid" if sql.dialect == "postgres" else "rowid"
    deleted: dict[str, int] = {}
    failed: list[str] = []
    for rule in RULES:
        try:
            if not await sql.table_exists(rule.db, rule.table):
                continue
            condition, args = _condition(rule, sql, getattr(settings, rule.setting))
            statement = (f"DELETE FROM {rule.table} WHERE {row_id} IN "
                         f"(SELECT {row_id} FROM {rule.table} WHERE {condition} LIMIT ?)")
            total = 0
            for _ in range(settings.retention_max_batches):
                bound = (*args, settings.retention_batch_size)
                if rule.audit:
                    count = (await access_audit.maintenance(sql, [(statement, bound)]))[0]
                else:
                    count = await sql.execute(rule.db, statement, bound)
                total += count
                if count < settings.retention_batch_size:
                    break
                await asyncio.sleep(0)
            deleted[rule.name] = total
        except Exception as exc:  # noqa: BLE001 - one table must not block the others
            log.error("retention failed for %s: %s", rule.name, type(exc).__name__)
            failed.append(rule.name)
    if failed:
        raise RuntimeError(f"retention failed for: {', '.join(failed)}")
    return deleted


async def run_if_enabled(sql: SqlBackend, settings: Settings, flags: FeatureFlags) -> dict[str, int] | None:
    if not await flags.enabled("retention"):
        return None
    deleted = await run_retention(sql, settings)
    if any(deleted.values()):
        log.info("retention deleted rows: %s", {name: count for name, count in deleted.items() if count})
    return deleted


async def _main() -> None:
    from ..factory import build_agent, create_redis_client

    settings = get_settings()
    redis = create_redis_client(settings) if settings.redis_url else None
    try:
        async with build_agent(settings, redis=redis) as agent:
            assert agent.deps.sql is not None  # build_agent always sets it
            result = await run_if_enabled(agent.deps.sql, settings, agent.flags)
        print("retention is off (feature flag `retention`)" if result is None else result)
    finally:
        if redis is not None:
            await redis.aclose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_main())
