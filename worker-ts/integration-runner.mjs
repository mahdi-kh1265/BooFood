import {Database,payloadDigest} from './common.ts';
import {recommend} from './recommend.ts';
import {sqliteBinding} from './test-sqlite.mjs';
let input='';for await(const chunk of process.stdin)input+=chunk;
const cases=JSON.parse(input),output=[];
for(const c of cases){
  if(c.action==='hash'){output.push(await payloadDigest(c.user,c.data));continue}
  const binding=sqliteBinding(c.db);
  try{const result=await recommend(new Database(binding),c.user,c.context);output.push(result.slice(1))}
  finally{binding.close()}
}
process.stdout.write(JSON.stringify(output));
