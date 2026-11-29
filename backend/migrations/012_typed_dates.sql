-- Convert production text dates to typed values. Rehearse this forward-only
-- migration against a data copy; invalid legacy values deliberately fail.
ALTER TABLE children ALTER COLUMN dob TYPE DATE USING NULLIF(dob, '')::date;
ALTER TABLE vaccine_doses ALTER COLUMN due_date TYPE DATE USING NULLIF(due_date, '')::date;
ALTER TABLE vaccine_doses ALTER COLUMN given_on TYPE DATE USING NULLIF(given_on, '')::date;
ALTER TABLE orders ALTER COLUMN placed_at TYPE TIMESTAMPTZ USING NULLIF(placed_at, '')::timestamptz;
ALTER TABLE orders ALTER COLUMN eta TYPE TIMESTAMPTZ USING NULLIF(eta, '')::timestamptz;
ALTER TABLE lab_bookings ALTER COLUMN collected_at TYPE TIMESTAMPTZ USING NULLIF(collected_at, '')::timestamptz;
ALTER TABLE claims ALTER COLUMN updated_at TYPE TIMESTAMPTZ USING NULLIF(updated_at, '')::timestamptz;
ALTER TABLE consents ALTER COLUMN granted_at TYPE TIMESTAMPTZ USING NULLIF(granted_at, '')::timestamptz;
ALTER TABLE consents ALTER COLUMN expires_at TYPE TIMESTAMPTZ USING NULLIF(expires_at, '')::timestamptz;
ALTER TABLE medications ALTER COLUMN started_on TYPE DATE USING NULLIF(started_on, '')::date;
ALTER TABLE lab_results ALTER COLUMN collected_on TYPE TIMESTAMPTZ USING NULLIF(collected_on, '')::timestamptz;

ALTER TABLE vaccine_doses ADD CONSTRAINT vaccine_doses_child_fk FOREIGN KEY (child_id) REFERENCES children(child_id) NOT VALID;
ALTER TABLE consents ADD CONSTRAINT consents_member_fk FOREIGN KEY (member_id) REFERENCES members(member_id) NOT VALID;
ALTER TABLE medications ADD CONSTRAINT medications_member_fk FOREIGN KEY (member_id) REFERENCES members(member_id) NOT VALID;
ALTER TABLE lab_results ADD CONSTRAINT lab_results_member_fk FOREIGN KEY (member_id) REFERENCES members(member_id) NOT VALID;
ALTER TABLE appointments ADD CONSTRAINT appointments_member_fk FOREIGN KEY (member_id) REFERENCES members(member_id) NOT VALID;
ALTER TABLE orders ADD CONSTRAINT orders_status_check CHECK (status IN ('pending', 'packed', 'dispatched', 'out_for_delivery', 'delivered', 'cancelled', 'prescription_hold')) NOT VALID;
ALTER TABLE consents ADD CONSTRAINT consents_revoked_check CHECK (revoked IN (0, 1)) NOT VALID;
