-- Emergency rollback for migration 012. Production rollbacks should normally
-- use a new forward migration after application compatibility is confirmed.
ALTER TABLE consents ALTER COLUMN expires_at TYPE TEXT USING expires_at::text;
ALTER TABLE consents ALTER COLUMN granted_at TYPE TEXT USING granted_at::text;
ALTER TABLE lab_results ALTER COLUMN collected_on TYPE TEXT USING collected_on::text;
ALTER TABLE medications ALTER COLUMN started_on TYPE TEXT USING started_on::text;
