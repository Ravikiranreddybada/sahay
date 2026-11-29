-- Immutable production migration: durable channel outbox and inbound webhook dedupe.
-- Apply with `python -m sahay.channels.migrate_outbox` before deploying API/workers.
-- Migration numbers 004-009 are reserved for retired pre-production drafts.
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS outbox (
    id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,
    recipient TEXT NOT NULL,
    user_id TEXT,
    kind TEXT NOT NULL,
    body TEXT NOT NULL,
    payload JSONB NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    lease_owner TEXT,
    lease_until TIMESTAMPTZ,
    delivered_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS outbox_due_idx
    ON outbox (next_attempt_at, created_at)
    WHERE status IN ('pending', 'retry');

CREATE TABLE IF NOT EXISTS inbound_seen (
    msg_id TEXT PRIMARY KEY,
    seen_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
