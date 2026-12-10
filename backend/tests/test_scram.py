import base64
import unittest
from scramp import ScramClient
from scram_auth import MECHANISM,create_scram,server,finish,auth_info,first_username

class ScramTests(unittest.TestCase):
    def test_rfc7677_vector(self):
        salt=base64.b64decode('W22ZaJ0SNY7soEsUEjb6gQ==')
        a,b,c,i=MECHANISM.make_auth_info('pencil',salt=salt,iteration_count=4096)
        record={'salt_hex':a.hex(),'stored_key_hex':b.hex(),'server_key_hex':c.hex(),'iterations':i,'version':1}
        nonce='%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0'
        first='n,,n=user,r=rOprNGfwEbeRWgbNEkqO'
        srv=server(record,'user','synthetic-seed',nonce,first)
        expected='r=rOprNGfwEbeRWgbNEkqO'+nonce+',s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096'
        self.assertEqual(srv.get_server_first(),expected)
        final='c=biws,r=rOprNGfwEbeRWgbNEkqO'+nonce+',p=dHzbZapWIk4jUhN+Ute9ytag9zjfMHgsqmmiz7AndVQ='
        challenge={'username':'user','server_nonce':nonce,'client_first':first,'credential_version':1}
        self.assertEqual(finish(record,challenge,'synthetic-seed',final),'v=6rriTRBi23WpRR/wtup+mMhUZUn/dB5nLTJRsjl95G4=')
        with self.assertRaises(Exception):finish(record,{**challenge,'server_nonce':'wrong-nonce'},'synthetic-seed',final)
    def test_fake_records_stable_and_input_bounded(self):
        self.assertEqual(auth_info(None,'missing','private-synthetic-seed'),auth_info(None,'missing','private-synthetic-seed'))
        self.assertNotEqual(auth_info(None,'missing','private-synthetic-seed'),auth_info(None,'missing2','private-synthetic-seed'))
        for message in ['',None,'x'*251,'n,,n=user,r=short']:
            with self.assertRaises(ValueError):first_username(message)
    def test_full_strength_and_changed_credential_version(self):
        record={**create_scram('synthetic-strong-password'),'version':1}
        self.assertEqual(record['iterations'],600000)
        client=ScramClient(['SCRAM-SHA-256'],'tester','synthetic-strong-password')
        first=client.get_client_first();srv=server(record,'tester','seed','server-synthetic-nonce',first)
        client.set_server_first(srv.get_server_first());final=client.get_client_final()
        challenge={'username':'tester','server_nonce':'server-synthetic-nonce','client_first':first,'credential_version':1}
        client.set_server_final(finish(record,challenge,'seed',final))
        with self.assertRaises(ValueError):finish({**record,'version':2},challenge,'seed',final)
