import {ApiError,check,day,cents,ident,reply,mutation,guard,get} from './common.ts';
import {validateArrival} from './hours.ts';
import {recommend} from './recommend.ts';
import {sample} from './model.ts';
export function contextCheck(c){
  check(c&&typeof c==='object'&&!Array.isArray(c));day(c.local_date);check(['auto','everyday','friday','date','special','cake'].includes(get(c,'mode','auto')));
  const e=get(c,'exploration',.25);check(typeof e==='number'&&Number.isFinite(e)&&e>=0&&e<=1);cents(c.budget_cents??null);
  for(const k of ['allow_special','allow_unknown_hours','allow_unknown_price','fairness'])if(k in c)check(typeof c[k]==='boolean');
  const vetoes=get(c,'veto_ids',[]);check(Array.isArray(vetoes)&&vetoes.length<=200);for(const id of vetoes)ident(id);validateArrival(c);
}
export async function decisions(db,user,path,method,data){
  const hid=user.household_id,actor=user.user_id,parts=path.split('/');
  if(path==='/api/v1/decisions'&&method==='GET'){
    const result=await db.batch([
      ['SELECT * FROM decisions WHERE household_id=? ORDER BY created_at DESC LIMIT 20',[hid]],
      ['SELECT ro.*,r.name restaurant FROM rolls ro JOIN restaurants r ON r.id=ro.restaurant_id AND r.household_id=ro.household_id WHERE ro.household_id=? ORDER BY ro.created_at DESC,ro.id DESC LIMIT 200',[hid]],
    ]);const decisions=result[0].results,rolls=result[1].results;for(const d of decisions){const latest=rolls.find(r=>r.decision_id===d.id);if(latest)d.latest_roll=latest}return reply({decisions});
  }
  if(path==='/api/v1/decisions'&&method==='POST'){
    const date=day(data.local_date);const sql="SELECT * FROM decisions WHERE household_id=? AND local_date=? AND status IN ('open','accepted')";
    let existing=await db.first(sql,[hid,date]);if(existing)return reply({decision:existing});const did=crypto.randomUUID();
    try{await db.batch([["INSERT INTO decisions(id,household_id,local_date,context_json,status,created_at) VALUES(?,?,?,'{}','open',datetime('now'))",[did,hid,date]],['UPDATE households SET revision=revision+1 WHERE id=?',[hid]]])}
    catch(error){existing=await db.first(sql,[hid,date]);if(existing)return reply({decision:existing});throw error}
    return reply({decision:await db.first('SELECT * FROM decisions WHERE id=? AND household_id=?',[did,hid])},201);
  }
  if(parts.length===6&&parts[3]==='decisions'&&parts[5]==='roll'&&method==='POST'){
    const did=ident(parts[4]),op=ident(data.op_id),version=data.expected_version;check(Number.isInteger(version)&&version>0);contextCheck(data.context);let c=data.context;
    const decision=await db.first("SELECT * FROM decisions WHERE id=? AND household_id=? AND status='open' AND version=?",[did,hid,version]);if(!decision)throw new ApiError('Decision changed',409);check(decision.local_date===c.local_date,'Decision date mismatch');
    c={...c,veto_ids:[...new Set([...(c.veto_ids??[]),...(JSON.parse(decision.context_json).veto_ids??[])])].sort()};
    const [places,probs,details,excluded]=await recommend(db,user,c);
    if(!Object.keys(probs).length){const counts={};for(const reason of Object.values(excluded))counts[reason]=(counts[reason]||0)+1;return reply({status:'empty',excluded:counts})}
    const uniform=parseInt(crypto.randomUUID().replaceAll('-','').slice(0,13),16)/2**52,pick=sample(probs,uniform),place=places.find(p=>p.id===pick),locationId=details[pick].eligible_location_ids[0]??null;
    const result={roll_id:op,decision_id:did,version:version+1,restaurant_id:pick,location_id:locationId,restaurant:place.name,probability:probs[pick],distribution:probs,details:details[pick],excluded,model_version:'v1.1-worker',revision:user.revision};
    return reply(await mutation(db,user,data,[
      guard(op,"SELECT EXISTS(SELECT 1 FROM decisions WHERE id=? AND household_id=? AND status='open' AND version=?) AND EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)",[did,hid,version,hid,user.revision]),
      ['UPDATE decisions SET version=version+1,context_json=? WHERE id=? AND household_id=?',[JSON.stringify(c),did,hid]],
      ["INSERT INTO rolls(id,household_id,decision_id,created_by,restaurant_id,location_id,probability,distribution_json,context_json,model_version,data_revision,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,datetime('now'))",[op,hid,did,actor,pick,locationId,probs[pick],JSON.stringify(probs),JSON.stringify(c),'v1.1-worker',user.revision]],
    ],result),201);
  }
  if(parts.length===6&&parts[3]==='decisions'&&parts[5]==='accept'&&method==='POST'){
    const did=ident(parts[4]),op=ident(data.op_id),rid=ident(data.roll_id),version=data.expected_version;check(Number.isInteger(version)&&version>0);
    const roll=await db.first('SELECT * FROM rolls WHERE id=? AND decision_id=? AND household_id=?',[rid,did,hid]);if(!roll)throw new ApiError('Roll missing',404);
    const [,eligible,details]=await recommend(db,user,JSON.parse(roll.context_json));if(!Object.hasOwn(eligible,roll.restaurant_id))throw new ApiError('Place no longer eligible',409);if(roll.location_id&&!details[roll.restaurant_id].eligible_location_ids.includes(roll.location_id))throw new ApiError('Branch no longer eligible',409);
    return reply(await mutation(db,user,data,[
      guard(op,"SELECT EXISTS(SELECT 1 FROM decisions WHERE id=? AND household_id=? AND version=? AND status='open') AND EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)",[did,hid,version,hid,user.revision]),
      ["UPDATE decisions SET status='accepted',accepted_roll_id=?,version=version+1 WHERE id=? AND household_id=?",[rid,did,hid]],
    ],{decision_id:did,version:version+1,accepted_roll_id:rid}));
  }
  if(path==='/api/v1/recommendations/preview'&&method==='POST'){
    contextCheck(data);const [,distribution,details,excluded]=await recommend(db,user,data);return reply({distribution,details,excluded,revision:user.revision,model_version:'v1.1-worker'});
  }
  return null;
}
