ALTER TABLE restaurants ADD COLUMN initial_tried INTEGER CHECK(initial_tried IN (0,1));
CREATE TABLE login_attempts(bucket_hash TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires_at INTEGER NOT NULL);
CREATE INDEX login_attempts_expiry ON login_attempts(expires_at);
CREATE INDEX feedback_household ON feedback(household_id,roll_id,user_id);

