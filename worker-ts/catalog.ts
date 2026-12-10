import {ApiError,check,keys,ident,cents,day,uuid5,reply,mutation,guard} from './common.ts';
import {PROFILE,MENU,BRANCH,profile,menu,branch,prepareCatalog,enrichment,statements,text} from './catalog-data.ts';
import {validateSchedule} from './hours.ts';
import {Posterior} from './model.ts';
import {exportBackup,validateBackup,restoreStatements} from './backup.ts';
const pick=(data,fields)=>Object.fromEntries(Object.entries(data).filter(([k])=>fields.includes(k)));
const upsert=(table,columns,values,conflict,updates)=>['INSERT INTO '+table+'('+columns.join(',')+') VALUES('+columns.map(()=>'?').join(',')+') ON CONFLICT('+conflict+') DO UPDATE SET '+updates,values];
export async function catalog(db,user,path,method,data){
  const hid=user.household_id,actor=user.user_id,parts=path.split('/');
  if(path==='/api/v1/export'&&method==='GET'){
    const before=user.revision,value=await exportBackup(db,hid),current=await db.first('SELECT revision FROM households WHERE id=?',[hid]);if(current.revision!==before)throw new ApiError('Data changed during export; retry',409);return reply({backup:value,revision:before});
  }
  if(['/api/v1/catalog/import/validate','/api/v1/catalog/import/commit','/api/v1/catalog/enrichment/validate','/api/v1/catalog/enrichment/commit','/api/v1/import/validate','/api/v1/import/commit'].includes(path)&&method==='POST'){
    if(user.role!=='owner')throw new ApiError('Owner account required',403);
    let summary,commands=[],result;
    if(path.startsWith('/api/v1/catalog/import/')){
      const people=await db.all("SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id",[hid]);
      const prepared=await prepareCatalog(data.rows,hid,people.map(p=>p.id));summary=prepared[1];commands=statements(prepared[0]);result={imported:summary,version:1};
    }else if(path.startsWith('/api/v1/catalog/enrichment/')){
      const existing=await db.batch([['SELECT id FROM restaurants WHERE household_id=? AND deleted_at IS NULL',[hid]],['SELECT id FROM locations WHERE household_id=?',[hid]]]);
      const prepared=await enrichment(data,hid,new Set(existing[0].results.map(x=>x.id)),new Set(existing[1].results.map(x=>x.id)));summary=prepared[1];commands=statements(prepared[0]);result={imported:summary};
    }else{
      const people=await db.all('SELECT id FROM users WHERE household_id=?',[hid]);summary=validateBackup(data.backup,hid,new Set(people.map(p=>p.id)));commands=restoreStatements(data.backup,hid);result={restored:summary,version:1};
    }
    if(path.endsWith('/validate'))return reply({summary,revision:user.revision});
    check(data.confirm===true,'Explicit confirmation required');const op=ident(data.op_id),revision=data.expected_revision;check(Number.isInteger(revision)&&revision>=0);
    return reply(await mutation(db,user,data,[guard(op,'SELECT EXISTS(SELECT 1 FROM households WHERE id=? AND revision=?)',[hid,revision]),...commands],result));
  }
  if(path==='/api/v1/restaurants'&&method==='GET')return reply({restaurants:await db.all('SELECT id,name,category,state,price_low_cents,price_high_cents,dietary_status,initial_tried,notes,version FROM restaurants WHERE household_id=? AND deleted_at IS NULL ORDER BY name LIMIT 200',[hid])});
  if(path==='/api/v1/restaurants'&&method==='POST'||parts.length===5&&parts[3]==='restaurants'&&method==='PATCH'){
    const op=ident(data.op_id),creating=method==='POST',rid=ident(creating?data.id:parts[4]),version=data.expected_version;
    const before=creating?{}:await db.first('SELECT * FROM restaurants WHERE household_id=? AND id=? AND deleted_at IS NULL',[hid,rid]);if(before===null)throw new ApiError('Place missing',404);
    const allowed=['name','category','state','price_low_cents','price_high_cents','dietary_status','initial_tried','notes'];keys(data,[...allowed,'op_id','id','expected_version']);const fields=pick(data,allowed),value={state:'experimental',dietary_status:'unknown',initial_tried:null,notes:'',price_low_cents:null,price_high_cents:null,...before,...fields};
    check(typeof value.name==='string'&&Array.from(value.name.trim()).length>=1&&Array.from(value.name.trim()).length<=120);check(['fast','casual','friday','date','special','cake'].includes(value.category));check(['active','experimental','paused','excluded'].includes(value.state)&&['eligible','unknown','blocked'].includes(value.dietary_status));check(value.initial_tried===null||Number.isInteger(value.initial_tried)&&[0,1].includes(value.initial_tried));text(value.notes,2000);
    const low=cents(value.price_low_cents),high=cents(value.price_high_cents);check(low===null||high===null||low<=high);let commands;
    if(creating){check((await db.first('SELECT COUNT(*) n FROM restaurants WHERE household_id=? AND deleted_at IS NULL',[hid])).n<200);commands=[['INSERT INTO restaurants(id,household_id,'+allowed.join(',')+') VALUES('+Array(allowed.length+2).fill('?').join(',')+')',[rid,hid,...allowed.map(k=>value[k])]]]}
    else{check(Number.isInteger(version)&&version>0);commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',[rid,hid,version]),['UPDATE restaurants SET '+Object.keys(fields).map(k=>k+'=?').join(',')+',version=version+1 WHERE id=? AND household_id=?',[...Object.values(fields),rid,hid]]]}
    return reply(await mutation(db,user,data,commands,{id:rid,version:creating?1:version+1}),creating?201:200);
  }
  if(parts.length===6&&parts[3]==='restaurants'&&parts[5]==='details'&&method==='GET'){
    const rid=ident(parts[4]);const result=await db.batch([
      ['SELECT * FROM restaurants WHERE household_id=? AND id=? AND deleted_at IS NULL',[hid,rid]],
      ['SELECT * FROM restaurant_profiles WHERE household_id=? AND restaurant_id=?',[hid,rid]],
      ['SELECT l.*,d.phone,d.hours_source_url,d.source_kind,d.uncertainty,d.version details_version FROM locations l LEFT JOIN location_details d ON d.location_id=l.id AND d.household_id=l.household_id WHERE l.household_id=? AND l.restaurant_id=? AND l.deleted_at IS NULL',[hid,rid]],
      ['SELECT h.* FROM hours_intervals h JOIN locations l ON l.id=h.location_id WHERE l.household_id=? AND l.restaurant_id=? AND l.deleted_at IS NULL',[hid,rid]],
      ['SELECT e.* FROM hours_exceptions e JOIN locations l ON l.id=e.location_id WHERE l.household_id=? AND l.restaurant_id=?',[hid,rid]],
      ['SELECT * FROM menu_items WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL ORDER BY vendor,category,name LIMIT 100',[hid,rid]],
      ["SELECT COUNT(*) count,MAX(local_date) last_visit FROM visits WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL AND meal_kind='dinner'",[hid,rid]],
      ["SELECT r.user_id,r.stars,COUNT(*) n FROM ratings r JOIN visits v ON v.id=r.visit_id AND v.household_id=r.household_id WHERE v.household_id=? AND v.restaurant_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' GROUP BY r.user_id,r.stars",[hid,rid]],
      ['SELECT * FROM prior_preferences WHERE household_id=? AND restaurant_id=?',[hid,rid]],['SELECT id,display_name FROM users WHERE household_id=? AND active=1',[hid]],
    ]);const rows=result.map(r=>r.results),restaurant=rows[0][0];if(!restaurant)throw new ApiError('Place missing',404);const preferences=[];
    for(const person of rows[9]){const prior=rows[8].find(p=>p.user_id===person.id);let p=Posterior.prior(prior?prior.target:.5,prior?prior.strength:restaurant.initial_tried===1?4:2),observations=0;for(const count of rows[7])if(count.user_id===person.id){p=p.observe(count.stars,count.n);observations+=count.n}preferences.push({name:person.display_name,own:person.id===actor,mean:p.mean,variance:p.variance,observations})}
    return reply({restaurant,profile:rows[1][0]??null,locations:rows[2],intervals:rows[3],exceptions:rows[4],menu_items:rows[5],visits:rows[6][0],preferences});
  }
  if(parts.length===6&&parts[3]==='restaurants'&&parts[5]==='profile'&&method==='PUT'){
    const rid=ident(parts[4]),op=ident(data.op_id),version=data.expected_version;check(Number.isInteger(version)&&version>=0);if(!await db.first('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',[rid,hid]))throw new ApiError('Place missing',404);
    const value=profile(pick(data,PROFILE));keys(data,[...PROFILE,'op_id','expected_version']);let commands;
    if(version===0)commands=[guard(op,'SELECT NOT EXISTS(SELECT 1 FROM restaurant_profiles WHERE restaurant_id=?)',[rid]),['INSERT INTO restaurant_profiles(restaurant_id,household_id,'+PROFILE.join(',')+') VALUES('+Array(PROFILE.length+2).fill('?').join(',')+')',[rid,hid,...PROFILE.map(k=>value[k])]]];
    else commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM restaurant_profiles WHERE restaurant_id=? AND household_id=? AND version=?)',[rid,hid,version]),['UPDATE restaurant_profiles SET '+PROFILE.map(k=>k+'=?').join(',')+',version=version+1 WHERE restaurant_id=? AND household_id=?',[...PROFILE.map(k=>value[k]),rid,hid]]];
    return reply(await mutation(db,user,data,commands,{id:rid,version:version+1}));
  }
  const menuCreate=parts.length===6&&parts[3]==='restaurants'&&parts[5]==='menu-items'&&method==='POST',menuEdit=parts.length===5&&parts[3]==='menu-items'&&['PATCH','DELETE'].includes(method);
  if(menuCreate||menuEdit){
    const op=ident(data.op_id);let rid,mid,version,before;
    if(menuCreate){rid=ident(parts[4]);mid=ident(data.id||op);version=0;before={}}
    else{mid=ident(parts[4]);before=await db.first('SELECT * FROM menu_items WHERE id=? AND household_id=? AND deleted_at IS NULL',[mid,hid]);if(!before)throw new ApiError('Menu item missing',404);rid=before.restaurant_id;version=data.expected_version;check(Number.isInteger(version)&&version>=1)}
    if(!await db.first('SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',[rid,hid]))throw new ApiError('Place missing',404);keys(data,[...MENU,'op_id','expected_version','id']);let commands;
    if(method==='DELETE')commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM menu_items WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',[mid,hid,version]),["UPDATE menu_items SET deleted_at=datetime('now'),version=version+1 WHERE id=? AND household_id=?",[mid,hid]]];
    else{
      const value=menu(pick({...before,...data},MENU));if(value.location_id&&!await db.first('SELECT 1 FROM locations WHERE id=? AND restaurant_id=? AND household_id=? AND deleted_at IS NULL',[value.location_id,rid,hid]))throw new ApiError('Branch mismatch',400);
      if(menuCreate)commands=[guard(op,'SELECT (SELECT COUNT(*) FROM menu_items WHERE household_id=? AND restaurant_id=? AND deleted_at IS NULL)<60',[hid,rid]),['INSERT INTO menu_items(id,household_id,restaurant_id,'+MENU.join(',')+') VALUES('+Array(MENU.length+3).fill('?').join(',')+')',[mid,hid,rid,...MENU.map(k=>value[k])]]];
      else commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM menu_items WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',[mid,hid,version]),['UPDATE menu_items SET '+MENU.map(k=>k+'=?').join(',')+',version=version+1 WHERE id=? AND household_id=?',[...MENU.map(k=>value[k]),mid,hid]]];
    }
    return reply(await mutation(db,user,data,commands,{id:mid,version:version+1}),menuCreate?201:200);
  }
  if(parts.length===6&&parts[3]==='restaurants'&&parts[5]==='schedule'&&['GET','PUT'].includes(method)){
    const rid=ident(parts[4]),lid=await uuid5(rid+'/primary-location');const result=await db.batch([['SELECT version FROM restaurants WHERE id=? AND household_id=? AND deleted_at IS NULL',[rid,hid]],['SELECT hours_checked_at FROM locations WHERE id=? AND household_id=? AND restaurant_id=?',[lid,hid,rid]],['SELECT start_minute,end_minute FROM hours_intervals WHERE location_id=? ORDER BY start_minute',[lid]]]);
    const place=result[0].results[0],loc=result[1].results[0];if(!place)throw new ApiError('Place missing',404);
    if(method==='GET')return reply({known:!!loc?.hours_checked_at,checked_at:loc?.hours_checked_at??null,intervals:loc?result[2].results.map(p=>[p.start_minute,p.end_minute]):[],version:place.version});
    const op=ident(data.op_id),version=data.expected_version;check(Number.isInteger(version)&&version>0);check(typeof data.known==='boolean');const periods=validateSchedule(data.intervals??[]),checked=data.known?data.checked_at:null;if(checked)day(checked);if(data.known)check(typeof checked==='string','Verification date required');
    const rows=[];for(const [a,b]of periods)rows.push({id:await uuid5(lid+'/'+a+'/'+b),location_id:lid,start_minute:a,end_minute:b});
    return reply(await mutation(db,user,data,[guard(op,'SELECT EXISTS(SELECT 1 FROM restaurants WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL) AND (NOT EXISTS(SELECT 1 FROM locations WHERE id=?) OR EXISTS(SELECT 1 FROM locations WHERE id=? AND household_id=? AND restaurant_id=?))',[rid,hid,version,lid,lid,hid,rid]),["INSERT INTO locations(id,household_id,restaurant_id,label,hours_checked_at) VALUES(?,?,?,'Primary branch',?) ON CONFLICT(id) DO UPDATE SET hours_checked_at=excluded.hours_checked_at,version=locations.version+1",[lid,hid,rid,checked]],['DELETE FROM hours_intervals WHERE location_id=?',[lid]],["INSERT INTO hours_intervals(id,location_id,start_minute,end_minute) SELECT json_extract(value,'$.id'),json_extract(value,'$.location_id'),json_extract(value,'$.start_minute'),json_extract(value,'$.end_minute') FROM json_each(?)",[JSON.stringify(rows)]],['UPDATE restaurants SET version=version+1 WHERE id=? AND household_id=?',[rid,hid]]],{id:rid,version:version+1}));
  }
  if(parts.length===5&&parts[3]==='locations'&&method==='PUT'){
    const lid=ident(parts[4]),op=ident(data.op_id),version=data.expected_version;check(Number.isInteger(version)&&version>=1);keys(data,[...BRANCH,'op_id','expected_version','schedule']);
    const before=await db.first('SELECT l.* FROM locations l JOIN restaurants r ON r.id=l.restaurant_id AND r.household_id=l.household_id WHERE l.id=? AND l.household_id=? AND l.deleted_at IS NULL AND r.deleted_at IS NULL',[lid,hid]);if(!before)throw new ApiError('Branch missing',404);
    const value=branch(Object.fromEntries(BRANCH.map(k=>[k,data[k]??null]))),rid=before.restaurant_id,columns=['label','address','map_url','website_url','menu_url'],details=['phone','hours_source_url','source_kind','uncertainty'];
    const commands=[guard(op,'SELECT EXISTS(SELECT 1 FROM locations WHERE id=? AND household_id=? AND version=? AND deleted_at IS NULL)',[lid,hid,version]),['UPDATE locations SET '+columns.map(k=>k+'=?').join(',')+',version=version+1 WHERE id=? AND household_id=?',[...columns.map(k=>value[k]),lid,hid]],upsert('location_details',['location_id','household_id',...details],[lid,hid,...details.map(k=>value[k])],'location_id',details.map(k=>k+'=excluded.'+k).join(',')+',version=location_details.version+1'),['UPDATE restaurants SET version=version+1 WHERE id=? AND household_id=?',[rid,hid]]];
    if('schedule'in data){const schedule=data.schedule;check(schedule&&typeof schedule==='object'&&!Array.isArray(schedule));keys(schedule,['known','checked_at','intervals']);check(typeof schedule.known==='boolean');const checked=schedule.known?schedule.checked_at:null;if(schedule.known)day(checked);const periods=validateSchedule(schedule.intervals??[]),rows=[];for(const [a,b]of periods)rows.push({id:await uuid5(lid+'/'+a+'/'+b),location_id:lid,start_minute:a,end_minute:b});commands.push(['UPDATE locations SET hours_checked_at=? WHERE id=? AND household_id=?',[checked,lid,hid]],['UPDATE location_details SET verified_at=? WHERE location_id=? AND household_id=?',[checked,lid,hid]],['DELETE FROM hours_intervals WHERE location_id=?',[lid]],["INSERT INTO hours_intervals(id,location_id,start_minute,end_minute) SELECT json_extract(value,'$.id'),json_extract(value,'$.location_id'),json_extract(value,'$.start_minute'),json_extract(value,'$.end_minute') FROM json_each(?)",[JSON.stringify(rows)]])}
    return reply(await mutation(db,user,data,commands,{id:lid,version:version+1}));
  }
  return null;
}
