-- Organisations: which one owns a doctor's slot, each visitor's settings for it, and refill requests.
CREATE TABLE IF NOT EXISTS org_slots (slot_id TEXT PRIMARY KEY, org_id TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS org_slots_org_idx ON org_slots (org_id);
CREATE TABLE IF NOT EXISTS org_settings (scope TEXT PRIMARY KEY, org_id TEXT NOT NULL, body TEXT NOT NULL, updated_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS org_settings_updated_idx ON org_settings (updated_at);
CREATE TABLE IF NOT EXISTS refill_requests (request_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, medicine TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS refill_requests_user_idx ON refill_requests (user_id);
