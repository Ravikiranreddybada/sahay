-- Reply idempotency, dead-letter listing and keyset pagination (R-5, P23-R2, P23-SE4).
-- `status` is free text, so the new `dead` state needs no column change. These indexes are
-- built inside the migration transaction and block writes to the table while they build:
-- apply during a quiet window if the table is large.
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS dedupe_key TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS outbox_dedupe_idx ON outbox (dedupe_key);
CREATE INDEX IF NOT EXISTS outbox_created_idx ON outbox (created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS outbox_dead_idx ON outbox (created_at DESC, id DESC) WHERE status = 'dead';
CREATE INDEX IF NOT EXISTS handoffs_page_idx
    ON handoffs (((status = 'open')) DESC, priority, created_at DESC, ticket_id DESC);
