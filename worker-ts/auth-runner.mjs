// Node-only adapter: production uses the native Workers timingSafeEqual API.
import {timingSafeEqual} from 'node:crypto';
import {begin,finish,authInfo,hex,firstUsername} from './auth.ts';
crypto.subtle.timingSafeEqual=timingSafeEqual;
let input='';for await(const chunk of process.stdin)input+=chunk;
const cases=JSON.parse(input),output=[];
for(const c of cases){
  try {
    const info=await authInfo(c.record,c.name,c.seed);
    const first=await begin(c.record,c.name,c.seed,c.challenge.server_nonce,c.challenge.client_first);
    let final=null,error=false;
    try{final=await finish(c.record,c.challenge,c.seed,c.final)}catch{error=true}
    output.push({first,final,error,info:[hex(info.salt),hex(info.stored),hex(info.server),info.iterations]});
  }catch{output.push({error:true})}
}
for(const invalid of ['',null,'x'.repeat(251),'n,,n=user,r=short']){
  try{firstUsername(invalid);throw Error('Invalid first message accepted')}catch(error){if(error.message==='Invalid first message accepted')throw error}
}
process.stdout.write(JSON.stringify(output));
