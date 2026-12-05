-- Consent grant and revoke proven by a code sent to the family member (S-4).
CREATE TABLE IF NOT EXISTS member_contacts (
    member_id TEXT PRIMARY KEY,
    phone TEXT NOT NULL,
    verified_by TEXT NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS consent_requests (
    request_id TEXT PRIMARY KEY,
    action TEXT NOT NULL CHECK (action IN ('grant', 'revoke')),
    member_id TEXT NOT NULL,
    grantee_user_id TEXT NOT NULL,
    consent_id TEXT,
    scopes TEXT,
    duration_days INTEGER,
    otp_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS consent_requests_member_idx ON consent_requests (member_id, created_at);
CREATE TABLE IF NOT EXISTS consent_receipts (
    receipt_id TEXT PRIMARY KEY,
    consent_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    grantee_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    scopes TEXT,
    wording_version TEXT NOT NULL,
    channel TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS consent_receipts_grantee_idx ON consent_receipts (grantee_user_id, created_at);
