ALTER TABLE mutation_receipts RENAME TO mutation_receipts_v1;
CREATE TABLE mutation_receipts(
 household_id TEXT NOT NULL REFERENCES households(id),
 op_id TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 payload_hash TEXT NOT NULL,
 response_json TEXT NOT NULL,
 created_at TEXT NOT NULL,
 PRIMARY KEY(household_id,actor_id,op_id),
 FOREIGN KEY(household_id,actor_id) REFERENCES users(household_id,id)
);
INSERT INTO mutation_receipts SELECT * FROM mutation_receipts_v1;
DROP TABLE mutation_receipts_v1;
