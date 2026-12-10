"""Render private deployment config; never creates resources or changes billing."""
import json
import os
import uuid
from pathlib import Path

def render(base,environment):
    if environment.get('BOOFOOD_FREE_CONFIRMED')!='yes':raise ValueError('Verify Workers Free in the account dashboard and set BOOFOOD_FREE_CONFIRMED=yes')
    identifier=str(uuid.UUID(environment.get('BOOFOOD_D1_ID','')))
    if identifier=='00000000-0000-0000-0000-000000000000':raise ValueError('A verified production D1 binding is required')
    result=json.loads(json.dumps(base));result['name']='boofood'
    # Keep the existing Cloudflare Git-build commands and private binding. Only
    # the production entry point changes; local wrangler.jsonc stays Python.
    result['main']='../worker-ts/index.ts'
    result['compatibility_flags']=[]
    result.pop('base_dir',None)
    result.pop('python_modules',None)
    result['d1_databases']=[{'binding':'DB','database_name':'boofood-db','database_id':identifier,'migrations_dir':'migrations'}]
    return result

if __name__=='__main__':
    from build_browser import build
    build()
    here=Path(__file__).parent
    config=render(json.loads((here/'wrangler.jsonc').read_text(encoding='utf-8-sig')),os.environ)
    (here/'wrangler.production.jsonc').write_text(json.dumps(config,indent=2),encoding='utf-8')
    print('Private production configuration rendered. No resource or billing change performed.')
