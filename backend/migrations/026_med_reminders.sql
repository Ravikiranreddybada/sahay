-- Medicine reminders a person sets for themselves or a family member, and what they marked as taken or skipped.
CREATE TABLE IF NOT EXISTS med_schedules (schedule_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, member TEXT NOT NULL, medicine TEXT NOT NULL, times TEXT NOT NULL, refill_on TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS med_schedules_user_idx ON med_schedules (user_id, member);
CREATE TABLE IF NOT EXISTS med_doses (schedule_id TEXT NOT NULL, user_id TEXT NOT NULL, day TEXT NOT NULL, time TEXT NOT NULL, status TEXT NOT NULL, logged_at TEXT NOT NULL, PRIMARY KEY (schedule_id, day, time));
