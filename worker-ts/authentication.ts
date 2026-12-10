import {begin,finish,firstUsername,digest,equal,bytes} from './auth.ts';
import {ApiError,body,check,ident,reply,token} from './common.ts';
const cookie=raw=>'__Host-boofood='+raw+'; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000';
const denied=()=>new ApiError('Invalid username or password',401);
export async function authenticate(request,db){
  const raw=(request.headers.get('Cookie')||'').split(';').map(x=>x.trim()).find(x=>x.startsWith('__Host-boofood='))?.slice(15);
  if(!raw||raw.length>256)throw new ApiError('Sign in required',401);
  const hash=await digest(raw);
  const user=await db.first("SELECT s.id_hash,s.user_id,u.household_id,u.display_name,u.role,h.revision FROM sessions s JOIN users u ON u.id=s.user_id JOIN households h ON h.id=u.household_id WHERE s.id_hash=? AND s.revoked_at IS NULL AND s.expires_at>datetime('now') AND u.active=1",[hash]);
  if(!user)throw new ApiError('Sign in required',401);
  const csrf=await digest('csrf:'+raw);
  if(!['GET','HEAD'].includes(request.method)&&!equal(bytes(request.headers.get('X-CSRF-Token')||''),bytes(csrf)))throw new ApiError('CSRF token required',403);
  return {user,csrf};
}
export async function authentication(request,db,path){
  if(request.method!=='POST')return null;
  if(!['/api/v1/auth/scram/begin','/api/v1/auth/scram/finish','/api/v1/auth/login'].includes(path))return null;
  const data=await body(request),now=Math.floor(Date.now()/1000);
  if(path.endsWith('/begin')||path.endsWith('/login')){
    const bucket=await digest((request.headers.get('CF-Connecting-IP')||'local')+':'+Math.floor(now/600));
    let name=null;try{name=firstUsername(data.first)}catch{}
    const result=await db.batch([
      ['INSERT OR IGNORE INTO auth_config(id,dummy_seed) VALUES(1,?)',[token()]],
      ['INSERT INTO login_attempts(bucket_hash,attempts,expires_at) VALUES(?,1,?) ON CONFLICT(bucket_hash) DO UPDATE SET attempts=attempts+1',[bucket,now+1200]],
      ['DELETE FROM login_attempts WHERE expires_at<?',[now]],
      ['SELECT attempts FROM login_attempts WHERE bucket_hash=?',[bucket]],
      ['SELECT dummy_seed FROM auth_config WHERE id=1',[]],
      ['SELECT p.* FROM scram_credentials p JOIN users u ON u.id=p.user_id AND u.household_id=p.household_id WHERE p.username=? AND u.active=1',[name||'']],
      ['DELETE FROM scram_challenges WHERE expires_at<?',[now]],
    ]);
    if(result[3].results[0].attempts>12)throw new ApiError('Try again later',429);
    if(path.endsWith('/login')){
      if('username'in data||'password'in data)throw new ApiError('Reload BooFood to use the current sign-in screen');
      const key=data.key;check(typeof key==='string'&&key.length>=32&&key.length<=256,'Invalid credentials');
      const user=await db.first('SELECT u.id FROM login_keys k JOIN users u ON u.id=k.user_id WHERE k.key_hash=? AND k.revoked_at IS NULL AND u.active=1',[await digest(key)]);
      if(!user)throw denied();
      return createSession(db,user.id);
    }
    if(!name)throw denied();
    const record=result[5].results[0]||null,seed=result[4].results[0].dummy_seed,nonce=token(),challenge=crypto.randomUUID();
    let first;try{first=await begin(record,name,seed,nonce,data.first)}catch{throw denied()}
    await db.run('INSERT INTO scram_challenges(id,username,client_first,server_nonce,credential_version,expires_at) VALUES(?,?,?,?,?,?)',[challenge,name,data.first,nonce,record?.version||0,now+120]);
    return reply({challenge_id:challenge,server_first:first});
  }
  const cid=ident(data.challenge_id);
  // Consume challenge and read its verifier/seed in one transaction. A replay
  // cannot succeed even if two finishes arrive concurrently.
  const result=await db.batch([
    ['UPDATE scram_challenges SET used_at=? WHERE id=? AND used_at IS NULL AND expires_at>=? RETURNING *',[now,cid,now]],
    ['SELECT p.* FROM scram_credentials p JOIN users u ON u.id=p.user_id AND u.household_id=p.household_id JOIN scram_challenges c ON c.username=p.username WHERE c.id=? AND u.active=1',[cid]],
    ['SELECT dummy_seed FROM auth_config WHERE id=1',[]],
  ]);
  const challenge=result[0].results[0];if(!challenge)throw denied();
  const record=result[1].results[0]||null,seed=result[2].results[0]?.dummy_seed;
  let final;try{final=await finish(record,challenge,seed,data.final)}catch{throw denied()}
  return createSession(db,record.user_id,final);
}
async function createSession(db,userId,final=null){
  const raw=token(),[hash,csrf]=await Promise.all([digest(raw),digest('csrf:'+raw)]);
  await db.run("INSERT INTO sessions(id_hash,user_id,created_at,expires_at) VALUES(?,?,datetime('now'),datetime('now','+30 days'))",[hash,userId]);
  return reply({...{csrf},...(final?{server_final:final}:{})},200,cookie(raw));
}
