"""Cloudflare Python entry point. Private routes fail closed until implemented."""
import hashlib
import hmac
import json
import math
import time
import uuid
from datetime import date
from http.cookies import SimpleCookie
from urllib.parse import urlsplit
from workers import WorkerEntrypoint, Response
from js import crypto
from d1 import D1
from worker_model import recommend
from model import sample
from backup import export_backup,validate_backup,restore_statements
from catalog_import import prepare as prepare_catalog,statements as catalog_statements
from hours import validate_schedule,validate_arrival
from passwords import username
from scram_auth import first_username,server as scram_server,finish as scram_finish
from catalog_details import profile as check_profile,menu as check_menu,branch as check_branch,enrichment as prepare_enrichment,statements as enrichment_statements,PROFILE,MENU,BRANCH

HEADERS={
    'Content-Type':'application/json; charset=utf-8',
    'Cache-Control':'no-store',
    'X-Content-Type-Options':'nosniff',
    'Referrer-Policy':'no-referrer',
    'Content-Security-Policy':"default-src 'self'; object-src 'none'; frame-ancestors 'none'",
    'Strict-Transport-Security':'max-age=31536000',
}

def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def random_id():return str(crypto.randomUUID())
def token():return random_id().replace('-','')+random_id().replace('-','')
class Error(Exception):
    def __init__(self,message,status=400):self.message=message;self.status=status
def check(value,message='Invalid input'):
    if not value:raise Error(message)
def ident(value):
    try:return str(uuid.UUID(value))
    except Exception:raise Error('Invalid identifier')
def cents(value):
    check(value is None or type(value) is int and 0<=value<=100000000,'Invalid cents');return value
def context_check(c):
    check(isinstance(c,dict));check(type(c.get('local_date')) is str)
    try:date.fromisoformat(c['local_date'])
    except ValueError:raise Error('Invalid date')
    check(c.get('mode','auto') in {'auto','everyday','friday','date','special','cake'})
    e=c.get('exploration',.25);check(type(e) in (float,int) and math.isfinite(e) and 0<=e<=1)
    cents(c.get('budget_cents'))
    for key in ('allow_special','allow_unknown_hours','allow_unknown_price','fairness'):
        if key in c:check(type(c[key]) is bool)
    check(isinstance(c.get('veto_ids',[]),list) and len(c.get('veto_ids',[]))<=200)
    for v in c.get('veto_ids',[]):ident(v)
    validate_arrival(c)

async def body(request,limit=65536):
    if isinstance(request,BufferedRequest):return request.value
    length=request.headers.get('Content-Length')
    if length and int(length)>limit:raise Error('Body too large',413)
    text=await request.text()
    if len(text.encode())>limit:raise Error('Body too large',413)
    try:value=json.loads(text)
    except Exception:raise Error('Invalid JSON')
    check(isinstance(value,dict));return value

class BufferedRequest:
    def __init__(self,value):self.value=value

def payload_digest(user,data):return digest(json.dumps({'route':user.get('_mutation_path'),'data':data},sort_keys=True,separators=(',',':'),allow_nan=False))

async def mutation(db,user,data,statements,result):
    op=ident(data.get('op_id'));hid=user['household_id'];actor=user['user_id']
    payload_hash=payload_digest(user,data)
    old=await db.first('SELECT * FROM mutation_receipts WHERE household_id=? AND op_id=? AND actor_id=?',(hid,op,actor))
    if old:
        if old['actor_id']!=actor or old['payload_hash']!=payload_hash:raise Error('Operation identifier reused',409)
        return json.loads(old['response_json'])
    commands=[('INSERT INTO mutation_receipts VALUES(?,?,?,?,?,datetime("now"))',(hid,op,actor,payload_hash,json.dumps(result)))]+statements+[
        ('UPDATE households SET revision=revision+1 WHERE id=?',(hid,)),
        ('DELETE FROM write_guard WHERE op_id=?',(op,))]
    try:await db.batch(commands)
    except Exception as error:
        if getattr(db,'local_test',False):print('Synthetic local mutation error:',str(error)[:400])
        old=await db.first('SELECT * FROM mutation_receipts WHERE household_id=? AND op_id=? AND actor_id=?',(hid,op,actor))
        if old and old['actor_id']==actor and old['payload_hash']==payload_hash:return json.loads(old['response_json'])
        raise Error('Conflicting write; refresh before retrying',409)
    return result

def guard(op,sql,params):return ('INSERT INTO write_guard(op_id,ok) SELECT ?,CASE WHEN ('+sql+') THEN 1 ELSE 0 END',(op,*params))
def reply(value,status=200,cookie=None):
    headers=dict(HEADERS)
    if cookie:headers['Set-Cookie']=cookie
    return Response(json.dumps(value,allow_nan=False),status=status,headers=headers)

class Default(WorkerEntrypoint):
    async def fetch(self,request):
        url=urlsplit(request.url)
        if not url.path.startswith('/api/'):
            return await self.env.ASSETS.fetch(request)
        db=D1(self.env.DB)
        db.local_test=url.hostname in {'localhost','127.0.0.1'}
        try:
            if url.path=='/api/v1/health':
                await db.first('SELECT 1 AS ready')
                return reply({'ok':True,'runtime':'python-worker','model_version':'v1.1-worker'})
            if request.method not in {'GET','HEAD'}:
                if request.headers.get('Origin')!=url.scheme+'://'+url.netloc:raise Error('Origin required',403)
            path=url.path;method=request.method
            if path in {'/api/v1/auth/scram/begin','/api/v1/auth/scram/finish'} and method=='POST':
                data=await body(request)
                config=await db.first('SELECT dummy_seed FROM auth_config WHERE id=1')
                if not config:
                    await db.run('INSERT OR IGNORE INTO auth_config(id,dummy_seed) VALUES(1,?)',(token(),))
                    config=await db.first('SELECT dummy_seed FROM auth_config WHERE id=1')
                if path.endswith('/begin'):
                    bucket=digest((request.headers.get('CF-Connecting-IP') or 'local')+':'+str(int(time.time())//600))
                    await db.run('INSERT INTO login_attempts(bucket_hash,attempts,expires_at) VALUES(?,1,?) ON CONFLICT(bucket_hash) DO UPDATE SET attempts=attempts+1',(bucket,int(time.time())+1200))
                    attempt=await db.first('SELECT attempts FROM login_attempts WHERE bucket_hash=?',(bucket,))
                    if attempt['attempts']>12:raise Error('Try again later',429)
                    await db.run('DELETE FROM login_attempts WHERE expires_at<?',(int(time.time()),))
                    try:name=first_username(data.get('first'))
                    except Exception:raise Error('Invalid username or password',401)
                    record=await db.first('SELECT p.* FROM scram_credentials p JOIN users u ON u.id=p.user_id AND u.household_id=p.household_id WHERE p.username=? AND u.active=1',(name,))
                    nonce=token();challenge=random_id()
                    try:s=scram_server(record,name,config['dummy_seed'],nonce,data['first']);first=s.get_server_first()
                    except Exception:raise Error('Invalid username or password',401)
                    await db.batch([('DELETE FROM scram_challenges WHERE expires_at<?',(int(time.time()),)),('INSERT INTO scram_challenges(id,username,client_first,server_nonce,credential_version,expires_at) VALUES(?,?,?,?,?,?)',(challenge,name,data['first'],nonce,record['version'] if record else 0,int(time.time())+120))])
                    return reply({'challenge_id':challenge,'server_first':first})
                cid=ident(data.get('challenge_id'))
                challenge=await db.first('UPDATE scram_challenges SET used_at=? WHERE id=? AND used_at IS NULL AND expires_at>=? RETURNING *',(int(time.time()),cid,int(time.time())))
                if not challenge:raise Error('Invalid username or password',401)
                record=await db.first('SELECT p.* FROM scram_credentials p JOIN users u ON u.id=p.user_id AND u.household_id=p.household_id WHERE p.username=? AND u.active=1',(challenge['username'],))
                try:final=scram_finish(record,challenge,config['dummy_seed'],data.get('final'))
                except Exception:raise Error('Invalid username or password',401)
                raw=token();csrf=digest('csrf:'+raw)
                await db.run("INSERT INTO sessions(id_hash,user_id,created_at,expires_at) VALUES(?,?,datetime('now'),datetime('now','+30 days'))",(digest(raw),record['user_id']))
                return reply({'csrf':csrf,'server_final':final},cookie='__Host-boofood='+raw+'; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')
            if path=='/api/v1/auth/login' and method=='POST':
                data=await body(request)
                # Short-lived IP bucket hashes, no raw addresses retained.
                bucket=digest((request.headers.get('CF-Connecting-IP') or 'local')+':'+str(int(time.time())//600))
                await db.run('INSERT INTO login_attempts(bucket_hash,attempts,expires_at) VALUES(?,1,?) ON CONFLICT(bucket_hash) DO UPDATE SET attempts=attempts+1',(bucket,int(time.time())+1200))
                attempt=await db.first('SELECT attempts FROM login_attempts WHERE bucket_hash=?',(bucket,))
                if attempt['attempts']>12:raise Error('Try again later',429)
                await db.run('DELETE FROM login_attempts WHERE expires_at<?',(int(time.time()),))
                if 'username' in data or 'password' in data:raise Error('Reload BooFood to use the current sign-in screen',400)
                key=data.get('key');check(isinstance(key,str) and 32<=len(key)<=256,'Invalid credentials')
                user=await db.first('SELECT u.id FROM login_keys k JOIN users u ON u.id=k.user_id WHERE k.key_hash=? AND k.revoked_at IS NULL AND u.active=1',(digest(key),))
                if not user:raise Error('Invalid username or password',401)
                raw=token();csrf=digest('csrf:'+raw)
                await db.run("INSERT INTO sessions(id_hash,user_id,created_at,expires_at) VALUES(?,?,datetime('now'),datetime('now','+30 days'))",(digest(raw),user['id']))
                return reply({'csrf':csrf},cookie='__Host-boofood='+raw+'; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')
            jar=SimpleCookie();jar.load(request.headers.get('Cookie') or '')
            cookie=jar.get('__Host-boofood')
            if not cookie:raise Error('Sign in required',401)
            raw=cookie.value
            user=await db.first("SELECT s.id_hash,s.user_id,u.household_id,u.display_name,u.role,h.revision FROM sessions s JOIN users u ON u.id=s.user_id JOIN households h ON h.id=u.household_id WHERE s.id_hash=? AND s.revoked_at IS NULL AND s.expires_at>datetime('now') AND u.active=1",(digest(raw),))
            if not user:raise Error('Sign in required',401)
            hid=user['household_id'];actor=user['user_id']
            if method not in {'GET','HEAD'} and not hmac.compare_digest(request.headers.get('X-CSRF-Token') or '',digest('csrf:'+raw)):raise Error('CSRF token required',403)
            user['_mutation_path']=method+':'+path
            if method in {'POST','PUT','PATCH','DELETE'} and path!='/api/v1/auth/logout' and not path.startswith('/api/v1/sessions/'):
                parsed=await body(request,1000000 if path.startswith(('/api/v1/import/','/api/v1/catalog/')) else 65536)
                request=BufferedRequest(parsed)
                if parsed.get('op_id'):
                    op=ident(parsed['op_id']);old=await db.first('SELECT * FROM mutation_receipts WHERE household_id=? AND op_id=? AND actor_id=?',(hid,op,actor))
                    if old:
                        if old['actor_id']!=actor or old['payload_hash']!=payload_digest(user,parsed):raise Error('Operation identifier reused',409)
                        return reply(json.loads(old['response_json']))
            if path=='/api/v1/me' and method=='GET':return reply({'id':actor,'household_id':hid,'name':user['display_name'],'role':user['role'],'revision':user['revision'],'csrf':digest('csrf:'+raw)})
            catalog_parts=path.split('/')
            if len(catalog_parts)==5 and catalog_parts[3]=='locations' and method=='PUT':
                lid=ident(catalog_parts[4]);data=await body(request);op=ident(data.get('op_id'));version=data.get('expected_version');check(type(version) is int and version>=1)
                check(set(data)<=set(BRANCH)|{'op_id','expected_version','schedule'})
                before=await db.first('SELECT l.* FROM locations l JOIN restaurants r ON r.id=l.restaurant_id AND r.household_id=l.household_id WHERE l.id=? AND l.household_id=? AND l.deleted_at IS NULL AND r.deleted_at IS NULL',(lid,hid))
                if not before:raise Error('Branch missing',404)
                value=check_branch({k:data.get(k) for k in BRANCH});rid=before['restaurant_id']
                location_columns=['label','address','map_url','website_url','menu_url'];detail_columns=['phone','hours_source_url','source_kind','uncertainty']
                commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM locations WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',(lid,hid,version)),('UPDATE locations SET '+','.join(k+'=?' for k in location_columns)+',version=version+1 WHERE id=? AND household_id=?',(*[value[k] for k in location_columns],lid,hid)),('INSERT INTO location_details(location_id,household_id,'+','.join(detail_columns)+') VALUES('+','.join('?' for _ in range(len(detail_columns)+2))+') ON CONFLICT(location_id) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in detail_columns)+',version=location_details.version+1',(lid,hid,*[value[k] for k in detail_columns])),('UPDATE restaurants SET version=version+1 WHERE id=? AND household_id=?',(rid,hid))]
                if 'schedule' in data:
                    schedule=data['schedule'];check(isinstance(schedule,dict) and set(schedule)<={'known','checked_at','intervals'} and type(schedule.get('known')) is bool)
                    checked=schedule.get('checked_at') if schedule['known'] else None
                    if schedule['known']:check(isinstance(checked,str));date.fromisoformat(checked)
                    periods=validate_schedule(schedule.get('intervals',[]));rows=[{'id':str(uuid.uuid5(uuid.NAMESPACE_URL,lid+'/'+str(a)+'/'+str(b))),'location_id':lid,'start_minute':a,'end_minute':b} for a,b in periods]
                    commands.extend([('UPDATE locations SET hours_checked_at=? WHERE id=? AND household_id=?',(checked,lid,hid)),('UPDATE location_details SET verified_at=? WHERE location_id=? AND household_id=?',(checked,lid,hid)),('DELETE FROM hours_intervals WHERE location_id=?',(lid,)),("INSERT INTO hours_intervals(id,location_id,start_minute,end_minute) SELECT json_extract(value,'$.id'),json_extract(value,'$.location_id'),json_extract(value,'$.start_minute'),json_extract(value,'$.end_minute') FROM json_each(?)",(json.dumps(rows),))])
                return reply(await mutation(db,user,data,commands,{'id':lid,'version':version+1}))
            if path in {'/api/v1/catalog/enrichment/validate','/api/v1/catalog/enrichment/commit'} and method=='POST':
                if user['role']!='owner':raise Error('Owner account required',403)
                data=await body(request);existing={x['id'] for x in await db.all('SELECT id FROM restaurants WHERE household_id=? AND deleted_at IS NULL',(hid,))};existing_locations={x['id'] for x in await db.all('SELECT id FROM locations WHERE household_id=?',(hid,))}
                tables,summary=prepare_enrichment(data,hid,existing,existing_locations)
                if path.endswith('/validate'):return reply({'summary':summary,'revision':user['revision']})
                check(data.get('confirm') is True);revision=data.get('expected_revision');check(type(revision) is int);op=ident(data.get('op_id'))
                return reply(await mutation(db,user,data,[guard(op,'SELECT EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)',(hid,revision))]+enrichment_statements(tables),{'imported':summary}))
            if len(catalog_parts)==6 and catalog_parts[3]=='restaurants' and catalog_parts[5]=='details' and method=='GET':
                rid=ident(catalog_parts[4]);restaurant=await db.first('SELECT * FROM restaurants WHERE household_id=? AND id=? AND deleted_at IS NULL',(hid,rid))
                if not restaurant:raise Error('Place missing',404)
                value=await db.first('SELECT * FROM restaurant_profiles WHERE household_id=? AND restaurant_id=?',(hid,rid))
                locations=await db.all('SELECT l.*,d.phone,d.hours_source_url,d.source_kind,d.uncertainty,d.version details_version FROM locations l LEFT JOIN location_details d ON d.location_id=l.id AND d.household_id=l.household_id WHERE l.household_id=? AND l.restaurant_id=? AND l.deleted_at IS NULL',(hid,rid))
                intervals=await db.all('SELECT h.* FROM hours_intervals h JOIN locations l ON l.id=h.location_id WHERE l.household_id=? AND l.restaurant_id=? AND l.deleted_at IS NULL',(hid,rid))
                exceptions=await db.all('SELECT e.* FROM hours_exceptions e JOIN locations l ON l.id=e.location_id WHERE l.household_id=? AND l.restaurant_id=?',(hid,rid))
                items=await db.all('SELECT * FROM menu_items WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL ORDER BY vendor,category,name LIMIT 100',(hid,rid))
                visits_summary=await db.first("SELECT COUNT(*) count,MAX(local_date) last_visit FROM visits WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL AND meal_kind='dinner'",(hid,rid))
                counts=await db.all("SELECT r.user_id,r.stars,COUNT(*) n FROM ratings r JOIN visits v ON v.id=r.visit_id AND v.household_id=r.household_id WHERE v.household_id=? AND v.restaurant_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' GROUP BY r.user_id,r.stars",(hid,rid))
                priors=await db.all('SELECT * FROM prior_preferences WHERE household_id=? AND restaurant_id=?',(hid,rid));people=await db.all('SELECT id,display_name FROM users WHERE household_id=? AND active=1',(hid,));preferences=[]
                from model import Posterior
                for person in people:
                    prior=next((x for x in priors if x['user_id']==person['id']),None);posterior=Posterior.prior(prior['target'] if prior else .5,prior['strength'] if prior else (4 if restaurant['initial_tried']==1 else 2));observations=0
                    for count in counts:
                        if count['user_id']==person['id']:posterior=posterior.observe(count['stars'],count['n']);observations+=count['n']
                    preferences.append({'name':person['display_name'],'own':person['id']==actor,'mean':posterior.mean,'variance':posterior.variance,'observations':observations})
                return reply({'restaurant':restaurant,'profile':value,'locations':locations,'intervals':intervals,'exceptions':exceptions,'menu_items':items,'visits':visits_summary,'preferences':preferences})
            if len(catalog_parts)==6 and catalog_parts[3]=='restaurants' and catalog_parts[5]=='profile' and method=='PUT':
                rid=ident(catalog_parts[4]);data=await body(request);op=ident(data.get('op_id'));version=data.get('expected_version');check(type(version) is int and version>=0)
                if not await db.first('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(rid,hid)):raise Error('Place missing',404)
                value=check_profile({k:v for k,v in data.items() if k in PROFILE});check(set(data)<=set(PROFILE)|{'op_id','expected_version'})
                if version==0:
                    commands=[guard(op,'SELECT NOT EXISTS(SELECT 1 FROM restaurant_profiles WHERE restaurant_id=?)',(rid,)),('INSERT INTO restaurant_profiles(restaurant_id,household_id,'+','.join(PROFILE)+') VALUES('+','.join('?' for _ in range(len(PROFILE)+2))+')',(rid,hid,*[value[k] for k in PROFILE]))]
                else:
                    commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM restaurant_profiles WHERE restaurant_id=? AND household_id=? AND version=?)',(rid,hid,version)),('UPDATE restaurant_profiles SET '+','.join(k+'=?' for k in PROFILE)+',version=version+1 WHERE restaurant_id=? AND household_id=?',(*[value[k] for k in PROFILE],rid,hid))]
                return reply(await mutation(db,user,data,commands,{'id':rid,'version':version+1}))
            menu_create=len(catalog_parts)==6 and catalog_parts[3]=='restaurants' and catalog_parts[5]=='menu-items' and method=='POST'
            menu_edit=len(catalog_parts)==5 and catalog_parts[3]=='menu-items' and method in {'PATCH','DELETE'}
            if menu_create or menu_edit:
                data=await body(request);op=ident(data.get('op_id'))
                if menu_create:
                    rid=ident(catalog_parts[4]);mid=ident(data.get('id') or op);version=0;before={}
                else:
                    mid=ident(catalog_parts[4]);before=await db.first('SELECT * FROM menu_items WHERE id=? AND household_id=? AND deleted_at IS NULL',(mid,hid))
                    if not before:raise Error('Menu item missing',404)
                    rid=before['restaurant_id'];version=data.get('expected_version');check(type(version) is int and version>=1)
                if not await db.first('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(rid,hid)):raise Error('Place missing',404)
                check(set(data)<=set(MENU)|{'op_id','expected_version','id'})
                if method=='DELETE':
                    commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM menu_items WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',(mid,hid,version)),("UPDATE menu_items SET deleted_at=datetime('now'),version=version+1 WHERE id=? AND household_id=?",(mid,hid))]
                else:
                    value=check_menu({k:data.get(k,before.get(k)) for k in MENU if k in data or k in before})
                    if value['location_id'] and not await db.first('SELECT 1 FROM locations WHERE id=? AND restaurant_id=? AND household_id=? AND deleted_at IS NULL',(value['location_id'],rid,hid)):raise Error('Branch mismatch',400)
                    if menu_create:
                        commands=[guard(op,'SELECT (SELECT COUNT(*) FROM menu_items WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL)<60',(hid,rid)),('INSERT INTO menu_items(id,household_id,restaurant_id,'+','.join(MENU)+') VALUES('+','.join('?' for _ in range(len(MENU)+3))+')',(mid,hid,rid,*[value[k] for k in MENU]))]
                    else:
                        commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM menu_items WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',(mid,hid,version)),('UPDATE menu_items SET '+','.join(k+'=?' for k in MENU)+',version=version+1 WHERE id=? AND household_id=?',(*[value[k] for k in MENU],mid,hid))]
                return reply(await mutation(db,user,data,commands,{'id':mid,'version':version+1}),201 if menu_create else 200)
            if path=='/api/v1/export' and method=='GET':
                before=user['revision'];value=await export_backup(db,hid)
                current=await db.first('SELECT revision FROM households WHERE id=?',(hid,))
                if current['revision']!=before:raise Error('Data changed during export; retry',409)
                return reply({'backup':value,'revision':before})
            if path in {'/api/v1/catalog/import/validate','/api/v1/catalog/import/commit'} and method=='POST':
                if user['role']!='owner':raise Error('Owner account required',403)
                data=await body(request);people=await db.all("SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id",(hid,))
                tables,summary=prepare_catalog(data.get('rows'),hid,[p['id'] for p in people])
                if path.endswith('/validate'):return reply({'summary':summary,'revision':user['revision']})
                check(data.get('confirm') is True,'Explicit confirmation required');op=ident(data.get('op_id'));revision=data.get('expected_revision');check(type(revision) is int and revision>=0)
                statements=[guard(op,'SELECT EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)',(hid,revision))]+catalog_statements(tables)
                return reply(await mutation(db,user,data,statements,{'imported':summary,'version':1}))
            if path in {'/api/v1/import/validate','/api/v1/import/commit'} and method=='POST':
                if user['role']!='owner':raise Error('Owner account required',403)
                data=await body(request,1000000);value=data.get('backup');check(isinstance(value,dict),'Backup required')
                users={p['id'] for p in await db.all('SELECT id FROM users WHERE household_id=?',(hid,))}
                summary=validate_backup(value,hid,users)
                if path.endswith('/validate'):return reply({'summary':summary,'revision':user['revision']})
                check(data.get('confirm') is True,'Explicit confirmation required');op=ident(data.get('op_id'));revision=data.get('expected_revision');check(type(revision) is int and revision>=0)
                statements=[guard(op,'SELECT EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)',(hid,revision))]+restore_statements(value,hid)
                return reply(await mutation(db,user,data,statements,{'restored':summary,'version':1}))
            if path=='/api/v1/auth/logout' and method=='POST':
                await db.run("UPDATE sessions SET revoked_at=datetime('now') WHERE id_hash=?",(user['id_hash'],))
                return reply({'ok':True},cookie='__Host-boofood=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
            if path=='/api/v1/restaurants' and method=='GET':return reply({'restaurants':await db.all('SELECT id,name,category,state,price_low_cents,price_high_cents,dietary_status,initial_tried,notes,version FROM restaurants WHERE household_id=? AND deleted_at IS NULL ORDER BY name LIMIT 200',(hid,))})
            parts=path.split('/')
            if len(parts)==6 and parts[3]=='restaurants' and parts[5]=='schedule' and method in {'GET','PUT'}:
                rid=ident(parts[4]);place=await db.first('SELECT version FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(rid,hid))
                if not place:raise Error('Place missing',404)
                lid=str(uuid.uuid5(uuid.NAMESPACE_URL,rid+'/primary-location'))
                loc=await db.first('SELECT hours_checked_at FROM locations WHERE id=? AND household_id=? AND restaurant_id=?',(lid,hid,rid))
                if method=='GET':
                    periods=await db.all('SELECT start_minute,end_minute FROM hours_intervals WHERE location_id=? ORDER BY start_minute',(lid,)) if loc else []
                    return reply({'known':bool(loc and loc['hours_checked_at']),'checked_at':loc['hours_checked_at'] if loc else None,'intervals':[[p['start_minute'],p['end_minute']] for p in periods],'version':place['version']})
                data=await body(request);op=ident(data.get('op_id'));version=data.get('expected_version');check(type(version) is int and version>0)
                check(type(data.get('known')) is bool);periods=validate_schedule(data.get('intervals',[]));checked=data.get('checked_at') if data['known'] else None
                if checked:date.fromisoformat(checked)
                if data['known']:check(isinstance(checked,str),'Verification date required')
                rows=[{'id':str(uuid.uuid5(uuid.NAMESPACE_URL,lid+'/'+str(a)+'/'+str(b))),'location_id':lid,'start_minute':a,'end_minute':b} for a,b in periods]
                statements=[guard(op,'SELECT EXISTS(SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL) AND (NOT EXISTS(SELECT 1 FROM locations WHERE id=?) OR EXISTS(SELECT 1 FROM locations WHERE id=? AND household_id=? AND restaurant_id=?))',(rid,hid,version,lid,lid,hid,rid)),
                    ("INSERT INTO locations(id,household_id,restaurant_id,label,hours_checked_at) VALUES(?,?,?,'Primary branch',?) ON CONFLICT(id) DO UPDATE SET hours_checked_at=excluded.hours_checked_at,version=locations.version+1",(lid,hid,rid,checked)),
                    ('DELETE FROM hours_intervals WHERE location_id=?',(lid,)),
                    ("INSERT INTO hours_intervals(id,location_id,start_minute,end_minute) SELECT json_extract(value,'$.id'),json_extract(value,'$.location_id'),json_extract(value,'$.start_minute'),json_extract(value,'$.end_minute') FROM json_each(?)",(json.dumps(rows),)),
                    ('UPDATE restaurants SET version=version+1 WHERE id=? AND household_id=?',(rid,hid))]
                return reply(await mutation(db,user,data,statements,{'id':rid,'version':version+1}))
            if path=='/api/v1/restaurants' and method=='POST' or len(parts)==5 and parts[3]=='restaurants' and method=='PATCH':
                data=await body(request);op=ident(data.get('op_id'));creating=method=='POST';rid=ident(data.get('id') if creating else parts[4]);version=data.get('expected_version')
                before={} if creating else await db.first('SELECT * FROM restaurants WHERE household_id=? AND id=? AND deleted_at IS NULL',(hid,rid))
                if before is None:raise Error('Place missing',404)
                allowed={'name','category','state','price_low_cents','price_high_cents','dietary_status','initial_tried','notes'}
                check(set(data)<=(allowed|{'op_id','id','expected_version'}))
                fields={k:v for k,v in data.items() if k in allowed};values={'state':'experimental','dietary_status':'unknown','initial_tried':None,'notes':'','price_low_cents':None,'price_high_cents':None,**before,**fields}
                check(isinstance(values.get('name'),str) and 1<=len(values['name'].strip())<=120)
                check(values.get('category') in {'fast','casual','friday','date','special','cake'})
                check(values['state'] in {'active','experimental','paused','excluded'} and values['dietary_status'] in {'eligible','unknown','blocked'})
                check(values['initial_tried'] is None or type(values['initial_tried']) is int and values['initial_tried'] in (0,1))
                check(isinstance(values['notes'],str) and len(values['notes'])<=2000)
                low=cents(values['price_low_cents']);high=cents(values['price_high_cents']);check(low is None or high is None or low<=high)
                if creating:
                    check((await db.first('SELECT COUNT(*) n FROM restaurants WHERE household_id=? AND deleted_at IS NULL',(hid,)))['n']<200)
                    cols=list(allowed);args=[values[c] for c in cols]
                    statements=[('INSERT INTO restaurants(id,household_id,'+','.join(cols)+') VALUES('+','.join('?' for _ in range(2+len(cols)))+')',(rid,hid,*args))]
                else:
                    check(type(version) is int and version>0)
                    statements=[guard(op,'SELECT EXISTS(SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',(rid,hid,version)),('UPDATE restaurants SET '+','.join(k+'=?' for k in fields)+',version=version+1 WHERE id=? AND household_id=?',(*fields.values(),rid,hid))]
                return reply(await mutation(db,user,data,statements,{'id':rid,'version':1 if creating else version+1}),201 if creating else 200)
            if path=='/api/v1/visits' and method=='GET':
                visits=await db.all('SELECT * FROM visits WHERE household_id=? AND deleted_at IS NULL ORDER BY local_date DESC,id DESC LIMIT 50',(hid,))
                ratings=await db.all('SELECT r.visit_id,r.user_id,r.stars,r.value_stars,r.version FROM ratings r WHERE r.household_id=? AND r.visit_id IN (SELECT id FROM visits WHERE household_id=? AND deleted_at IS NULL ORDER BY local_date DESC,id DESC LIMIT 50)',(hid,hid))
                for v in visits:v['ratings']=[r for r in ratings if r['visit_id']==v['id']]
                return reply({'visits':visits})
            if path=='/api/v1/visits' and method=='POST':
                data=await body(request);op=ident(data.get('op_id'));kind=data.get('meal_kind','dinner');check(kind in {'dinner','lunch','home','dessert','other'})
                day=data.get('local_date');context_check({'local_date':day})
                rid=ident(data['restaurant_id']) if data.get('restaurant_id') else None
                check(rid is not None or kind in {'home','other'},'Place required')
                if rid and not await db.first('SELECT 1 FROM restaurants WHERE household_id=? AND id=? AND deleted_at IS NULL',(hid,rid)):raise Error('Place missing',404)
                bill=cents(data.get('total_cents'));diners=data.get('diners',2);check(type(diners) is int and 1<=diners<=30)
                notes=data.get('notes','');check(isinstance(notes,str) and len(notes)<=2000)
                result=await mutation(db,user,data,[("INSERT INTO visits(id,household_id,restaurant_id,meal_kind,local_date,total_cents,diners,notes,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,datetime('now'))",(op,hid,rid,kind,day,bill,diners,notes,actor))],{'id':op,'version':1})
                return reply(result,201)
            parts=path.split('/')
            if path=='/api/v1/decisions' and method=='GET':
                decisions=await db.all('SELECT * FROM decisions WHERE household_id=? ORDER BY created_at DESC LIMIT 20',(hid,))
                rolls=await db.all('SELECT ro.*,r.name restaurant FROM rolls ro JOIN restaurants r ON r.id=ro.restaurant_id AND r.household_id=ro.household_id WHERE ro.household_id=? ORDER BY ro.created_at DESC,ro.id DESC LIMIT 200',(hid,))
                for d in decisions:
                    latest=next((r for r in rolls if r['decision_id']==d['id']),None)
                    if latest:d['latest_roll']=latest
                return reply({'decisions':decisions})
            if path=='/api/v1/decisions' and method=='POST':
                data=await body(request);day=data.get('local_date');context_check({'local_date':day})
                existing=await db.first("SELECT * FROM decisions WHERE household_id=? AND local_date=? AND status IN ('open','accepted')",(hid,day))
                if existing:return reply({'decision':existing})
                did=random_id()
                try:await db.batch([("INSERT INTO decisions(id,household_id,local_date,context_json,status,created_at) VALUES(?,?,?,'{}','open',datetime('now'))",(did,hid,day)),('UPDATE households SET revision=revision+1 WHERE id=?',(hid,))])
                except Exception:
                    existing=await db.first("SELECT * FROM decisions WHERE household_id=? AND local_date=? AND status IN ('open','accepted')",(hid,day))
                    if existing:return reply({'decision':existing})
                    raise
                return reply({'decision':await db.first('SELECT * FROM decisions WHERE id=? AND household_id=?',(did,hid))},201)
            if len(parts)==6 and parts[3]=='decisions' and parts[5]=='roll' and method=='POST':
                did=ident(parts[4]);data=await body(request);op=ident(data.get('op_id'));version=data.get('expected_version');check(type(version) is int and version>0)
                c=data.get('context');context_check(c)
                old=await db.first('SELECT * FROM mutation_receipts WHERE household_id=? AND op_id=? AND actor_id=?',(hid,op,actor))
                if old:
                    check(old['actor_id']==actor and old['payload_hash']==payload_digest(user,data),'Operation identifier reused')
                    return reply(json.loads(old['response_json']))
                decision=await db.first("SELECT * FROM decisions WHERE id=? AND household_id=? AND status='open' AND version=?",(did,hid,version))
                if not decision:raise Error('Decision changed',409)
                check(decision['local_date']==c['local_date'],'Decision date mismatch')
                c={**c,'veto_ids':sorted(set(c.get('veto_ids',[]))|set(json.loads(decision['context_json']).get('veto_ids',[])))}
                places,probs,details,excluded=await recommend(db,user,c)
                if not probs:return reply({'status':'empty','excluded':{reason:list(excluded.values()).count(reason) for reason in set(excluded.values())}})
                class RandomSource:
                    def random(self):return int(str(crypto.randomUUID()).replace('-','')[:13],16)/2**52
                pick=sample(probs,RandomSource());place=next(p for p in places if p['id']==pick)
                location_id=next(iter(details[pick]['eligible_location_ids']),None)
                result={'roll_id':op,'decision_id':did,'version':version+1,'restaurant_id':pick,'location_id':location_id,'restaurant':place['name'],'probability':probs[pick],'distribution':probs,'details':details[pick],'excluded':excluded,'model_version':'v1.1-worker','revision':user['revision']}
                statements=[guard(op,"SELECT EXISTS(SELECT 1 FROM decisions WHERE id=? AND household_id=? AND status='open' AND version=?) AND EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)",(did,hid,version,hid,user['revision'])),
                    ('UPDATE decisions SET version=version+1,context_json=? WHERE id=? AND household_id=?',(json.dumps(c),did,hid)),
                    ("INSERT INTO rolls(id,household_id,decision_id,created_by,restaurant_id,location_id,probability,distribution_json,context_json,model_version,data_revision,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,datetime('now'))",(op,hid,did,actor,pick,location_id,probs[pick],json.dumps(probs),json.dumps(c),'v1.1-worker',user['revision']))]
                return reply(await mutation(db,user,data,statements,result),201)
            if len(parts)==6 and parts[3]=='decisions' and parts[5]=='accept' and method=='POST':
                did=ident(parts[4]);data=await body(request);op=ident(data.get('op_id'));rid=ident(data.get('roll_id'));version=data.get('expected_version');check(type(version) is int and version>0)
                roll=await db.first('SELECT * FROM rolls WHERE id=? AND decision_id=? AND household_id=?',(rid,did,hid))
                if not roll:raise Error('Roll missing',404)
                _,eligible,details,_=await recommend(db,user,json.loads(roll['context_json']))
                if roll['restaurant_id'] not in eligible:raise Error('Place no longer eligible',409)
                if roll['location_id'] and roll['location_id'] not in details[roll['restaurant_id']]['eligible_location_ids']:raise Error('Branch no longer eligible',409)
                statements=[guard(op,"SELECT EXISTS(SELECT 1 FROM decisions WHERE id=? AND household_id=? AND version=? AND status='open') AND EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)",(did,hid,version,hid,user['revision'])),
                    ("UPDATE decisions SET status='accepted',accepted_roll_id=?,version=version+1 WHERE id=? AND household_id=?",(rid,did,hid))]
                return reply(await mutation(db,user,data,statements,{'decision_id':did,'version':version+1,'accepted_roll_id':rid}))
            if len(parts)==6 and parts[3]=='visits' and parts[5]=='rating' and method=='PUT':
                vid=ident(parts[4]);data=await body(request);op=ident(data.get('op_id'));version=data.get('expected_version',0);stars=data.get('stars')
                check(type(version) is int and version>=0 and type(stars) is int and 1<=stars<=5)
                statements=[guard(op,'SELECT EXISTS(SELECT 1 FROM visits WHERE id=? AND household_id=? AND deleted_at IS NULL) AND COALESCE((SELECT version FROM ratings WHERE visit_id=? AND user_id=? AND household_id=?),0)=?',(vid,hid,vid,actor,hid,version)),
                    ("INSERT INTO ratings(household_id,visit_id,user_id,stars,updated_at) VALUES(?,?,?,?,datetime('now')) ON CONFLICT(visit_id,user_id) DO UPDATE SET stars=excluded.stars,updated_at=excluded.updated_at,version=ratings.version+1",(hid,vid,actor,stars))]
                return reply(await mutation(db,user,data,statements,{'visit_id':vid,'version':version+1}))
            if path=='/api/v1/recommendations/preview' and method=='POST':
                c=await body(request);context_check(c);places,probs,details,excluded=await recommend(db,user,c)
                return reply({'distribution':probs,'details':details,'excluded':excluded,'revision':user['revision'],'model_version':'v1.1-worker'})
            if len(parts)==5 and parts[3]=='visits' and method in {'PATCH','DELETE'}:
                vid=ident(parts[4]);data=await body(request);op=ident(data.get('op_id'));version=data.get('expected_version');check(type(version) is int and version>0)
                before=await db.first('SELECT * FROM visits WHERE id=? AND household_id=? AND deleted_at IS NULL',(vid,hid))
                if not before:raise Error('Visit missing',404)
                statements=[guard(op,'SELECT EXISTS(SELECT 1 FROM visits WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',(vid,hid,version))]
                if method=='DELETE':
                    statements.append(("UPDATE visits SET deleted_at=datetime('now'),version=version+1 WHERE id=? AND household_id=?",(vid,hid)))
                else:
                    allowed={'local_date','restaurant_id','total_cents','diners','notes','meal_kind','occasion'}
                    check(set(data)<=(allowed|{'op_id','expected_version'}))
                    fields={k:v for k,v in data.items() if k in allowed};check(bool(fields))
                    values={**before,**fields};context_check({'local_date':values['local_date']});cents(values['total_cents'])
                    check(type(values['diners']) is int and 1<=values['diners']<=30)
                    check(isinstance(values['notes'],str) and len(values['notes'])<=2000)
                    check(values['meal_kind'] in {'dinner','lunch','home','dessert','other'})
                    check(values['occasion'] is None or values['occasion'] in {'fast','casual','friday','date','special','cake'})
                    check(values['restaurant_id'] or values['meal_kind'] in {'home','other'},'Place required')
                    if values['restaurant_id'] and not await db.first('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',(ident(values['restaurant_id']),hid)):raise Error('Place missing',404)
                    statements.append(('UPDATE visits SET '+','.join(k+'=?' for k in fields)+',version=version+1 WHERE id=? AND household_id=?',(*fields.values(),vid,hid)))
                return reply(await mutation(db,user,data,statements,{'id':vid,'version':version+1,'deleted':method=='DELETE'}))
            if path=='/api/v1/sessions' and method=='GET':
                return reply({'sessions':await db.all('SELECT id_hash id,created_at,expires_at FROM sessions WHERE user_id=? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT 50',(actor,))})
            if len(parts)==5 and parts[3]=='sessions' and method=='DELETE':
                await db.run("UPDATE sessions SET revoked_at=datetime('now') WHERE id_hash=? AND user_id=?",(parts[4],actor))
                return reply({'ok':True})
            if path=='/api/v1/stats' and method=='GET':
                observed=await db.first("SELECT COUNT(*) dinners,COUNT(total_cents) known_bills,COALESCE(SUM(total_cents),0) known_spend_cents FROM visits WHERE household_id=? AND deleted_at IS NULL AND meal_kind='dinner'",(hid,))
                ratings=await db.all("SELECT r.user_id,COUNT(*) count,AVG(stars) mean FROM ratings r JOIN visits v ON v.id=r.visit_id AND v.household_id=r.household_id WHERE v.household_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' GROUP BY r.user_id",(hid,))
                return reply({'observed':observed,'ratings':ratings})
            raise Error('Endpoint not implemented',404)
        except Error as e:
            return reply({'error':{'code':'request_error','message':e.message}},e.status)
        except (ValueError,TypeError):
            return reply({'error':{'code':'validation','message':'Invalid input'}},400)
        except Exception as error:
            print('Worker failure type:',type(error).__name__)
            return reply({'error':{'code':'unavailable','message':'Service temporarily unavailable'}},503)

