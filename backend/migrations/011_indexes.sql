-- User- and member-scoped lookup indexes. The migration runner executes this
-- file with autocommit because PostgreSQL forbids CONCURRENTLY in a transaction.
CREATE INDEX CONCURRENTLY IF NOT EXISTS children_user_idx ON children(user_id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS orders_user_date_idx ON orders(user_id, placed_at);
CREATE INDEX CONCURRENTLY IF NOT EXISTS lab_bookings_user_date_idx ON lab_bookings(user_id, collected_at);
CREATE INDEX CONCURRENTLY IF NOT EXISTS consults_user_date_idx ON consults(user_id, created_at);
CREATE INDEX CONCURRENTLY IF NOT EXISTS claims_user_date_idx ON claims(user_id, updated_at);
CREATE INDEX CONCURRENTLY IF NOT EXISTS surgeries_user_date_idx ON surgeries(user_id, admission_date);
CREATE INDEX CONCURRENTLY IF NOT EXISTS reminders_user_idx ON reminders(user_id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS reminder_log_user_date_idx ON reminder_log(user_id, sent_at);
CREATE INDEX CONCURRENTLY IF NOT EXISTS members_account_idx ON members(account_user_id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS consents_grantee_idx ON consents(grantee_user_id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS vaccine_doses_child_date_idx ON vaccine_doses(child_id, due_date);
CREATE INDEX CONCURRENTLY IF NOT EXISTS medications_member_date_idx ON medications(member_id, started_on);
CREATE INDEX CONCURRENTLY IF NOT EXISTS lab_results_member_date_idx ON lab_results(member_id, collected_on);
CREATE INDEX CONCURRENTLY IF NOT EXISTS appointments_member_date_idx ON appointments(member_id, time);
