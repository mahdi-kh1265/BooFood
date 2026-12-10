import {digest} from './auth.ts';
export class ApiError extends Error {
  status;
  constructor(message,status=400){super(message);this.status=status;}
}
export function check(value,message='Invalid input'){if(!value)throw new ApiError(message)}
export const get=(data,key,fallback)=>Object.hasOwn(data,key)?data[key]:fallback;
export function ident(value){check(typeof value==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(value),'Invalid identifier');return value.toLowerCase()}
export function cents(value){check(value===null||Number.isInteger(value)&&value>=0&&value<=100000000,'Invalid cents');return value}
export function day(value){check(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value));const d=new Date(value+'T00:00:00Z');check(!isNaN(+d)&&d.toISOString().slice(0,10)===value,'Invalid date');return value}
export function keys(value,allowed){check(Object.keys(value).every(k=>allowed.includes(k)))}
export const token=()=>crypto.randomUUID().replaceAll('-','')+crypto.randomUUID().replaceAll('-','');
export async function uuid5(name){
  const namespace=Uint8Array.from([0x6b,0xa7,0xb8,0x11,0x9d,0xad,0x11,0xd1,0x80,0xb4,0x00,0xc0,0x4f,0xd4,0x30,0xc8]);
  const text=new TextEncoder().encode(name),input=new Uint8Array(namespace.length+text.length);input.set(namespace);input.set(text,namespace.length);
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-1',input)).slice(0,16);hash[6]=(hash[6]&15)|0x50;hash[8]=(hash[8]&63)|0x80;
  const h=Array.from(hash,b=>b.toString(16).padStart(2,'0')).join('');return [h.slice(0,8),h.slice(8,12),h.slice(12,16),h.slice(16,20),h.slice(20)].join('-');
}
export async function body(request,limit=65536){
  const declared=Number(request.headers.get('Content-Length'));if(declared>limit)throw new ApiError('Body too large',413);
  const text=await request.text();if(new TextEncoder().encode(text).length>limit)throw new ApiError('Body too large',413);
  let value;try{value=JSON.parse(text)}catch{throw new ApiError('Invalid JSON')}
  check(value&&typeof value==='object'&&!Array.isArray(value));return value;
}
export const HEADERS={
  'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store',
  'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
  'Content-Security-Policy':"default-src 'self'; object-src 'none'; frame-ancestors 'none'",
  'Strict-Transport-Security':'max-age=31536000',
};
export function reply(value,status=200,cookie=null){return new Response(JSON.stringify(value),{status,headers:{...HEADERS,...(cookie?{'Set-Cookie':cookie}:{})}})}
export class Database {
  binding;
  constructor(binding){this.binding=binding}
  statement(sql,args=[]){return args.length?this.binding.prepare(sql).bind(...args):this.binding.prepare(sql)}
  first(sql,args=[]){return this.statement(sql,args).first()}
  async all(sql,args=[]){return (await this.statement(sql,args).all()).results}
  run(sql,args=[]){return this.statement(sql,args).run()}
  batch(commands){return this.binding.batch(commands.map(([sql,args])=>this.statement(sql,args)))}
}
// Match Python json.dumps(sort_keys=True,separators=(',',':'),ensure_ascii=True)
// for receipt hashes, including non-ASCII household notes. The browser's JSON
// representation determines whether Python parsed a value as int or float.
function canonical(value){
  if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
  if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>canonical(k)+':'+canonical(value[k])).join(',')+'}';
  if(typeof value==='number'){
    check(Number.isFinite(value));
    const text=JSON.stringify(value);
    if(value!==0&&!Number.isInteger(value)&&Math.abs(value)<.0001)
      return value.toExponential().replace(/e([+-])(\d)$/, 'e$10$2');
    return text.replace(/e([+-])(\d)$/, 'e$10$2');
  }
  const text=JSON.stringify(value);check(text!==undefined);return text.replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
}
export const payloadDigest=(user,data)=>digest(canonical({route:user._mutation_path,data}));
export const guard=(op,sql,args)=>['INSERT INTO write_guard(op_id,ok) SELECT ?,CASE WHEN ('+sql+') THEN 1 ELSE 0 END',[op,...args]];
export async function receipt(db,user,data){
  if(!data.op_id)return null;const op=ident(data.op_id);
  const old=await db.first('SELECT * FROM mutation_receipts WHERE household_id=? AND op_id=? AND actor_id=?',[user.household_id,op,user.user_id]);
  if(!old)return null;
  if(old.actor_id!==user.user_id||old.payload_hash!==await payloadDigest(user,data))throw new ApiError('Operation identifier reused',409);
  return JSON.parse(old.response_json);
}
export async function mutation(db,user,data,commands,result){
  const op=ident(data.op_id),hid=user.household_id,actor=user.user_id,old=user._checkedOp===op?null:await receipt(db,user,data);if(old)return old;
  const hash=await payloadDigest(user,data);
  try{await db.batch([
    ["INSERT INTO mutation_receipts VALUES(?,?,?,?,?,datetime('now'))",[hid,op,actor,hash,JSON.stringify(result)]],
    ...commands,['UPDATE households SET revision=revision+1 WHERE id=?',[hid]],['DELETE FROM write_guard WHERE op_id=?',[op]],
  ])}catch{
    const retry=await receipt(db,user,data);if(retry)return retry;
    throw new ApiError('Conflicting write; refresh before retrying',409);
  }
  return result;
}
