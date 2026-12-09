import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from provision import provision

class ProvisionTest(unittest.TestCase):
    def test_private_bootstrap_matches_schema_and_never_contains_raw_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            keys,sql=provision(temp)
            data=json.loads(keys.read_text());statements=sql.read_text()
            db=sqlite3.connect(':memory:');db.executescript((Path(__file__).parents[1]/'migrations/0001_initial.sql').read_text())
            db.executescript(statements)
            self.assertEqual(db.execute('SELECT count(*) FROM users').fetchone()[0],2)
            for account in data['accounts']:
                self.assertNotIn(account['key'],statements)
                self.assertEqual(db.execute('SELECT key_hash FROM login_keys WHERE user_id=?',(account['id'],)).fetchone()[0],hashlib.sha256(account['key'].encode()).hexdigest())
            db.close()
            with self.assertRaises(ValueError):provision(temp)
