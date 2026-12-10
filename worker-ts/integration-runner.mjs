import {Database,payloadDigest} from './common.ts';
import {recommend} from './recommend.ts';
import {sqliteBinding} from './test-sqlite.mjs';
import {prepareCatalog,enrichment} from './catalog-data.ts';
import {validateBackup} from './backup.ts';
let input='';for await(const chunk of process.stdin)input+=chunk;
const cases=JSON.parse(input),output=[];
for(const c of cases){
  if(c.action==='hash'){output.push(await payloadDigest(c.user,c.data));continue}
  if(c.action==='catalog'){output.push(await prepareCatalog(c.rows,c.hid,c.people));continue}
  if(c.action==='enrichment'){output.push(await enrichment(c.data,c.hid,new Set(c.existing),new Set(c.existing_locations||[])));continue}
  if(c.action==='backup'){try{output.push({summary:validateBackup(c.data,c.hid,new Set(c.people))})}catch{output.push({error:true})}continue}
  const binding=sqliteBinding(c.db);
  try{const result=await recommend(new Database(binding),c.user,c.context);output.push(result.slice(1))}
  finally{binding.close()}
}
process.stdout.write(JSON.stringify(output));

