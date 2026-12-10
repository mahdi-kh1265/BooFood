// Synthetic workload only. No credentials, production records or write queries.
// This TypeScript is also valid JavaScript for the dashboard's module editor.
import {runner} from './runner.ts';
const encoder=new TextEncoder();
let isolate=null,invocations=0;
const hex=bytes=>Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('');
const sha=async text=>hex(await crypto.subtle.digest('SHA-256',encoder.encode(text)));
async function mac(key,text){const k=await crypto.subtle.importKey('raw',encoder.encode(key),{name:'HMAC',hash:'SHA-256'},false,['sign']);return hex(await crypto.subtle.sign('HMAC',k,encoder.encode(text)))}
export default {async fetch(request,env){
  const path=new URL(request.url).pathname;
  if(path==='/runner')return new Response(runner,{headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
  if(isolate===null)isolate=crypto.randomUUID();
  const cold=invocations++===0;
  const result={runtime:'typescript-benchmark',isolate,cold,invocation:invocations};
  // Baseline isolates request/URL/JSON overhead. D1 mode performs the same seven
  // awaited calls as Python SCRAM begin, but against SELECT constants only.
  if(['/d1','/auth-equivalent','/d1-batch','/auth-batch'].includes(path)){
    if(!env.DB)return Response.json({error:'Synthetic D1 binding required'},{status:503});
    if(path.endsWith('-batch'))await env.DB.batch(Array.from({length:7},(_,i)=>env.DB.prepare('SELECT ? AS ready').bind(i)));
    else for(let i=0;i<7;i++)await env.DB.prepare('SELECT ? AS ready').bind(i).first();
    result.queries=7;
  }
  if(['/auth-equivalent','/crypto','/auth-batch'].includes(path)){
    // SCRAM server work: nonce creation, session/CSRF hashing and HMACs; the
    // password KDF runs on the client and is deliberately excluded here.
    const nonce=crypto.randomUUID()+crypto.randomUUID();
    const hash=await sha('synthetic:'+nonce);
    await mac('synthetic-fixed-key','salt:synthetic');
    await mac('synthetic-fixed-key','stored:synthetic');
    await mac('synthetic-fixed-key','server:synthetic');
    await mac(hash,'n=synthetic,r='+nonce);
    result.crypto=true;
  }
  if(!['/','/d1','/crypto','/auth-equivalent','/d1-batch','/auth-batch'].includes(path))return new Response('Not found',{status:404});
  return Response.json(result,{headers:{'Cache-Control':'no-store'}});
}};
