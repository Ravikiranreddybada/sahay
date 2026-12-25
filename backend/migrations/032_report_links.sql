-- Links to one report. The row holds no health data: each open reads the records again and needs the birth date.
CREATE TABLE IF NOT EXISTS report_links (link_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, patient_id TEXT NOT NULL, template TEXT NOT NULL, sent_to TEXT NOT NULL, created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, expires_at DOUBLE PRECISION NOT NULL, tries INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0, opened_at DOUBLE PRECISION);
CREATE INDEX IF NOT EXISTS report_links_org_idx ON report_links (org_id, created_at);
