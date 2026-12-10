import {ApiError,check,keys,ident,cents,day,reply,mutation,guard,get} from './common.ts';
const KINDS=['dinner','lunch','home','dessert','other'],OCCASIONS=['fast','casual','friday','date','special','cake'];
export async function journal(db,user,path,method,data){
  const hid=user.household_id,actor=user.user_id,parts=path.split('/');
  if(path==='/api/v1/visits'&&method==='GET'){
    const result=await db.batch([
      ['SELECT * FROM visits WHERE household_id=? AND deleted_at IS NULL ORDER BY local_date DESC,id DESC LIMIT 50',[hid]],
      ['SELECT r.visit_id,r.user_id,r.stars,r.value_stars,r.version FROM ratings r WHERE r.household_id=? AND r.visit_id IN (SELECT id FROM visits WHERE household_id=? AND deleted_at IS NULL ORDER BY local_date DESC,id DESC LIMIT 50)',[hid,hid]],
    ]);
    const visits=result[0].results,ratings=result[1].results;for(const v of visits)v.ratings=ratings.filter(r=>r.visit_id===v.id);
    return reply({visits});
  }
  if(path==='/api/v1/visits'&&method==='POST'){
    const op=ident(data.op_id),kind=get(data,'meal_kind','dinner'),date=day(data.local_date);check(KINDS.includes(kind));
    const rid=data.restaurant_id?ident(data.restaurant_id):null;check(rid!==null||['home','other'].includes(kind),'Place required');
    if(rid&&!await db.first('SELECT 1 FROM restaurants WHERE household_id=? AND id=? AND deleted_at IS NULL',[hid,rid]))throw new ApiError('Place missing',404);
    const bill=cents(data.total_cents??null),diners=get(data,'diners',2),notes=get(data,'notes','');check(Number.isInteger(diners)&&diners>=1&&diners<=30);check(typeof notes==='string'&&Array.from(notes).length<=2000);
    return reply(await mutation(db,user,data,[["INSERT INTO visits(id,household_id,restaurant_id,meal_kind,local_date,total_cents,diners,notes,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,datetime('now'))",[op,hid,rid,kind,date,bill,diners,notes,actor]]],{id:op,version:1}),201);
  }
  if(parts.length===6&&parts[3]==='visits'&&parts[5]==='rating'&&method==='PUT'){
    const vid=ident(parts[4]),op=ident(data.op_id),version=data.expected_version??0,stars=data.stars;check(Number.isInteger(version)&&version>=0&&Number.isInteger(stars)&&stars>=1&&stars<=5);
    return reply(await mutation(db,user,data,[
      guard(op,'SELECT EXISTS(SELECT 1 FROM visits WHERE id=? AND household_id=? AND deleted_at IS NULL) AND COALESCE((SELECT version FROM ratings WHERE visit_id=? AND user_id=? AND household_id=?),0)=?',[vid,hid,vid,actor,hid,version]),
      ["INSERT INTO ratings(household_id,visit_id,user_id,stars,updated_at) VALUES(?,?,?,?,datetime('now')) ON CONFLICT(visit_id,user_id) DO UPDATE SET stars=excluded.stars,updated_at=excluded.updated_at,version=ratings.version+1",[hid,vid,actor,stars]],
    ],{visit_id:vid,version:version+1}));
  }
  if(parts.length===5&&parts[3]==='visits'&&['PATCH','DELETE'].includes(method)){
    const vid=ident(parts[4]),op=ident(data.op_id),version=data.expected_version;check(Number.isInteger(version)&&version>0);
    const before=await db.first('SELECT * FROM visits WHERE id=? AND household_id=? AND deleted_at IS NULL',[vid,hid]);if(!before)throw new ApiError('Visit missing',404);
    const commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM visits WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',[vid,hid,version])];
    if(method==='DELETE')commands.push(["UPDATE visits SET deleted_at=datetime('now'),version=version+1 WHERE id=? AND household_id=?",[vid,hid]]);
    else{
      const allowed=['local_date','restaurant_id','total_cents','diners','notes','meal_kind','occasion'];keys(data,[...allowed,'op_id','expected_version']);
      const fields=Object.fromEntries(Object.entries(data).filter(([k])=>allowed.includes(k)));check(Object.keys(fields).length);const value={...before,...fields};
      day(value.local_date);cents(value.total_cents);check(Number.isInteger(value.diners)&&value.diners>=1&&value.diners<=30);check(typeof value.notes==='string'&&Array.from(value.notes).length<=2000);check(KINDS.includes(value.meal_kind));check(value.occasion===null||OCCASIONS.includes(value.occasion));check(value.restaurant_id||['home','other'].includes(value.meal_kind),'Place required');
      if(value.restaurant_id&&!await db.first('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',[ident(value.restaurant_id),hid]))throw new ApiError('Place missing',404);
      commands.push(['UPDATE visits SET '+Object.keys(fields).map(k=>k+'=?').join(',')+',version=version+1 WHERE id=? AND household_id=?',[...Object.values(fields),vid,hid]]);
    }
    return reply(await mutation(db,user,data,commands,{id:vid,version:version+1,deleted:method==='DELETE'}));
  }
  if(path==='/api/v1/stats'&&method==='GET'){
    const result=await db.batch([
      ["SELECT COUNT(*) dinners,COUNT(total_cents) known_bills,COALESCE(SUM(total_cents),0) known_spend_cents FROM visits WHERE household_id=? AND deleted_at IS NULL AND meal_kind='dinner'",[hid]],
      ["SELECT r.user_id,COUNT(*) count,AVG(stars) mean FROM ratings r JOIN visits v ON v.id=r.visit_id AND v.household_id=r.household_id WHERE v.household_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' GROUP BY r.user_id",[hid]],
    ]);return reply({observed:result[0].results[0],ratings:result[1].results});
  }
  return null;
}
