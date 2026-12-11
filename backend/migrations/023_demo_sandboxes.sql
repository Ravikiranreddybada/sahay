-- Per-visitor demo copies (E1-2) and daily model-call quotas (E1-6).
CREATE TABLE IF NOT EXISTS demo_sandboxes (
    user_id TEXT PRIMARY KEY,
    persona TEXT NOT NULL,
    visitor TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS demo_sandboxes_created_idx ON demo_sandboxes (created_at);
CREATE TABLE IF NOT EXISTS llm_usage (
    day TEXT NOT NULL,
    subject TEXT NOT NULL,
    calls INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, subject)
);
-- A sandbox keeps the demo's record numbers, so each is unique per account rather than globally.
ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_pkey;
ALTER TABLE orders ADD CONSTRAINT orders_pkey PRIMARY KEY (user_id, order_id);
ALTER TABLE lab_bookings DROP CONSTRAINT IF EXISTS lab_bookings_pkey;
ALTER TABLE lab_bookings ADD CONSTRAINT lab_bookings_pkey PRIMARY KEY (user_id, booking_id);
ALTER TABLE claims DROP CONSTRAINT IF EXISTS claims_pkey;
ALTER TABLE claims ADD CONSTRAINT claims_pkey PRIMARY KEY (user_id, claim_id);
