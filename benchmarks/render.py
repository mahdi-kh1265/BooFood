"""Render a private synthetic-only D1 benchmark binding during cloud build."""
import json
import os
import uuid
from pathlib import Path

def render(directory):
    directory=Path(directory)
    value=str(uuid.UUID(os.environ['BOOFOOD_BENCH_D1_ID']))
    config=json.loads((directory/'wrangler.jsonc').read_text())
    config['d1_databases'][0]['database_id']=value
    (directory/'wrangler.bench.jsonc').write_text(json.dumps(config))

if __name__=='__main__':
    import sys
    render(sys.argv[1] if len(sys.argv)>1 else '.')
