import json,shutil,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from browser_setup import setup

class TypeScriptAuthenticationTests(unittest.TestCase):
    def run_synthetic(self,script):
        with tempfile.TemporaryDirectory() as directory:
            fixture=setup(directory)
            db=sqlite3.connect(fixture['db'])
            try:
                migration=(Path(__file__).parents[1]/'migrations/0002_runtime.sql').read_text()
                db.executescript(migration[migration.index('CREATE TABLE login_attempts'):])
                db.executescript((Path(__file__).parents[1]/'migrations/0003_actor_receipts.sql').read_text())
            finally:db.close()
            runner=Path(__file__).resolve().parents[2]/'worker-ts'/script
            result=subprocess.run([shutil.which('node') or 'node','--experimental-strip-types',str(runner)],input=json.dumps(fixture),text=True,capture_output=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('PASS',result.stdout)
    def test_synthetic_sqlite_authentication(self):self.run_synthetic('test-authentication.mjs')
    def test_synthetic_full_api(self):self.run_synthetic('test-routes.mjs')
