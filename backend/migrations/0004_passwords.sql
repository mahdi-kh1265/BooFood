CREATE TABLE password_credentials (
 user_id TEXT PRIMARY KEY,
 household_id TEXT NOT NULL,
 username TEXT NOT NULL UNIQUE CHECK(length(username) BETWEEN 3 AND 32),
 salt_hex TEXT NOT NULL CHECK(length(salt_hex)=48),
 hash_hex TEXT NOT NULL CHECK(length(hash_hex)=64),
 iterations INTEGER NOT NULL CHECK(iterations>=600000),
 version INTEGER NOT NULL DEFAULT 1,
 updated_at TEXT NOT NULL,
 FOREIGN KEY(household_id,user_id) REFERENCES users(household_id,id)
);
