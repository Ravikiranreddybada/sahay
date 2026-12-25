-- Staff sign-ins to outside apps (Slack, Gmail, Calendar) and actions that wait for a yes. Tokens and texts are sealed.
CREATE TABLE IF NOT EXISTS app_grants (org_id TEXT NOT NULL, sub TEXT NOT NULL, connection_id TEXT NOT NULL, sealed TEXT NOT NULL, expires_at DOUBLE PRECISION, refreshing_until DOUBLE PRECISION NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL, PRIMARY KEY (org_id, sub, connection_id));
CREATE TABLE IF NOT EXISTS app_sign_ins (state_hash TEXT PRIMARY KEY, org_id TEXT NOT NULL, sub TEXT NOT NULL, connection_id TEXT NOT NULL, sealed TEXT NOT NULL, expires_at DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS app_actions (action_id TEXT PRIMARY KEY, org_id TEXT NOT NULL, sub TEXT NOT NULL, connection_id TEXT NOT NULL, tool TEXT NOT NULL, sealed TEXT NOT NULL, status TEXT NOT NULL, expires_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS app_actions_person_idx ON app_actions (org_id, sub);
