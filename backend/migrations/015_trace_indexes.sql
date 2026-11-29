CREATE INDEX IF NOT EXISTS ix_traces_user_thread_started_trace
    ON traces (user_id, thread_id, started_at DESC, trace_id DESC);

CREATE INDEX IF NOT EXISTS ix_traces_started_trace
    ON traces (started_at DESC, trace_id DESC);
