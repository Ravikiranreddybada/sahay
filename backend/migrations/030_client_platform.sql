-- Client organisations of a live deployment: people, invitations, settings, connections, limits, documents.
-- The public demo creates these tables too and leaves them empty.
CREATE TABLE IF NOT EXISTS live_orgs (org_id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, city TEXT NOT NULL, status TEXT NOT NULL, limits TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS org_people (sub TEXT PRIMARY KEY, person_id TEXT NOT NULL UNIQUE, org_id TEXT NOT NULL, role TEXT NOT NULL, email TEXT NOT NULL, name TEXT NOT NULL, patient_id TEXT, joined_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS org_people_org_idx ON org_people (org_id, role);
CREATE UNIQUE INDEX IF NOT EXISTS org_people_patient_idx ON org_people (org_id, patient_id) WHERE patient_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS org_patients (patient_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, name TEXT NOT NULL, record_ref TEXT NOT NULL, connection_id TEXT NOT NULL, confirmed_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS org_patients_record_idx ON org_patients (org_id, connection_id, record_ref);
CREATE TABLE IF NOT EXISTS org_invites (invite_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, email TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, patient_id TEXT, created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, expires_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS org_invites_org_idx ON org_invites (org_id);
CREATE TABLE IF NOT EXISTS live_settings (org_id TEXT PRIMARY KEY, body TEXT NOT NULL, version INTEGER NOT NULL, updated_at DOUBLE PRECISION NOT NULL, updated_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS org_connections (connection_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, kind TEXT NOT NULL, provider TEXT NOT NULL, config TEXT NOT NULL, secret TEXT NOT NULL, last4 TEXT NOT NULL, enabled INTEGER NOT NULL, version INTEGER NOT NULL, test_status TEXT NOT NULL, test_detail TEXT NOT NULL, tested_at DOUBLE PRECISION, created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS org_connections_org_idx ON org_connections (org_id, kind);
CREATE UNIQUE INDEX IF NOT EXISTS org_connections_one_on_idx ON org_connections (org_id, kind) WHERE enabled = 1;
CREATE TABLE IF NOT EXISTS org_usage (org_id TEXT NOT NULL, day TEXT NOT NULL, turns INTEGER NOT NULL DEFAULT 0, calls INTEGER NOT NULL DEFAULT 0, tokens_in BIGINT NOT NULL DEFAULT 0, tokens_out BIGINT NOT NULL DEFAULT 0, cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0, PRIMARY KEY (org_id, day));
CREATE TABLE IF NOT EXISTS org_documents (org_id TEXT NOT NULL, doc_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, version INTEGER NOT NULL, review_by TEXT NOT NULL, created_by TEXT NOT NULL, decided_by TEXT, created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL, PRIMARY KEY (org_id, doc_id));
