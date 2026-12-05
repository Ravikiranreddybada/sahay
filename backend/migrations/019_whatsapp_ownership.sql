-- Verified WhatsApp numbers and single-use write confirmation codes (P23-S3).
-- Existing accounts are deliberately NOT backfilled from users.phone: each number must send
-- a link code once before it can act for an account.
CREATE TABLE IF NOT EXISTS whatsapp_links (
    phone TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS whatsapp_links_user_idx ON whatsapp_links (user_id);
CREATE TABLE IF NOT EXISTS whatsapp_link_codes (
    user_id TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS whatsapp_confirm_nonces (
    user_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    nonce_hash TEXT NOT NULL,
    action_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, thread_id)
);
