-- What happened at a client (ids and times only), who is told about it, and the chat on the client's own website.
CREATE TABLE IF NOT EXISTS org_events (event_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL, urgent INTEGER NOT NULL, at DOUBLE PRECISION NOT NULL, told INTEGER NOT NULL DEFAULT 0, UNIQUE (org_id, kind, ref));
CREATE TABLE IF NOT EXISTS webhooks (hook_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, url TEXT NOT NULL, secret TEXT NOT NULL, created_by TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS webhooks_org_idx ON webhooks (org_id);
CREATE TABLE IF NOT EXISTS webhook_sends (event_id TEXT NOT NULL, hook_id TEXT NOT NULL, org_id TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, next_at DOUBLE PRECISION NOT NULL, status TEXT NOT NULL DEFAULT 'waiting', detail TEXT NOT NULL DEFAULT '', done_at DOUBLE PRECISION, PRIMARY KEY (event_id, hook_id));
CREATE INDEX IF NOT EXISTS webhook_sends_due_idx ON webhook_sends (next_at) WHERE status = 'waiting';
CREATE TABLE IF NOT EXISTS staff_alerts (org_id TEXT NOT NULL, sub TEXT NOT NULL, level TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, PRIMARY KEY (org_id, sub));
CREATE TABLE IF NOT EXISTS widgets (org_id TEXT PRIMARY KEY, public_key TEXT NOT NULL UNIQUE, origins TEXT NOT NULL, enabled INTEGER NOT NULL, daily_limit INTEGER NOT NULL, day TEXT NOT NULL DEFAULT '', used INTEGER NOT NULL DEFAULT 0, updated_by TEXT NOT NULL, updated_at DOUBLE PRECISION NOT NULL);
