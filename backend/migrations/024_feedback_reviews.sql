-- One decision per thumbs-down turn; an approved one carries the eval case built from it.
CREATE TABLE IF NOT EXISTS feedback_reviews (
    trace_id TEXT PRIMARY KEY REFERENCES traces(trace_id) ON DELETE CASCADE,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    eval_case JSONB, decided_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
