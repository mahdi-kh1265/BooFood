"""Offline database setup and explicit, previewable private catalog import."""
import argparse
import csv
import hashlib
import json
import secrets
import uuid
from collections import Counter
from pathlib import Path
from storage import init

CATEGORIES = {'fast', 'casual', 'friday', 'date', 'special', 'cake'}
STATES = {'active', 'experimental', 'paused', 'excluded'}

def provision(db, household, names):
    if len(names) != 2 or len(set(names)) != 2:
        raise ValueError('provide two distinct labels')
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('INSERT INTO households(id,name,timezone) VALUES(?,?,?)', (household, 'Our table', 'America/Chicago'))
        for i, name in enumerate(names):
            uid = str(uuid.uuid4())
            key = secrets.token_urlsafe(32)
            db.execute('INSERT INTO users(id,household_id,display_name,role) VALUES(?,?,?,?)', (uid, household, name, 'owner' if i == 0 else 'member'))
            db.execute('INSERT INTO login_keys(id,user_id,key_hash,created_at) VALUES(?,?,?,datetime("now"))', (str(uuid.uuid4()),uid,hashlib.sha256(key.encode()).hexdigest()))
            print(f'{name} login key (save once in password manager): {key}')
        db.execute('COMMIT')
    except Exception:
        db.execute('ROLLBACK')
        raise

def import_catalog(db, household, path, commit=False):
    """Accepted format is intentionally public-safe; private CSV mapping is manual.

    Columns: id,name,category,state,price_low_cents,price_high_cents,
    dietary_status,initial_tried,notes. Import never creates visits or ratings.
    """
    with open(path, newline='', encoding='utf-8-sig') as fh:
        rows = list(csv.DictReader(fh))
    required = {'id','name','category','state','price_low_cents','price_high_cents','dietary_status','initial_tried','notes'}
    if not rows or not required.issubset(rows[0]):
        raise ValueError('missing catalog columns')
    seen = set()
    clean = []
    for row in rows:
        rid = str(uuid.UUID(row['id']))
        if rid in seen or not row['name'].strip() or row['category'] not in CATEGORIES or row['state'] not in STATES or row['dietary_status'] not in {'eligible','unknown','blocked'} or row['initial_tried'] not in {'','0','1'}:
            raise ValueError('invalid or duplicate catalog row')
        seen.add(rid)
        low = int(row['price_low_cents']) if row['price_low_cents'] else None
        high = int(row['price_high_cents']) if row['price_high_cents'] else None
        if any(x is not None and x < 0 for x in (low,high)) or low is not None and high is not None and high < low or len(row['notes']) > 2000:
            raise ValueError('invalid price or notes')
        clean.append((rid,household,row['name'].strip(),row['category'],row['state'],low,high,row['dietary_status'],row['notes'],int(row['initial_tried']) if row['initial_tried'] else None))
    print(json.dumps({'rows':len(clean),'categories':{c:sum(x[3]==c for x in clean) for c in CATEGORIES},'commit':commit}))
    if not commit:
        return
    db.execute('BEGIN IMMEDIATE')
    try:
        for row in clean:
            db.execute('INSERT INTO restaurants(id,household_id,name,category,state,price_low_cents,price_high_cents,dietary_status,notes,initial_tried) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING', row)
        db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(household,))
        db.execute('COMMIT')
    except Exception:
        db.execute('ROLLBACK')
        raise

def import_handoff(db, household, path, commit=False):
    """Import the private R01 handoff CSV locally, with no fabricated visits.

    All dietary statuses stay unknown until explicitly reviewed.
    IDs are deterministic so repeated imports do not duplicate rows.
    """
    with open(path,newline='',encoding='utf-8-sig') as fh: source=list(csv.DictReader(fh))
    expected={'id','name','category','cuisines','state','tried_confirmed','price_low_cents','price_high_cents','user1_target','user2_target','notes'}
    if len(source)!=37 or not source or not expected.issubset(source[0]): raise ValueError('expected R01 37-row handoff format')
    people=[r['id'] for r in db.execute("SELECT id FROM users WHERE household_id=? ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id",(household,))]
    if len(people)!=2:raise ValueError('provision two users first')
    clean=[]; seen=set()
    for r in source:
        if r['id'] in seen or r['category'] not in CATEGORIES or r['state'] not in STATES or r['tried_confirmed'] not in {'yes','no','unknown',''}:raise ValueError('invalid source row')
        seen.add(r['id']); rid=str(uuid.uuid5(uuid.NAMESPACE_URL,household+'/boofood/'+r['id']))
        low=int(r['price_low_cents']) if r['price_low_cents'] else None
        high=int(r['price_high_cents']) if r['price_high_cents'] else None
        if low is not None and low<0 or high is not None and (high<0 or low is not None and high<low):raise ValueError('invalid price')
        priors=[]
        for key in ('user1_target','user2_target'):
            value=float(r[key]) if r[key] else None
            if value is not None and not 0<=value<=1:raise ValueError('invalid target')
            priors.append(value)
        clean.append((rid,r,low,high,priors))
    print(json.dumps({'rows':len(clean),'categories':dict(Counter(r['category'] for _,r,_,_,_ in clean)),'commit':commit,'dietary_status':'unknown for every row'}))
    if not commit:return
    db.execute('BEGIN IMMEDIATE')
    try:
        for rid,r,low,high,priors in clean:
            tried={'yes':1,'no':0}.get(r['tried_confirmed'])
            db.execute('INSERT INTO restaurants(id,household_id,name,category,state,price_low_cents,price_high_cents,dietary_status,notes,initial_tried) VALUES(?,?,?,?,?,?,?,"unknown",?,?) ON CONFLICT(id) DO NOTHING',(rid,household,r['name'],r['category'],r['state'],low,high,r['notes'],tried))
            for label in r['cuisines'].split('|'):
                label=label.strip().lower()
                if not label:continue
                cid=str(uuid.uuid5(uuid.NAMESPACE_URL,'boofood/cuisine/'+label))
                db.execute('INSERT INTO cuisines(id,label) VALUES(?,?) ON CONFLICT(id) DO NOTHING',(cid,label))
                db.execute('INSERT INTO restaurant_cuisines(restaurant_id,cuisine_id) VALUES(?,?) ON CONFLICT DO NOTHING',(rid,cid))
            for person,target in zip(people,priors):
                if target is not None:db.execute('INSERT INTO prior_preferences(household_id,restaurant_id,user_id,target,strength,source) VALUES(?,?,?,?,?,?) ON CONFLICT(restaurant_id,user_id) DO NOTHING',(household,rid,person,target,4 if tried==1 else 2,'private handoff target'))
        db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(household,));db.execute('COMMIT')
    except Exception:db.execute('ROLLBACK');raise

def approve(db,household,restaurant_id):
    rid=uid_uuid(restaurant_id)
    if db.execute("UPDATE restaurants SET dietary_status='eligible',version=version+1 WHERE id=? AND household_id=?",(rid,household)).rowcount!=1:raise ValueError('restaurant not found')
    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(household,))

def uid_uuid(value):return str(uuid.UUID(value))

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--db',default='boofood.sqlite')
    sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('provision'); s.add_argument('household'); s.add_argument('names',nargs=2)
    s=sub.add_parser('import'); s.add_argument('household'); s.add_argument('csv'); s.add_argument('--commit',action='store_true')
    s=sub.add_parser('import-handoff');s.add_argument('household');s.add_argument('csv');s.add_argument('--commit',action='store_true')
    s=sub.add_parser('approve-diet');s.add_argument('household');s.add_argument('restaurant_id')
    a=p.parse_args(); db=init(a.db)
    if a.command=='provision': provision(db,a.household,a.names)
    elif a.command=='import': import_catalog(db,a.household,a.csv,a.commit)
    elif a.command=='import-handoff': import_handoff(db,a.household,a.csv,a.commit)
    else:approve(db,a.household,a.restaurant_id)
