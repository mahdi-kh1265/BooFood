"""Create private, local bootstrap files. Never uploads or prints personal keys."""
import argparse
import hashlib
import json
import secrets
import uuid
from pathlib import Path


def provision(directory):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    keyfile=directory/'accounts.json'
    sqlfile=directory/'bootstrap.sql'
    if keyfile.exists() or sqlfile.exists():raise ValueError('Bootstrap files already exist; preserve existing credentials')
    household=str(uuid.uuid4())
    accounts=[{'id':str(uuid.uuid4()),'name':name,'role':role,'key':secrets.token_urlsafe(48)} for name,role in [('You','owner'),('Boo','member')]]
    quote=lambda s:"'"+s.replace("'","''")+"'"
    rows=["INSERT INTO households(id,name,timezone) VALUES("+quote(household)+",'Our table','America/Chicago');" ]
    for a in accounts:
        rows.append('INSERT INTO users(id,household_id,display_name,role) VALUES('+','.join(map(quote,[a['id'],household,a['name'],a['role']]))+");")
        rows.append('INSERT INTO login_keys(id,user_id,key_hash,created_at) VALUES('+','.join(map(quote,[str(uuid.uuid4()),a['id'],hashlib.sha256(a['key'].encode()).hexdigest()]))+",datetime('now'));")
    keyfile.write_text(json.dumps({'household_id':household,'accounts':accounts},indent=2),encoding='utf-8')
    sqlfile.write_text('\n'.join(rows)+'\n',encoding='utf-8')
    return keyfile,sqlfile

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'.private')
    args=parser.parse_args();provision(args.output)
    print('Created private accounts.json and hashed bootstrap.sql locally. Keep both outside public source and logs.')
