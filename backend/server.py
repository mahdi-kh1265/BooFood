"""Local SQLite HTTP server for BooFood. Bind to localhost only; never expose it publicly."""
import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import sys
import uuid
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from model import Context, Place, Posterior, distribution, sample, update_deficit
from storage import init
from scram_auth import first_username,server as scram_server,finish as scram_finish
from passwords import verify as verify_password,username,password_input,ITERATIONS,DUMMY_SALT,DUMMY_HASH

DB_PATH = os.environ.get('BOOFOOD_DB', str(Path(__file__).parent / 'boofood.sqlite'))
PUBLIC = Path(__file__).resolve().parent.parent / 'frontend' / 'public'
MODEL_VERSION = 'v1.0-local'

class ApiError(Exception):
    def __init__(self, code, message, status=400):
        self.code, self.message, self.status = code, message, status

def require(value, condition, label):
    if not condition: raise ApiError('validation', f'Invalid {label}')
    return value

def uid(value):
    try: return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError): raise ApiError('validation','Invalid identifier')

def cents(value):
    return require(value, value is None or type(value) is int and 0 <= value <= 100_000_000, 'cents')

def local_date(value):
    require(value, isinstance(value,str) and len(value)==10, 'date')
    try: return date.fromisoformat(value)
    except ValueError: raise ApiError('validation','Invalid date')

def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql,args)]

def current(db, actor):
    return db.execute('SELECT u.*,h.timezone,h.revision FROM users u JOIN households h ON h.id=u.household_id WHERE u.id=? AND u.active=1',(actor,)).fetchone()

def snapshot(db, actor, context):
    user=current(db,actor)
    hid=user['household_id']; tz=ZoneInfo(user['timezone'])
    day=local_date(context['local_date'])
    mode=context.get('mode','auto')
    require(mode,mode in {'auto','everyday','friday','date','special','cake'},'mode')
    exploration=context.get('exploration',.25)
    require(exploration,type(exploration) in (int,float) and math.isfinite(exploration) and 0<=exploration<=1,'exploration')
    budget=cents(context.get('budget_cents'))
    veto=frozenset(uid(v) for v in context.get('veto_ids',[]))
    require(veto,len(veto)<=200,'veto list')
    people=rows(db,"SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id",(hid,))
    require(people,len(people)==2,'household members')
    ids=[p['id'] for p in people]
    places=rows(db,'SELECT * FROM restaurants WHERE household_id=? AND deleted_at IS NULL LIMIT 201',(hid,))
    require(places,len(places)<=200,'catalog size')
    ratings=rows(db,"SELECT v.restaurant_id,r.user_id,r.stars FROM ratings r JOIN visits v ON v.id=r.visit_id AND v.household_id=r.household_id WHERE v.household_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' AND v.restaurant_id IS NOT NULL",(hid,))
    counts=defaultdict(list)
    for r in ratings: counts[(r['restaurant_id'],r['user_id'])].append(r['stars'])
    visits=rows(db,"SELECT id,restaurant_id,local_date,occasion,meal_kind FROM visits WHERE household_id=? AND deleted_at IS NULL AND local_date<=? ORDER BY local_date,id",(hid,day.isoformat()))
    last={}; day_counts=[0]*5; pairs={}
    categories=['fast','casual','friday','date','special']
    for v in visits:
        if v['meal_kind']!='dinner': continue
        if v['restaurant_id']: last[v['restaurant_id']]=v['local_date']
        if date.fromisoformat(v['local_date']).weekday()==day.weekday() and v['occasion'] in categories: day_counts[categories.index(v['occasion'])]+=1
        pairs[v['id']]=[]
    for r in rows(db,"SELECT v.id,r.user_id,r.stars FROM visits v JOIN ratings r ON r.visit_id=v.id AND r.household_id=v.household_id WHERE v.household_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' AND v.local_date<=? ORDER BY v.local_date,v.id",(hid,day.isoformat())):
        if r['id'] in pairs: pairs[r['id']].append((r['user_id'],r['stars']))
    deficit=0.
    for value in pairs.values():
        ratings_by_user=dict(value)
        if all(i in ratings_by_user for i in ids): deficit=update_deficit(deficit,ratings_by_user[ids[0]],ratings_by_user[ids[1]])
    pmap={p['id']:p for p in places}
    for v in visits:
        if v['meal_kind']=='dinner' and v['restaurant_id'] in pmap and date.fromisoformat(v['local_date']).weekday()==day.weekday() and v['occasion'] is None:
            c=pmap[v['restaurant_id']]['category']
            if c in categories: day_counts[categories.index(c)]+=1
    feedback=rows(db,"SELECT ro.restaurant_id,f.response,f.reason FROM feedback f JOIN rolls ro ON ro.id=f.roll_id AND ro.household_id=f.household_id WHERE f.household_id=?",(hid,))
    accepts=Counter(); rejects=Counter()
    for f in feedback:
        if f['response']=='accept': accepts[f['restaurant_id']]+=1
        if f['response']=='reject' and f['reason']=='food': rejects[f['restaurant_id']]+=1
    cuisines=defaultdict(set)
    for x in rows(db,'SELECT rc.restaurant_id,c.label FROM restaurant_cuisines rc JOIN restaurants r ON r.id=rc.restaurant_id JOIN cuisines c ON c.id=rc.cuisine_id WHERE r.household_id=?',(hid,)):
        cuisines[x['restaurant_id']].add(x['label'])
    latest_cuisine={}
    for v in visits:
        if v['meal_kind']=='dinner' and v['restaurant_id'] in cuisines:
            for c in cuisines[v['restaurant_id']]:latest_cuisine[c]=v['local_date']
    model=[]
    for p in places:
        rid=p['id']; familiar=p['initial_tried']==1 or rid in last
        prior=[]
        for person in ids:
            pref=db.execute('SELECT target,strength FROM prior_preferences WHERE household_id=? AND restaurant_id=? AND user_id=?',(hid,rid,person)).fetchone()
            posterior=Posterior.prior(pref['target'] if pref else .5,pref['strength'] if pref else (4 if familiar else 2))
            for stars in counts[(rid,person)]: posterior=posterior.observe(stars)
            prior.append(posterior)
        price=p['price_high_cents']; travel=None
        # Branches do not become independent recommendation candidates.
        loc=db.execute('SELECT id FROM locations WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL ORDER BY id LIMIT 1',(hid,rid)).fetchone()
        if context.get('origin_id') and loc:
            origin=uid(context['origin_id'])
            estimate=db.execute('SELECT minutes FROM travel_estimates WHERE origin_id=? AND location_id=?',(origin,loc['id'])).fetchone()
            travel=estimate['minutes'] if estimate else None
        last_days=(day-date.fromisoformat(last[rid])).days if rid in last else None
        cuisine_days={c:(day-date.fromisoformat(latest_cuisine[c])).days for c in cuisines[rid] if c in latest_cuisine}
        model.append(Place(rid,p['category'],frozenset(cuisines[rid]),price,prior[0],prior[1],familiar,p['state'] in {'active','experimental'},p['dietary_status']=='eligible', 'unknown',last_days,p['fatigue_tau'],cuisine_days,(2+accepts[rid])/(4+accepts[rid]+rejects[rid]),travel))
    ctx=Context(day.weekday(),mode,budget,exploration,context.get('allow_special',False),context.get('allow_unknown_hours',True),context.get('allow_unknown_price',False),veto,tuple(day_counts),deficit if context.get('fairness',True) else 0.,context.get('max_travel_minutes'))
    try: probs,details,excluded=distribution(model,ctx)
    except (ValueError,OverflowError,ZeroDivisionError): raise ApiError('validation','Invalid recommendation settings')
    # The reference leaves zero-mass entries present. Do not persist a zero-probability pick.
    probs={k:v for k,v in probs.items() if v>0}
    return user, pmap, probs, details, excluded

class Handler(BaseHTTPRequestHandler):
    server_version='BooFoodLocal/0.1'
    def log_message(self, format, *args): pass  # Never log auth keys or household URLs.
    def respond(self, data, status=200, cookie=None):
        body=json.dumps(data,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; frame-ancestors 'none'")
        if cookie: self.send_header('Set-Cookie',cookie)
        self.send_header('Content-Length',str(len(body))); self.end_headers();self.wfile.write(body)
    def body(self):
        size=int(self.headers.get('Content-Length','0'))
        if size<=0 or size>65536: raise ApiError('body_size','JSON body required (64 KiB maximum)',413)
        try:
            value=json.loads(self.rfile.read(size))
            require(value,isinstance(value,dict),'JSON object')
            return value
        except (ValueError,UnicodeDecodeError): raise ApiError('validation','Invalid JSON')
    def session(self,db):
        jar=cookies.SimpleCookie()
        try: jar.load(self.headers.get('Cookie',''))
        except cookies.CookieError: pass
        raw=jar.get('boofood_session')
        if not raw: raise ApiError('unauthenticated','Sign in required',401)
        digest=hashlib.sha256(raw.value.encode()).hexdigest()
        row=db.execute("SELECT s.*,u.household_id,u.display_name,u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.id_hash=? AND s.revoked_at IS NULL AND s.expires_at>datetime('now') AND u.active=1",(digest,)).fetchone()
        if not row: raise ApiError('unauthenticated','Sign in required',401)
        return {**dict(row),'csrf':hashlib.sha256(('csrf:'+raw.value).encode()).hexdigest()}
    def scram_login(self,db,path):
        if self.headers.get('Origin')!='http://'+self.headers.get('Host',''):raise ApiError('forbidden','Origin required',403)
        data=self.body();config=db.execute('SELECT dummy_seed FROM auth_config WHERE id=1').fetchone()
        if not config:
            db.execute('INSERT OR IGNORE INTO auth_config(id,dummy_seed) VALUES(1,?)',(secrets.token_urlsafe(32),))
            config=db.execute('SELECT dummy_seed FROM auth_config WHERE id=1').fetchone()
        if path.endswith('/begin'):
            try:
                name=first_username(data.get('first'))
                record=db.execute('SELECT p.* FROM scram_credentials p JOIN users u ON u.id=p.user_id WHERE p.username=? AND u.active=1',(name,)).fetchone()
                nonce=secrets.token_urlsafe(32);s=scram_server(record,name,config['dummy_seed'],nonce,data['first']);first=s.get_server_first()
            except Exception:raise ApiError('unauthenticated','Invalid username or password',401)
            challenge=str(uuid.uuid4())
            db.execute('DELETE FROM scram_challenges WHERE expires_at<?',(int(time.time()),))
            db.execute('INSERT INTO scram_challenges(id,username,client_first,server_nonce,credential_version,expires_at) VALUES(?,?,?,?,?,?)',(challenge,name,data['first'],nonce,record['version'] if record else 0,int(time.time())+120))
            return self.respond({'challenge_id':challenge,'server_first':first})
        challenge=db.execute('UPDATE scram_challenges SET used_at=? WHERE id=? AND used_at IS NULL AND expires_at>=? RETURNING *',(int(time.time()),data.get('challenge_id'),int(time.time()))).fetchone()
        if not challenge:raise ApiError('unauthenticated','Invalid username or password',401)
        record=db.execute('SELECT p.* FROM scram_credentials p JOIN users u ON u.id=p.user_id WHERE p.username=? AND u.active=1',(challenge['username'],)).fetchone()
        try:final=scram_finish(record,challenge,config['dummy_seed'],data.get('final'))
        except Exception:raise ApiError('unauthenticated','Invalid username or password',401)
        raw=secrets.token_urlsafe(32);csrf=hashlib.sha256(('csrf:'+raw).encode()).hexdigest();hashed=hashlib.sha256(raw.encode()).hexdigest()
        db.execute("INSERT INTO sessions(id_hash,user_id,created_at,expires_at) VALUES(?,?,datetime('now'),datetime('now','+30 days'))",(hashed,record['user_id']))
        db.execute('CREATE TABLE IF NOT EXISTS csrf_tokens(session_hash TEXT PRIMARY KEY,token_hash TEXT NOT NULL)')
        db.execute('INSERT INTO csrf_tokens VALUES(?,?)',(hashed,hashlib.sha256(csrf.encode()).hexdigest()))
        return self.respond({'server_final':final,'csrf':csrf},cookie='boofood_session='+raw+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')

    def dispatch(self):
        path=urlsplit(self.path).path
        if path=='/api/v1/health': return self.respond({'ok':True})
        if not path.startswith('/api/'): return self.static(path)
        db=init(DB_PATH)
        try:
            if path in {'/api/v1/auth/scram/begin','/api/v1/auth/scram/finish'} and self.command=='POST':return self.scram_login(db,path)
            if path=='/api/v1/auth/login' and self.command=='POST':
                data=self.body()
                if 'username' in data or 'password' in data:
                    try:name=username(data.get('username'));secret=password_input(data.get('password'))
                    except ValueError:raise ApiError('unauthenticated','Invalid username or password',401)
                    user=db.execute('SELECT * FROM password_credentials WHERE username=?',(name,)).fetchone()
                    valid=verify_password(secret,user or {'salt_hex':DUMMY_SALT,'hash_hex':DUMMY_HASH,'iterations':ITERATIONS})
                    if not user or not valid or not current(db,user['user_id']):raise ApiError('unauthenticated','Invalid username or password',401)
                else:
                    key=data.get('key','')
                    require(key,isinstance(key,str) and len(key)<=256,'key')
                    digest=hashlib.sha256(key.encode()).hexdigest()
                    user=db.execute('SELECT user_id FROM login_keys WHERE key_hash=? AND revoked_at IS NULL',(digest,)).fetchone()
                    if not user or not current(db,user['user_id']): raise ApiError('unauthenticated','Invalid username or password',401)
                token=secrets.token_urlsafe(32); csrf=hashlib.sha256(('csrf:'+token).encode()).hexdigest()
                db.execute("INSERT INTO sessions(id_hash,user_id,created_at,expires_at) VALUES(?,?,datetime('now'),datetime('now','+30 days'))",(hashlib.sha256(token.encode()).hexdigest(),user['user_id']))
                db.execute('CREATE TABLE IF NOT EXISTS csrf_tokens(session_hash TEXT PRIMARY KEY, token_hash TEXT NOT NULL)')
                db.execute('INSERT INTO csrf_tokens VALUES(?,?)',(hashlib.sha256(token.encode()).hexdigest(),hashlib.sha256(csrf.encode()).hexdigest()))
                return self.respond({'csrf':csrf},cookie=f'boofood_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')
            session=self.session(db); hid=session['household_id']; actor=session['user_id']
            if self.command not in {'GET','HEAD'}:
                origin=self.headers.get('Origin')
                expected=f'http://{self.headers.get("Host")}'
                if origin and origin!=expected: raise ApiError('forbidden','Origin mismatch',403)
                db.execute('CREATE TABLE IF NOT EXISTS csrf_tokens(session_hash TEXT PRIMARY KEY, token_hash TEXT NOT NULL)')
                stored=db.execute('SELECT token_hash FROM csrf_tokens WHERE session_hash=?',(session['id_hash'],)).fetchone()
                token=self.headers.get('X-CSRF-Token','')
                if not stored or not hmac.compare_digest(stored['token_hash'],hashlib.sha256(token.encode()).hexdigest()): raise ApiError('forbidden','CSRF token required',403)
            if path=='/api/v1/me' and self.command=='GET':
                return self.respond({'id':actor,'household_id':hid,'name':session['display_name'],'role':session['role'],'csrf':session['csrf']})
            if path=='/api/v1/auth/logout' and self.command=='POST':
                db.execute("UPDATE sessions SET revoked_at=datetime('now') WHERE id_hash=?",(session['id_hash'],))
                return self.respond({'ok':True},cookie='boofood_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
            if path=='/api/v1/restaurants' and self.command=='GET':
                return self.respond({'restaurants':rows(db,'SELECT id,name,category,state,price_low_cents,price_high_cents,dietary_status,initial_tried,notes,version FROM restaurants WHERE household_id=? AND deleted_at IS NULL ORDER BY name LIMIT 200',(hid,))})
            parts=path.split('/')
            if path=='/api/v1/restaurants' and self.command=='POST':
                data=self.body();rid=uid(data.get('id'))
                name=require(data.get('name'),isinstance(data.get('name'),str) and 1<=len(data['name'].strip())<=120,'name').strip()
                category=require(data.get('category'),data.get('category') in {'fast','casual','friday','date','special','cake'},'category')
                state=require(data.get('state','experimental'),data.get('state','experimental') in {'active','experimental','paused','excluded'},'state')
                dietary=require(data.get('dietary_status','unknown'),data.get('dietary_status','unknown') in {'eligible','unknown','blocked'},'dietary status')
                tried=data.get('initial_tried');require(tried,tried is None or type(tried) is int and tried in (0,1),'tried')
                low=cents(data.get('price_low_cents'));high=cents(data.get('price_high_cents'))
                require(high,low is None or high is None or high>=low,'price range')
                db.execute("INSERT INTO restaurants(id,household_id,name,category,state,price_low_cents,price_high_cents,dietary_status,initial_tried) VALUES(?,?,?,?,?,?,?,?,?)",(rid,hid,name,category,state,low,high,dietary,tried))
                db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,))
                return self.respond({'id':rid,'version':1},201)
            if len(parts)==5 and parts[3]=='restaurants' and self.command=='PATCH':
                rid=uid(parts[4]);data=self.body();expected=require(data.get('expected_version'),type(data.get('expected_version')) is int and data['expected_version']>=1,'version')
                allowed={'name','category','state','price_low_cents','price_high_cents','dietary_status','notes','initial_tried'}
                fields={k:v for k,v in data.items() if k not in {'expected_version','op_id'}}
                require(fields,bool(fields) and set(fields)<=allowed,'catalog fields')
                before=db.execute('SELECT * FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(rid,hid)).fetchone()
                if not before:raise ApiError('not_found','Place missing',404)
                values=dict(before);values.update(fields)
                require(values['name'],isinstance(values['name'],str) and 1<=len(values['name'].strip())<=120,'name')
                require(values['category'],values['category'] in {'fast','casual','friday','date','special','cake'},'category')
                require(values['state'],values['state'] in {'active','experimental','paused','excluded'},'state')
                require(values['dietary_status'],values['dietary_status'] in {'eligible','unknown','blocked'},'dietary status')
                require(values['initial_tried'],values['initial_tried'] is None or type(values['initial_tried']) is int and values['initial_tried'] in (0,1),'tried')
                require(values['notes'],isinstance(values['notes'],str) and len(values['notes'])<=2000,'notes')
                low=cents(values['price_low_cents']);high=cents(values['price_high_cents'])
                require(high,low is None or high is None or high>=low,'price range')
                db.execute('BEGIN IMMEDIATE')
                try:
                    sql='UPDATE restaurants SET '+','.join(k+'=?' for k in fields)+',version=version+1 WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL'
                    if db.execute(sql,(*fields.values(),rid,hid,expected)).rowcount!=1:raise ApiError('conflict','Place changed',409)
                    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,));db.execute('COMMIT')
                except Exception:db.execute('ROLLBACK');raise
                return self.respond({'id':rid,'version':expected+1})
            if path=='/api/v1/decisions' and self.command=='GET':
                decisions=rows(db,"SELECT * FROM decisions WHERE household_id=? ORDER BY created_at DESC LIMIT 20",(hid,))
                for d in decisions:
                    last=db.execute('SELECT id,restaurant_id,probability,model_version,data_revision FROM rolls WHERE household_id=? AND decision_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1',(hid,d['id'])).fetchone()
                    if last:
                        d['latest_roll']={**dict(last),'restaurant':db.execute('SELECT name FROM restaurants WHERE id=? AND household_id=?',(last['restaurant_id'],hid)).fetchone()['name']}
                return self.respond({'decisions':decisions})
            if path=='/api/v1/decisions' and self.command=='POST':
                data=self.body(); d=local_date(data.get('local_date')).isoformat()
                existing=db.execute("SELECT * FROM decisions WHERE household_id=? AND local_date=? AND status IN ('open','accepted')",(hid,d)).fetchone()
                if existing: return self.respond({'decision':dict(existing)})
                ident=str(uuid.uuid4()); db.execute("INSERT INTO decisions(id,household_id,local_date,context_json,status,created_at) VALUES(?,?,?,'{}','open',datetime('now'))",(ident,hid,d))
                return self.respond({'decision':dict(db.execute('SELECT * FROM decisions WHERE id=?',(ident,)).fetchone())},201)
            if len(parts)==6 and parts[3]=='decisions' and parts[5]=='roll' and self.command=='POST':
                decision_id=uid(parts[4]); data=self.body(); op=uid(data.get('op_id')); version=require(data.get('expected_version'),type(data.get('expected_version')) is int,'version'); context=data.get('context')
                require(context,isinstance(context,dict),'context')
                dec=db.execute('SELECT * FROM decisions WHERE id=? AND household_id=?',(decision_id,hid)).fetchone()
                if not dec: raise ApiError('not_found','Decision missing',404)
                old=db.execute('SELECT response_json,payload_hash,actor_id FROM mutation_receipts WHERE household_id=? AND op_id=?',(hid,op)).fetchone()
                payload_hash=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                if old:
                    if old['actor_id']!=actor or old['payload_hash']!=payload_hash: raise ApiError('conflict','Operation id reused',409)
                    return self.respond(json.loads(old['response_json']))
                if dec['version']!=version or dec['status']!='open': raise ApiError('conflict','Decision changed',409)
                if context.get('local_date')!=dec['local_date']: raise ApiError('validation','Decision date mismatch')
                user,pmap,probs,details,excluded=snapshot(db,actor,context)
                if not probs: return self.respond({'status':'empty','excluded':dict(Counter(excluded.values()))})
                pick=sample(probs,secrets.SystemRandom()); selected=pmap[pick]
                receipt={'roll_id':op,'decision_id':decision_id,'version':version+1,'restaurant_id':pick,'restaurant':selected['name'],'probability':probs[pick],'distribution':probs,'details':details[pick],'excluded':dict(Counter(excluded.values())),'model_version':MODEL_VERSION,'revision':user['revision']}
                db.execute('BEGIN IMMEDIATE')
                try:
                    if db.execute('UPDATE decisions SET version=version+1 WHERE id=? AND household_id=? AND version=? AND status="open"',(decision_id,hid,version)).rowcount!=1: raise ApiError('conflict','Decision changed',409)
                    db.execute('INSERT INTO rolls(id,household_id,decision_id,created_by,restaurant_id,probability,distribution_json,context_json,model_version,data_revision,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,datetime("now"))',(op,hid,decision_id,actor,pick,probs[pick],json.dumps(probs),json.dumps(context),MODEL_VERSION,user['revision']))
                    db.execute('INSERT INTO mutation_receipts VALUES(?,?,?,?,?,datetime("now"))',(hid,op,actor,payload_hash,json.dumps(receipt)))
                    db.execute('COMMIT')
                except Exception: db.execute('ROLLBACK');raise
                return self.respond(receipt,201)
            if len(parts)==6 and parts[3]=='decisions' and parts[5]=='accept' and self.command=='POST':
                did=uid(parts[4]);data=self.body();rid=uid(data.get('roll_id'));version=require(data.get('expected_version'),type(data.get('expected_version')) is int,'version')
                roll=db.execute('SELECT restaurant_id,context_json FROM rolls WHERE id=? AND household_id=? AND decision_id=?',(rid,hid,did)).fetchone()
                if not roll:raise ApiError('not_found','Roll missing from decision',404)
                latest=db.execute('SELECT id FROM rolls WHERE household_id=? AND decision_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1',(hid,did)).fetchone()
                if latest['id']!=rid:raise ApiError('conflict','A newer roll exists',409)
                context=json.loads(roll['context_json'])
                _,_,eligible,_,_=snapshot(db,actor,context)
                if rid and roll['restaurant_id'] not in eligible:raise ApiError('conflict','Place is no longer eligible',409)
                db.execute('BEGIN IMMEDIATE')
                try:
                    updated=db.execute("UPDATE decisions SET status='accepted',accepted_roll_id=?,version=version+1 WHERE id=? AND household_id=? AND status='open' AND version=?",(rid,did,hid,version))
                    if updated.rowcount!=1:raise ApiError('conflict','Decision changed',409)
                    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,));db.execute('COMMIT')
                except Exception:db.execute('ROLLBACK');raise
                return self.respond({'decision_id':did,'accepted_roll_id':rid,'restaurant_id':roll['restaurant_id'],'version':version+1})
            if len(parts)==6 and parts[3]=='rolls' and parts[5]=='feedback' and self.command=='PUT':
                rid=uid(parts[4]);data=self.body();response=require(data.get('response'),data.get('response') in {'accept','reject','skip'},'response');reason=data.get('reason');require(reason,reason is None or reason in {'mood','price','distance','closed','food','dietary','recent','other'},'reason')
                if not db.execute('SELECT 1 FROM rolls WHERE id=? AND household_id=?',(rid,hid)).fetchone():raise ApiError('not_found','Roll missing',404)
                expected=require(data.get('expected_version',0),type(data.get('expected_version',0)) is int,'version')
                db.execute('BEGIN IMMEDIATE')
                try:
                    old=db.execute('SELECT version FROM feedback WHERE household_id=? AND roll_id=? AND user_id=?',(hid,rid,actor)).fetchone()
                    if (old['version'] if old else 0)!=expected:raise ApiError('conflict','Feedback changed',409)
                    db.execute("INSERT INTO feedback(id,household_id,roll_id,user_id,response,reason,created_at) VALUES(?,?,?,?,?,?,datetime('now')) ON CONFLICT(roll_id,user_id) DO UPDATE SET response=excluded.response,reason=excluded.reason,version=feedback.version+1",(str(uuid.uuid4()),hid,rid,actor,response,reason))
                    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,));db.execute('COMMIT')
                except Exception:db.execute('ROLLBACK');raise
                return self.respond({'roll_id':rid,'version':expected+1})
            if path=='/api/v1/visits' and self.command=='GET':
                visits=rows(db,'SELECT * FROM visits WHERE household_id=? AND deleted_at IS NULL ORDER BY local_date DESC,id DESC LIMIT 50',(hid,))
                for visit in visits: visit['ratings']=rows(db,'SELECT user_id,stars,value_stars,version FROM ratings WHERE household_id=? AND visit_id=?',(hid,visit['id']))
                return self.respond({'visits':visits})
            if path=='/api/v1/visits' and self.command=='POST':
                data=self.body(); ident=uid(data.get('op_id')); d=local_date(data.get('local_date')).isoformat(); kind=data.get('meal_kind','dinner')
                require(kind,kind in {'dinner','lunch','dessert','home','other'},'meal kind')
                restaurant=uid(data['restaurant_id']) if data.get('restaurant_id') else None
                if kind not in {'home','other'} and not restaurant: raise ApiError('validation','Restaurant required')
                if restaurant and not db.execute('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(restaurant,hid)).fetchone(): raise ApiError('not_found','Restaurant missing',404)
                bill=cents(data.get('total_cents')); diners=require(data.get('diners',2),type(data.get('diners',2)) is int and 1<=data.get('diners',2)<=30,'diners')
                note=require(data.get('notes',''),isinstance(data.get('notes',''),str) and len(data.get('notes',''))<=2000,'notes')
                occasion=data.get('occasion'); require(occasion,occasion is None or occasion in {'fast','casual','friday','date','special','cake'},'occasion')
                payload_hash=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                db.execute('BEGIN IMMEDIATE')
                try:
                    old=db.execute('SELECT actor_id,payload_hash,response_json FROM mutation_receipts WHERE household_id=? AND op_id=?',(hid,ident)).fetchone()
                    if old:
                        if old['actor_id']!=actor or old['payload_hash']!=payload_hash: raise ApiError('conflict','Operation id reused',409)
                        db.execute('COMMIT');return self.respond(json.loads(old['response_json']))
                    db.execute("INSERT INTO visits(id,household_id,restaurant_id,meal_kind,local_date,occasion,total_cents,diners,notes,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,datetime('now'))",(ident,hid,restaurant,kind,d,occasion,bill,diners,note,actor))
                    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,))
                    result={'id':ident,'version':1}
                    db.execute('INSERT INTO mutation_receipts VALUES(?,?,?,?,?,datetime("now"))',(hid,ident,actor,payload_hash,json.dumps(result)))
                    db.execute('COMMIT')
                except Exception:db.execute('ROLLBACK');raise
                return self.respond(result,201)
            if len(parts)==5 and parts[3]=='visits' and self.command in {'PATCH','DELETE'}:
                vid=uid(parts[4]);data=self.body();expected=require(data.get('expected_version'),type(data.get('expected_version')) is int and data['expected_version']>=1,'version')
                visit=db.execute('SELECT * FROM visits WHERE id=? AND household_id=? AND deleted_at IS NULL',(vid,hid)).fetchone()
                if not visit:raise ApiError('not_found','Visit missing',404)
                fields={}
                if self.command=='PATCH':
                    allowed={'local_date','restaurant_id','total_cents','diners','notes','meal_kind','occasion'}
                    fields={k:v for k,v in data.items() if k not in {'expected_version','op_id'}}
                    require(fields,bool(fields) and set(fields)<=allowed,'visit fields')
                    values=dict(visit);values.update(fields)
                    local_date(values['local_date']);cents(values['total_cents'])
                    require(values['diners'],type(values['diners']) is int and 1<=values['diners']<=30,'diners')
                    require(values['notes'],isinstance(values['notes'],str) and len(values['notes'])<=2000,'notes')
                    require(values['meal_kind'],values['meal_kind'] in {'dinner','lunch','dessert','home','other'},'meal kind')
                    require(values['occasion'],values['occasion'] is None or values['occasion'] in {'fast','casual','friday','date','special','cake'},'occasion')
                    if values['meal_kind'] not in {'home','other'} and not values['restaurant_id']:raise ApiError('validation','Restaurant required')
                    if values['restaurant_id'] and not db.execute('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(uid(values['restaurant_id']),hid)).fetchone():raise ApiError('not_found','Restaurant missing',404)
                db.execute('BEGIN IMMEDIATE')
                try:
                    if self.command=='DELETE':
                        changed=db.execute("UPDATE visits SET deleted_at=datetime('now'),version=version+1 WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL",(vid,hid,expected))
                    else:
                        sql='UPDATE visits SET '+','.join(k+'=?' for k in fields)+',version=version+1 WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL'
                        changed=db.execute(sql,(*fields.values(),vid,hid,expected))
                    if changed.rowcount!=1:raise ApiError('conflict','Visit changed',409)
                    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,));db.execute('COMMIT')
                except Exception:db.execute('ROLLBACK');raise
                return self.respond({'id':vid,'version':expected+1,'deleted':self.command=='DELETE'})
            if len(parts)==6 and parts[3]=='visits' and parts[5]=='rating' and self.command=='PUT':
                vid=uid(parts[4]);data=self.body();stars=require(data.get('stars'),type(data.get('stars')) is int and 1<=data['stars']<=5,'stars')
                v=db.execute('SELECT * FROM visits WHERE id=? AND household_id=? AND deleted_at IS NULL',(vid,hid)).fetchone()
                if not v:raise ApiError('not_found','Visit missing',404)
                expected=data.get('expected_version',0)
                require(expected,type(expected) is int and expected>=0,'version')
                db.execute('BEGIN IMMEDIATE')
                try:
                    old=db.execute('SELECT version FROM ratings WHERE visit_id=? AND user_id=? AND household_id=?',(vid,actor,hid)).fetchone()
                    if (old['version'] if old else 0)!=expected:raise ApiError('conflict','Rating changed',409)
                    db.execute("INSERT INTO ratings(household_id,visit_id,user_id,stars,updated_at,version) VALUES(?,?,?,?,datetime('now'),1) ON CONFLICT(visit_id,user_id) DO UPDATE SET stars=excluded.stars,updated_at=excluded.updated_at,version=ratings.version+1",(hid,vid,actor,stars))
                    db.execute('UPDATE households SET revision=revision+1 WHERE id=?',(hid,));db.execute('COMMIT')
                except Exception:db.execute('ROLLBACK');raise
                return self.respond({'visit_id':vid,'version':expected+1})
            if path=='/api/v1/stats' and self.command=='GET':
                summary=db.execute("SELECT COUNT(*) dinners,COUNT(total_cents) known_bills,COALESCE(SUM(total_cents),0) known_spend_cents FROM visits WHERE household_id=? AND meal_kind='dinner' AND deleted_at IS NULL",(hid,)).fetchone()
                ratings=rows(db,"SELECT r.user_id,COUNT(*) count,AVG(r.stars) mean FROM ratings r JOIN visits v ON v.id=r.visit_id AND v.household_id=r.household_id WHERE v.household_id=? AND v.meal_kind='dinner' AND v.deleted_at IS NULL GROUP BY r.user_id",(hid,))
                return self.respond({'observed':dict(summary),'ratings':ratings})
            raise ApiError('not_found','Endpoint missing',404)
        finally:db.close()
    def static(self,path):
        file=(PUBLIC / path.lstrip('/')).resolve()
        if path=='/' or not file.is_file() or PUBLIC not in file.parents: file=PUBLIC/'index.html'
        if not file.is_file():raise ApiError('not_found','Build frontend first',404)
        types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.webmanifest':'application/manifest+json','.svg':'image/svg+xml'}
        body=file.read_bytes();self.send_response(200);self.send_header('Content-Type',types.get(file.suffix,'application/octet-stream'));self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self): self.handle_request()
    def do_POST(self): self.handle_request()
    def do_PUT(self): self.handle_request()
    def do_PATCH(self): self.handle_request()
    def do_DELETE(self): self.handle_request()
    def handle_request(self):
        try:self.dispatch()
        except ApiError as e:self.respond({'error':{'code':e.code,'message':e.message}},e.status)
        except (sqlite3.Error,KeyError,TypeError) as e:
            # Never expose SQL or payload internals to clients.
            self.respond({'error':{'code':'server_error','message':'Request could not be completed'}},500)

if __name__=='__main__':
    init(DB_PATH).close()
    ThreadingHTTPServer(('127.0.0.1',int(os.environ.get('PORT','8787'))),Handler).serve_forever()

