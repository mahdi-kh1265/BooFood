"""Build locally bundled, pinned browser authentication; no runtime CDN dependency."""
import os
import subprocess
from pathlib import Path

def build():
    directory=Path(__file__).resolve().parents[1]/'frontend'
    npm='npm.cmd' if os.name=='nt' else 'npm'
    subprocess.run([npm,'ci' if (directory/'package-lock.json').exists() else 'install','--no-fund'],cwd=directory,check=True)
    subprocess.run([npm,'run','build'],cwd=directory,check=True)
    from build_runtime import stage
    stage()

if __name__=='__main__':build()
