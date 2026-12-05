-- Append-only audit of family-record access (S-3). Identifiers, scope and outcome only:
-- never record values. UPDATE and DELETE are rejected unless the transaction sets
-- sahay.audit_maintenance (erasure pseudonymisation and retention).
CREATE TABLE IF NOT EXISTS access_audit (
    event_id TEXT PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL,
    actor_id TEXT NOT NULL,
    subject_id TEXT,
    action TEXT NOT NULL,
    scope TEXT,
    outcome TEXT NOT NULL,
    reason TEXT
);
CREATE INDEX IF NOT EXISTS access_audit_actor_idx ON access_audit (actor_id, occurred_at);
CREATE INDEX IF NOT EXISTS access_audit_subject_idx ON access_audit (subject_id, occurred_at);
CREATE INDEX IF NOT EXISTS access_audit_time_idx ON access_audit (occurred_at);

CREATE OR REPLACE FUNCTION sahay_access_audit_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'TRUNCATE' AND current_setting('sahay.audit_maintenance', true) = 'on' THEN
        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'access_audit is append-only';
END
$$;

DROP TRIGGER IF EXISTS access_audit_append_only ON access_audit;
CREATE TRIGGER access_audit_append_only BEFORE UPDATE OR DELETE ON access_audit
    FOR EACH ROW EXECUTE FUNCTION sahay_access_audit_guard();
DROP TRIGGER IF EXISTS access_audit_no_truncate ON access_audit;
CREATE TRIGGER access_audit_no_truncate BEFORE TRUNCATE ON access_audit
    FOR EACH STATEMENT EXECUTE FUNCTION sahay_access_audit_guard();
