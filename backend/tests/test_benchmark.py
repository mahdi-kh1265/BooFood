import shutil,subprocess,unittest
from pathlib import Path

class BenchmarkTests(unittest.TestCase):
    def test_synthetic_workloads(self):
        node=shutil.which('node') or 'C:/Program Files/nodejs/node.exe'
        test=Path(__file__).resolve().parents[2]/'benchmarks/test-runtime.mjs'
        subprocess.run([node,'--experimental-strip-types',str(test)],capture_output=True,text=True,check=True)
