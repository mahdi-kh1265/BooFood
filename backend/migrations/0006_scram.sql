-- Standard SCRAM verifiers; password stretching runs on the client/admin device.
CREATE TABLE scram_credentials (
 user_id TEXT PRIMARY KEY,
 household_id TEXT NOT NULL,
 username TEXT NOT NULL UNIQUE,
 salt_hex TEXT NOT NULL CHECK(length(salt_hex)=48),
 stored_key_hex TEXT NOT NULL CHECK(length(stored_key_hex)=64),
 server_key_hex TEXT NOT NULL CHECK(length(server_key_hex)=64),
 iterations INTEGER NOT NULL CHECK(iterations>=600000),
 version INTEGER NOT NULL DEFAULT 1,
 updated_at TEXT NOT NULL,
 FOREIGN KEY(household_id,user_id) REFERENCES users(household_id,id)
);
CREATE TABLE auth_config(id INTEGER PRIMARY KEY CHECK(id=1),dummy_seed TEXT NOT NULL);
CREATE TABLE scram_challenges (
 id TEXT PRIMARY KEY,
 username TEXT NOT NULL,
 client_first TEXT NOT NULL,
 server_nonce TEXT NOT NULL,
 credential_version INTEGER NOT NULL,
 expires_at INTEGER NOT NULL,
 used_at INTEGER
);
CREATE INDEX scram_challenge_expiry ON scram_challenges(expires_at);
