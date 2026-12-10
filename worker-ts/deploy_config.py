"""Render the existing private D1 binding without changing data or billing."""
import json
import os
import uuid
from pathlib import Path

def render(base,environment):
    if environment.get('BOOFOOD_FREE_CONFIRMED')!='yes':
        raise ValueError('Verify Workers Free and set BOOFOOD_FREE_CONFIRMED=yes')
    identifier=str(uuid.UUID(environment.get('BOOFOOD_D1_ID','')))
    if identifier=='00000000-0000-0000-0000-000000000000':
        raise ValueError('The existing production D1 binding is required')
    result=json.loads(json.dumps(base))
    result.update(name='boofood',workers_dev=True,preview_urls=False)
    result['d1_databases']=[{'binding':'DB','database_name':'boofood-db','database_id':identifier,'migrations_dir':'../backend/migrations'}]
    return result

if __name__=='__main__':
    import sys
    here=Path(__file__).resolve().parent
    sys.path.insert(0,str(here.parent/'backend'))
    from build_browser import build
    build()
    value=render(json.loads((here/'wrangler.jsonc').read_text()),os.environ)
    (here/'wrangler.production.jsonc').write_text(json.dumps(value,indent=2),encoding='utf-8')
    print('Private TypeScript deployment configuration rendered; no resources or billing changed.')

