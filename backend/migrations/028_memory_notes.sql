-- Preferences and facts a person asked Sahay to remember across conversations.
CREATE TABLE IF NOT EXISTS memory_notes (note_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, text TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS memory_notes_user_idx ON memory_notes (user_id);
