-- Visit-brief links: the token is stored hashed and no health data is copied; each open reads the records again.
CREATE TABLE IF NOT EXISTS brief_shares (share_id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, user_id TEXT NOT NULL, member TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, expires_at DOUBLE PRECISION NOT NULL, opened INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS brief_shares_user_idx ON brief_shares (user_id);
