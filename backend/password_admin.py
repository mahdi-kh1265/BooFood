"""Generate private password bootstrap/recovery SQL; no network or stdout secrets."""
import argparse
import json
import secrets
import uuid
from pathlib import Path
from passwords import username
from scram_auth import create_scram as create


def prepare(directory,existing=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    credentials=directory/'passwords.json';sqlfile=directory/'password-bootstrap.sql'
    if credentials.exists() or sqlfile.exists():raise ValueError('Credential output already exists; choose a fresh private directory')
    source=json.loads(Path(existing).read_text()) if existing else None
    household=source['household_id'] if source else str(uuid.uuid4())
    people=source['accounts'] if source else [{'id':str(uuid.uuid4()),'name':name,'role':role} for name,role in [('boo1','owner'),('boo2','member')]]
    if len(people)!=2 or {p['role'] for p in people}!={'owner','member'}:raise ValueError('Exactly two existing personal accounts required')
    people=sorted(people,key=lambda p:p['role']!='owner')
    quote=lambda x:"'"+str(x).replace("'","''")+"'"
    lines=[]
    if not source:lines.append('INSERT INTO households(id,name,timezone) VALUES('+quote(household)+",'Our table','America/Chicago');")
    accounts=[]
    for i,person in enumerate(people):
        uid=str(uuid.UUID(person['id']));name=username('boo'+str(i+1));password=secrets.token_urlsafe(18);record=create(password)
        if not source:lines.append('INSERT INTO users(id,household_id,display_name,role) VALUES('+','.join(map(quote,[uid,household,name,person['role']]))+');')
        else:lines.append('INSERT INTO write_guard(op_id,ok) SELECT '+quote(str(uuid.uuid4()))+',CASE WHEN EXISTS(SELECT 1 FROM users WHERE id='+quote(uid)+' AND household_id='+quote(household)+') THEN 1 ELSE 0 END;')
        lines.append('INSERT INTO scram_credentials(user_id,household_id,username,salt_hex,stored_key_hex,server_key_hex,iterations,updated_at) VALUES('+','.join(map(quote,[uid,household,name,record['salt_hex'],record['stored_key_hex'],record['server_key_hex']]))+','+str(record['iterations'])+",datetime('now')) ON CONFLICT(user_id) DO UPDATE SET salt_hex=excluded.salt_hex,stored_key_hex=excluded.stored_key_hex,server_key_hex=excluded.server_key_hex,iterations=excluded.iterations,version=scram_credentials.version+1,updated_at=excluded.updated_at;")
        lines.append('UPDATE password_credentials SET hash_hex='+quote('0'*64)+' WHERE user_id='+quote(uid)+';')
        lines.append('UPDATE sessions SET revoked_at=datetime(\'now\') WHERE user_id='+quote(uid)+';')
        lines.append('UPDATE login_keys SET revoked_at=datetime(\'now\') WHERE user_id='+quote(uid)+';')
        accounts.append({'id':uid,'username':name,'password':password,'role':person['role']})
    credentials.write_text(json.dumps({'household_id':household,'accounts':accounts},indent=2),encoding='utf-8')
    sqlfile.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return credentials,sqlfile

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'.private'/'password-bootstrap');p.add_argument('--existing-accounts',type=Path)
    a=p.parse_args();prepare(a.output,a.existing_accounts)
    print('Private password credentials and hashed SQL prepared locally. No database modified. Protect the output directory.')
