import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {timingSafeEqual,pbkdf2Sync} from 'node:crypto';
import {Database,ApiError} from './common.ts';
import {authentication,authenticate} from './authentication.ts';
import {sha256,hmac,base64,unbase64,digest,bytes} from './auth.ts';
crypto.subtle.timingSafeEqual=timingSafeEqual;
let input='';for await(const chunk of process.stdin)input+=chunk;
const fixture=JSON.parse(input),sqlite=new DatabaseSync(fixture.db);
sqlite.exec('PRAGMA foreign_keys=ON');
let calls=0;
const binding={prepare(sql){let args=[];return {bind(...values){args=values;return this},async first(){calls++;return sqlite.prepare(sql).get(...args)||null},async all(){calls++;return {results:sqlite.prepare(sql).all(...args)}},async run(){calls++;return sqlite.prepare(sql).run(...args)},sql,get args(){return args}}},async batch(statements){calls++;sqlite.exec('BEGIN');try{const result=statements.map(s=>({results:sqlite.prepare(s.sql).all(...s.args)}));sqlite.exec('COMMIT');return result}catch(error){sqlite.exec('ROLLBACK');throw error}}};
const db=new Database(binding),origin='https://synthetic.invalid';
async function send(path,data){const request=new Request(origin+'/api/v1/auth/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});try{return await authentication(request,db,new URL(request.url).pathname)}catch(error){if(!(error instanceof ApiError))throw error;return new Response(JSON.stringify({error:error.message}),{status:error.status})}}
async function start(name){const nonce='synthetic-client-nonce';const first='n,,n='+name+',r='+nonce;const response=await send('scram/begin',{first});assert.equal(response.status,200);return {first,...await response.json()}}
async function proof(login,password){
  const fields=Object.fromEntries(login.server_first.split(',').map(x=>[x[0],x.slice(2)]));
  assert.equal(fields.i,'600000');
  const salted=pbkdf2Sync(password,unbase64(fields.s),Number(fields.i),32,'sha256');
  const clientKey=await hmac(salted,'Client Key'),stored=await sha256(clientKey),server=await hmac(salted,'Server Key');
  const final='c=biws,r='+fields.r,auth=login.first.slice(3)+','+login.server_first+','+final;
  const signature=await hmac(stored,auth),clientProof=Uint8Array.from(clientKey,(v,i)=>v^signature[i]);
  return {challenge_id:login.challenge_id,final:final+',p='+base64(clientProof),serverFinal:'v='+base64(await hmac(server,auth))};
}
const sessions=[];
for(const credential of fixture.credentials){
  calls=0;const login=await start(credential.username);assert.equal(calls,2,'begin should use two D1 calls');
  const data=await proof(login,credential.password);calls=0;
  const response=await send('scram/finish',data);assert.equal(response.status,200);assert.equal(calls,2,'finish should use two D1 calls');
  const value=await response.json();assert.equal(value.server_final,data.serverFinal);
  const cookie=response.headers.get('Set-Cookie');assert(cookie.includes('Secure; HttpOnly; SameSite=Strict; Path=/'));
  const request=new Request(origin+'/api/v1/me',{headers:{Cookie:cookie.split(';')[0]}});
  const identity=await authenticate(request,db);assert.equal(identity.csrf,value.csrf);assert.equal(identity.user.household_id,fixture.household);
  sessions.push({cookie:cookie.split(';')[0],...identity});
  assert.equal((await send('scram/finish',data)).status,401,'consumed challenge replay');
}
assert.notEqual(sessions[0].user.user_id,sessions[1].user.user_id);
assert.notEqual(sessions[0].csrf,sessions[1].csrf);
for(const [name,password]of [[fixture.credentials[0].username,'synthetic-wrong-password'],['missing-user','synthetic-wrong-password']]){
  const login=await start(name),data=await proof(login,password);
  assert.equal((await send('scram/finish',data)).status,401);
}
const absent1=await start('absent-user'),absent2=await start('absent-user');
assert.equal(absent1.server_first.split(',s=')[1],absent2.server_first.split(',s=')[1],'stable fake verifier');
const own=sessions[0],other=sessions[1];
await assert.rejects(()=>authenticate(new Request(origin,{method:'POST',headers:{Cookie:own.cookie,'X-CSRF-Token':other.csrf}}),db),e=>e.status===403);
const authorized=await authenticate(new Request(origin,{method:'POST',headers:{Cookie:own.cookie,'X-CSRF-Token':own.csrf}}),db);assert.equal(authorized.user.user_id,own.user.user_id);
sqlite.prepare("UPDATE sessions SET expires_at=datetime('now','-1 day') WHERE id_hash=?").run(own.user.id_hash);
await assert.rejects(()=>authenticate(new Request(origin,{headers:{Cookie:own.cookie}}),db),e=>e.status===401);
sqlite.prepare("UPDATE sessions SET revoked_at=datetime('now') WHERE id_hash=?").run(other.user.id_hash);
await assert.rejects(()=>authenticate(new Request(origin,{headers:{Cookie:other.cookie}}),db),e=>e.status===401);
for(let i=0;i<6;i++)await send('scram/begin',{first:'n,,n=missing-user,r=synthetic-client-nonce'});
assert.equal((await send('scram/begin',{first:'n,,n=missing-user,r=synthetic-client-nonce'})).status,429);
sqlite.close();console.log('Synthetic SQLite auth: two independent accounts, verifier preservation, server proof, challenge replay, unknown users, session expiry/revocation, CSRF and rate limiting: PASS');
