-- Email + password accounts for the public demo (SAHAY_DEV_LOGIN only). Passwords are scrypt hashes.
CREATE TABLE IF NOT EXISTS demo_accounts (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT '',
    salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
