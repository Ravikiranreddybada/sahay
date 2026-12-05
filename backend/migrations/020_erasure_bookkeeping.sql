-- Erasure must find stored write results and retry stores that failed (S-2).
CREATE TABLE IF NOT EXISTS idempotency_owners (
    key TEXT PRIMARY KEY,
    user_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idempotency_owners_user_idx ON idempotency_owners (user_id);
CREATE TABLE IF NOT EXISTS erasure_requests (
    user_id TEXT PRIMARY KEY,
    pending TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    requested_at TIMESTAMPTZ NOT NULL,
    next_attempt_at TIMESTAMPTZ NOT NULL
);
