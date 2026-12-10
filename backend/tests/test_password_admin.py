import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from password_admin import prepare
from scramp import ScramClient
from scram_auth import server as scram_server,finish

class PasswordAdminTests(unittest.TestCase):
    def test_bootstrap_and_rotation_preserve_ids_and_revoke_sessions(self):
        with tempfile.TemporaryDirectory() as temp:
            keys,sql=prepare(Path(temp)/'first');data=json.loads(keys.read_text())
            db=sqlite3.connect(':memory:');db.execute('PRAGMA foreign_keys=ON')
            for migration in sorted((Path(__file__).parents[1]/'migrations').glob('*.sql')):db.executescript(migration.read_text(encoding='utf-8-sig'))
            db.executescript(sql.read_text());old_ids=[a['id'] for a in data['accounts']]
            self.assertEqual(db.execute('SELECT count(*) FROM households').fetchone()[0],1)
            for a in data['accounts']:
                self.assertNotIn(a['password'],sql.read_text())
                db.row_factory=sqlite3.Row;record=dict(db.execute('SELECT * FROM scram_credentials WHERE user_id=?',(a['id'],)).fetchone());client=ScramClient(['SCRAM-SHA-256'],a['username'],a['password']);first=client.get_client_first();srv=scram_server(record,a['username'],'synthetic-seed','synthetic-server-nonce',first);client.set_server_first(srv.get_server_first());srv.set_client_final(client.get_client_final());client.set_server_final(srv.get_server_final())
                db.execute("INSERT INTO sessions(id_hash,user_id,created_at,expires_at) VALUES(?,?,datetime('now'),datetime('now','+30 days'))",(a['id'],a['id']))
            newer,newsql=prepare(Path(temp)/'rotated',keys);newdata=json.loads(newer.read_text());db.executescript(newsql.read_text())
            self.assertEqual([a['id'] for a in newdata['accounts']],old_ids)
            self.assertEqual(db.execute('SELECT count(*) FROM users').fetchone()[0],2)
            self.assertEqual(db.execute('SELECT count(*) FROM sessions WHERE revoked_at IS NULL').fetchone()[0],0)
            self.assertTrue(all(a['password']!=b['password'] for a,b in zip(data['accounts'],newdata['accounts'])))
            db.close()
            with self.assertRaises(ValueError):prepare(Path(temp)/'first')
