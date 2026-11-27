-- Immutable production migration: domain-tool state. In production each bounded
-- context can be split into its own schema/service without changing MCP tools.
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, name TEXT, city TEXT, plan TEXT, phone TEXT, language TEXT);
CREATE TABLE IF NOT EXISTS children (child_id TEXT PRIMARY KEY, user_id TEXT, name TEXT, dob TEXT);
CREATE TABLE IF NOT EXISTS vaccine_doses (child_id TEXT, vaccine TEXT, due_date TEXT, given_on TEXT);
CREATE TABLE IF NOT EXISTS orders (order_id TEXT PRIMARY KEY, user_id TEXT, items TEXT, status TEXT, amount DOUBLE PRECISION, placed_at TEXT, eta TEXT);
CREATE TABLE IF NOT EXISTS lab_bookings (booking_id TEXT PRIMARY KEY, user_id TEXT, test TEXT, status TEXT, collected_at TEXT, report_eta TEXT);
CREATE TABLE IF NOT EXISTS lab_catalog (code TEXT PRIMARY KEY, name TEXT, price INTEGER, fasting INTEGER, tat_hours INTEGER);
CREATE TABLE IF NOT EXISTS slots (slot_id TEXT PRIMARY KEY, doctor TEXT, specialty TEXT, city TEXT, time TEXT, fee INTEGER, mode TEXT, booked_by TEXT);
CREATE TABLE IF NOT EXISTS consults (booking_id TEXT PRIMARY KEY, user_id TEXT, slot_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS claims (claim_id TEXT PRIMARY KEY, user_id TEXT, hospital TEXT, status TEXT, claimed DOUBLE PRECISION, approved DOUBLE PRECISION, pending_docs TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS hospitals (name TEXT, city TEXT, specialties TEXT, cashless INTEGER);
CREATE TABLE IF NOT EXISTS surgeries (user_id TEXT, procedure TEXT, hospital TEXT, stage TEXT, next_step TEXT, admission_date TEXT);
CREATE TABLE IF NOT EXISTS idempotency (key TEXT PRIMARY KEY, result TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS reminders (reminder_id TEXT PRIMARY KEY, user_id TEXT, child_id TEXT, channel TEXT, active INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS reminder_log (key TEXT PRIMARY KEY, user_id TEXT, child_id TEXT, vaccine TEXT, due_date TEXT, offset_days INTEGER, sent_at TEXT);
CREATE TABLE IF NOT EXISTS members (member_id TEXT PRIMARY KEY, account_user_id TEXT, name TEXT, relation TEXT, dob TEXT);
CREATE TABLE IF NOT EXISTS consents (consent_id TEXT PRIMARY KEY, member_id TEXT, grantee_user_id TEXT, scopes TEXT, granted_at TEXT, expires_at TEXT, revoked INTEGER);
CREATE TABLE IF NOT EXISTS medications (med_id TEXT PRIMARY KEY, member_id TEXT, name TEXT, instructions TEXT, prescriber TEXT, specialty TEXT, started_on TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS lab_results (member_id TEXT, analyte TEXT, value DOUBLE PRECISION, unit TEXT, lab TEXT, collected_on TEXT, ref_low DOUBLE PRECISION, ref_high DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS appointments (appointment_id TEXT PRIMARY KEY, member_id TEXT, doctor TEXT, specialty TEXT, time TEXT, mode TEXT);
CREATE INDEX IF NOT EXISTS users_phone_idx ON users(phone);
CREATE INDEX IF NOT EXISTS reminders_active_idx ON reminders(active, child_id);
