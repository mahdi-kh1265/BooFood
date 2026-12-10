// SCRAM-SHA-256 server for the existing verifier records. No password KDF runs
// in a request handler; the unchanged browser performs the 600,000 iterations.
const encoder = new TextEncoder();
export const bytes = value => encoder.encode(value);
export const hex = value => Array.from(new Uint8Array(value), b => b.toString(16).padStart(2, '0')).join('');
export function unhex(value) {
  if (typeof value !== 'string' || !/^(?:[a-f0-9]{2})+$/i.test(value)) throw Error('Invalid verifier');
  return Uint8Array.from(value.match(/../g), b => parseInt(b, 16));
}
export const base64 = value => btoa(String.fromCharCode(...new Uint8Array(value)));
export function unbase64(value) {
  if (typeof value !== 'string' || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value)) throw Error('Invalid proof');
  return Uint8Array.from(atob(value), c => c.charCodeAt(0));
}
export const sha256 = async value => new Uint8Array(await crypto.subtle.digest('SHA-256', typeof value === 'string' ? bytes(value) : value));
export const digest = async value => hex(await sha256(value));
export async function hmac(key, value) {
  const imported = await crypto.subtle.importKey('raw', key, {name:'HMAC', hash:'SHA-256'}, false, ['sign']);
  return new Uint8Array(await crypto.subtle.sign('HMAC', imported, typeof value === 'string' ? bytes(value) : value));
}
export function equal(a, b) {
  // Native constant-time comparison. Deliberately fail closed if the deployed
  // runtime lacks the Workers extension; no JavaScript comparison fallback.
  if (a.byteLength !== b.byteLength) { crypto.subtle.timingSafeEqual(a, a); return false; }
  return crypto.subtle.timingSafeEqual(a, b);
}
export function firstUsername(message) {
  if (typeof message !== 'string' || message.length > 250) throw Error('Invalid credentials');
  const match = /^n,,n=([a-z0-9_-]{3,32}),r=([A-Za-z0-9+/=._-]{16,128})$/.exec(message);
  if (!match) throw Error('Invalid credentials');
  return match[1];
}
export async function authInfo(record, name, seed) {
  if (record) {
    const salt=unhex(record.salt_hex), stored=unhex(record.stored_key_hex), server=unhex(record.server_key_hex);
    if (stored.length !== 32 || server.length !== 32 || !Number.isInteger(record.iterations) || record.iterations < 4096) throw Error('Invalid verifier');
    return {salt, stored, server, iterations:record.iterations};
  }
  const key=bytes(seed);
  const [salt,stored,server]=await Promise.all(['salt:','stored:','server:'].map(prefix=>hmac(key,prefix+name)));
  return {salt:salt.slice(0,24),stored,server,iterations:600000};
}
function serverFirst(info, first, nonce) {
  const clientNonce=first.slice(first.lastIndexOf(',r=')+3);
  return `r=${clientNonce}${nonce},s=${base64(info.salt)},i=${info.iterations}`;
}
export async function begin(record, name, seed, nonce, first) {
  if(firstUsername(first)!==name)throw Error('Invalid credentials');
  return serverFirst(await authInfo(record,name,seed),first,nonce);
}
export async function finish(record, challenge, seed, message) {
  if(typeof message!=='string'||message.length>1024)throw Error('Invalid credentials');
  const first=challenge.client_first,name=firstUsername(first);
  if(name!==challenge.username)throw Error('Invalid credentials');
  const info=await authInfo(record,name,seed),server=serverFirst(info,first,challenge.server_nonce);
  const nonce=first.slice(first.lastIndexOf(',r=')+3)+challenge.server_nonce;
  const prefix=`c=biws,r=${nonce}`,proofPrefix=prefix+',p=';
  if(!message.startsWith(proofPrefix))throw Error('Invalid credentials');
  const proof=unbase64(message.slice(proofPrefix.length));
  if(proof.length!==32)throw Error('Invalid credentials');
  const authMessage=first.slice(3)+','+server+','+prefix;
  const signature=await hmac(info.stored,authMessage);
  const key=Uint8Array.from(proof,(value,i)=>value^signature[i]);
  const valid=equal(await sha256(key),info.stored);
  const final='v='+base64(await hmac(info.server,authMessage));
  if(!valid||!record||record.version!==challenge.credential_version)throw Error('Invalid credentials');
  return final;
}
