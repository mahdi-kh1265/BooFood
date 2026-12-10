"""Build locally bundled, pinned browser authentication; no runtime CDN dependency."""
import hashlib
import re
import os
import subprocess
from pathlib import Path

def build():
    directory=Path(__file__).resolve().parents[1]/'frontend'
    npm='npm.cmd' if os.name=='nt' else 'npm'
    subprocess.run([npm,'ci' if (directory/'package-lock.json').exists() else 'install','--no-fund'],cwd=directory,check=True)
    subprocess.run([npm,'run','build'],cwd=directory,check=True)
    version_shell(directory/'public')
    from build_runtime import stage
    stage()

def version_shell(public):
    """Version script URLs so an older cache cannot serve incompatible code."""
    index=public/'index.html'
    text=index.read_text(encoding='utf-8')
    names=list(dict.fromkeys(re.findall(r'(?:src|href)="/([A-Za-z0-9_.-]+\.(?:js|css))(?:\?[^\"]*)?"',text)))
    for name in names:
        digest=hashlib.sha256((public/name).read_bytes()).hexdigest()[:16]
        text=re.sub(r'((?:src|href)="/'+re.escape(name)+r')(?:\?[^"]*)?"', lambda m:m[1]+'?v='+digest+'"',text)
    index.write_text(text,encoding='utf-8')
    sw=public/'sw.js'
    worker=sw.read_text(encoding='utf-8')
    for name in names:
        digest=hashlib.sha256((public/name).read_bytes()).hexdigest()[:16]
        worker=re.sub(r"'/" + re.escape(name) + r"(?:\?[^']*)?'", "'/"+name+"?v="+digest+"'",worker)
    revision=hashlib.sha256(text.encode()).hexdigest()[:16]
    worker=re.sub(r"const CACHE='[^']+'", "const CACHE='boofood-shell-"+revision+"'",worker)
    sw.write_text(worker,encoding='utf-8')

if __name__=='__main__':build()
