"""Verifier and complete SCRAM transcript parity against canonical Scramp."""
import hashlib,json,shutil,subprocess,unittest
from pathlib import Path
from scramp import ScramClient
from scram_auth import MECHANISM,auth_info,server,finish

class AuthenticationParityTests(unittest.TestCase):
    def test_transcripts_fake_records_and_rejections(self):
        cases=[];expected=[]
        for i in range(12):
            name='synthetic'+str(i);password='synthetic-password-'+str(i)
            salt=hashlib.sha256(('salt'+str(i)).encode()).digest()[:24]
            a,b,c,n=MECHANISM.make_auth_info(password,salt=salt,iteration_count=600000)
            record=dict(salt_hex=a.hex(),stored_key_hex=b.hex(),server_key_hex=c.hex(),iterations=n,version=1)
            # Fixed nonces keep golden transcripts deterministic across runtimes.
            client=ScramClient(['SCRAM-SHA-256'],name,password,c_nonce='synthetic-client-nonce-'+str(i))
            first=client.get_client_first();nonce='synthetic-server-nonce-'+str(i);seed='synthetic-dummy-seed'
            srv=server(record,name,seed,nonce,first);server_first=srv.get_server_first()
            client.set_server_first(server_first);final=client.get_client_final()
            challenge=dict(username=name,client_first=first,server_nonce=nonce,credential_version=1)
            for variant in range(7):
                r=dict(record);ch=dict(challenge);message=final
                if variant==1:message=final[:-3]+'AAA'
                if variant==2:ch['server_nonce']='wrong-server-nonce'
                if variant==3:r['version']=2
                if variant==4:r=None
                if variant==5:message=final.replace('c=biws','c=eSws')
                if variant==6:message=final+',extra=invalid'
                try:result=finish(r,ch,seed,message);error=False
                except Exception:result=None;error=True
                sv=server(r,name,seed,ch['server_nonce'],first).get_server_first()
                info=auth_info(r,name,seed)
                cases.append(dict(record=r,name=name,seed=seed,challenge=ch,final=message))
                expected.append(dict(first=sv,final=result,error=error,info=[x.hex() for x in info[:3]]+[info[3]]))
        runner=Path(__file__).resolve().parents[2]/'worker-ts'/'auth-runner.mjs'
        process=subprocess.run([shutil.which('node') or 'node','--experimental-strip-types',str(runner)],input=json.dumps(cases),text=True,capture_output=True,timeout=60)
        self.assertEqual(process.returncode,0,process.stderr)
        self.assertEqual(json.loads(process.stdout),expected)
