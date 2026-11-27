-- Immutable production migration: trace, feedback and human-handoff persistence.
CREATE TABLE IF NOT EXISTS traces (
    trace_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, user_id TEXT NOT NULL, query TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL, intent TEXT, latency_ms DOUBLE PRECISION NOT NULL,
    cost_usd DOUBLE PRECISION NOT NULL, grounded BOOLEAN NOT NULL, body JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS traces_started_idx ON traces (started_at DESC);
CREATE INDEX IF NOT EXISTS traces_user_idx ON traces (user_id, started_at DESC);
CREATE TABLE IF NOT EXISTS feedback (
    trace_id TEXT NOT NULL REFERENCES traces(trace_id) ON DELETE CASCADE,
    rating INTEGER NOT NULL, comment TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS handoffs (
    ticket_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, user_id TEXT NOT NULL,
    priority TEXT NOT NULL, reason TEXT NOT NULL, packet JSONB NOT NULL,
    status TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS handoffs_open_idx ON handoffs (status, priority, created_at DESC);
