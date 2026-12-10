import {check,keys,day,ident,uuid5,get} from './common.ts';
import {validateSchedule} from './hours.ts';
export const PROFILE='official_name description website_url menu_url source_url verified_at operating_status price_basis uncertainty'.split(' ');
export const MENU='location_id vendor name category description price_cents portion availability suitability dietary_notes source_url verified_at'.split(' ');
export const BRANCH='label address map_url website_url menu_url phone hours_source_url source_kind uncertainty'.split(' ');
export function text(value,limit=2000){check(typeof value==='string'&&Array.from(value).length<=limit,'Invalid text field');return value}
export function link(value){if(value===null||value===undefined||value==='')return null;text(value,1000);let u;try{u=new URL(value)}catch{check(false,'Use a public HTTPS source link')}check(u.protocol==='https:'&&u.hostname&&!u.username&&!u.password,'Use a public HTTPS source link');return value}
export const verified=value=>value?day(value):null;
export function profile(data){
  check(data&&typeof data==='object'&&!Array.isArray(data));keys(data,PROFILE);const result={};
  for(const k of PROFILE)if(k.endsWith('_url'))result[k]=link(data[k]);else if(k==='verified_at')result[k]=verified(data[k]);else if(k==='operating_status'){result[k]=get(data,k,'unknown');check(['operating','temporarily_closed','permanently_closed','not_yet_open','unknown'].includes(result[k]),'Invalid operating status')}else result[k]=text(data[k]===undefined?'':data[k]);
  return result;
}
export function branch(data){
  check(data&&typeof data==='object'&&!Array.isArray(data));keys(data,BRANCH);const result={};
  for(const k of BRANCH)result[k]=k.endsWith('_url')?link(data[k]):text(data[k]===undefined?'':data[k],500);
  check(result.label.trim(),'Branch label required');check(['official','secondary','unknown'].includes(result.source_kind),'Invalid hours source');return result;
}
export function menu(data){
  check(data&&typeof data==='object'&&!Array.isArray(data));keys(data,MENU);const result={};
  for(const k of MENU)if(!['location_id','price_cents','source_url','verified_at','suitability'].includes(k))result[k]=text(data[k]===undefined?'':data[k],k==='name'?120:2000);
  check(result.name.trim(),'Menu item name required');const price=data.price_cents??null;check(price===null||Number.isInteger(price)&&price>=0&&price<=1000000,'Invalid published price');
  const suitability=get(data,'suitability','unknown');check(['suitable','confirm','unsuitable','unknown'].includes(suitability),'Invalid menu suitability');
  return {...result,location_id:data.location_id===null||data.location_id===undefined?null:ident(data.location_id),price_cents:price,source_url:link(data.source_url),verified_at:verified(data.verified_at),suitability};
}
export function bulkInsert(table,columns,rows,prefix='INSERT OR IGNORE'){
  return [prefix+' INTO '+table+'('+columns.join(',')+') SELECT '+columns.map(k=>"json_extract(value,'$."+k+"')").join(',')+' FROM json_each(?)',[JSON.stringify(rows)]];
}
export const statements=tables=>Object.entries(tables).filter(([,rows])=>rows.length).map(([table,rows])=>bulkInsert(table,Object.keys(rows[0]),rows));
export async function enrichment(data,hid,existing,existingLocations=new Set()){
  check(data&&typeof data==='object'&&!Array.isArray(data));keys(data,['entries','op_id','expected_revision','confirm']);const entries=data.entries;
  check(Array.isArray(entries)&&entries.length>=1&&entries.length<=37,'Expected up to 37 researched destinations');
  const tables=Object.fromEntries(['restaurant_profiles','locations','location_details','hours_intervals','menu_items'].map(t=>[t,[]])),seen=new Set();
  for(const entry of entries){
    check(entry&&typeof entry==='object'&&!Array.isArray(entry));keys(entry,['source_id','profile','locations','menu_items']);
    const rid=await uuid5(hid+'/boofood/'+text(entry.source_id,120));check(existing.has(rid)&&!seen.has(rid),'Unknown or duplicate catalog destination');seen.add(rid);
    tables.restaurant_profiles.push({restaurant_id:rid,household_id:hid,...profile(get(entry,'profile',{})),version:1});
    const locations=get(entry,'locations',[]);check(Array.isArray(locations)&&locations.length<=5,'Too many branches');const locationIds=new Set();
    for(const loc of locations){
      check(loc&&typeof loc==='object'&&!Array.isArray(loc));keys(loc,['key','label','address','map_url','website_url','menu_url','phone','intervals','verified_at','hours_source_url','source_kind','uncertainty']);
      const key=text(loc.key===undefined?'primary-location':loc.key,120),lid=await uuid5(rid+'/'+key);check(key&&!locationIds.has(lid),'Duplicate branch identity');locationIds.add(lid);
      const schedule=loc.intervals??null,checked=schedule!==null?verified(loc.verified_at):null;if(schedule!==null)validateSchedule(schedule);if(existingLocations.has(lid))continue;
      tables.locations.push({id:lid,household_id:hid,restaurant_id:rid,label:text(loc.label===undefined?'Primary location':loc.label,120),address:text(loc.address===undefined?'':loc.address,500),map_url:link(loc.map_url),website_url:link(loc.website_url),menu_url:link(loc.menu_url),hours_checked_at:checked,version:1,deleted_at:null});
      const kind=get(loc,'source_kind','unknown');check(['official','secondary','unknown'].includes(kind),'Invalid hours source');
      tables.location_details.push({location_id:lid,household_id:hid,phone:text(loc.phone===undefined?'':loc.phone,80),hours_source_url:link(loc.hours_source_url),source_kind:kind,verified_at:checked,uncertainty:text(loc.uncertainty===undefined?'':loc.uncertainty),version:1});
      for(const [start,end]of schedule??[])tables.hours_intervals.push({id:await uuid5(lid+'/'+start+'/'+end),location_id:lid,start_minute:start,end_minute:end});
    }
    const items=get(entry,'menu_items',[]);check(Array.isArray(items)&&items.length<=60,'Too many curated items');const itemIds=new Set();
    for(const original of items){
      check(original&&typeof original==='object'&&!Array.isArray(original));const item={...original},key=text(get(item,'key',''),160);delete item.key;check(key&&!itemIds.has(key),'Duplicate menu identity');itemIds.add(key);
      if(item.location_key){item.location_id=await uuid5(rid+'/'+text(item.location_key,120));delete item.location_key;check(locationIds.has(item.location_id),'Menu branch mismatch')}
      const value=menu(item);check(value.location_id===null||locationIds.has(value.location_id),'Menu branch mismatch');
      tables.menu_items.push({id:await uuid5(rid+'/menu/'+key),household_id:hid,restaurant_id:rid,...value,version:1,deleted_at:null});
    }
  }
  return [tables,{destinations:seen.size,locations:tables.locations.length,menu_items:tables.menu_items.length,verified_schedules:tables.locations.filter(x=>x.hours_checked_at).length,existing_manual_changes:'preserved'}];
}
export async function prepareCatalog(rows,hid,users){
  check(Array.isArray(rows)&&rows.length===37&&users.length===2,'Expected 37 destinations and two existing accounts');
  const tables={cuisines:[],restaurants:[],restaurant_cuisines:[],prior_preferences:[]},seen=new Set(),tags=new Set(),categories={};
  for(const row of rows){
    check(row&&typeof row==='object'&&!Array.isArray(row),'Invalid catalog row');const source=row.id,name=row.name,category=row.category,state=row.state;
    check(typeof source==='string'&&source.length>=1&&source.length<=120&&!seen.has(source),'Duplicate or invalid source identifier');seen.add(source);
    check(typeof name==='string'&&Array.from(name.trim()).length>=1&&Array.from(name.trim()).length<=120&&['fast','casual','friday','date','special','cake'].includes(category)&&['active','experimental','paused','excluded'].includes(state),'Invalid catalog identity or state');
    const rid=await uuid5(hid+'/boofood/'+source),triedMap={yes:1,no:0,unknown:null,'':null},triedKey=row.tried_confirmed===undefined?'unknown':row.tried_confirmed;check(Object.hasOwn(triedMap,triedKey),'Invalid tried status');const tried=triedMap[triedKey],prices=[];
    for(const k of ['price_low_cents','price_high_cents']){const raw=row[k];if(raw===null||raw===undefined||raw===''){prices.push(null);continue}check(typeof raw==='string'||typeof raw==='number','Invalid cents');const n=Number(raw);check(Number.isInteger(n)&&String(n)===String(raw)&&n>=0&&n<=1000000,'Cents must be nonnegative integers');prices.push(Math.ceil(n*1.30))}
    const [low,high]=prices;check(low===null||high===null||high>=low,'Invalid price range');let notes=text(row.notes===undefined?'':row.notes,1800);notes+='\nImported prices are provisional food-only estimates with a 30% tax/tip buffer; review all-in prices and menu choices.';
    tables.restaurants.push({id:rid,household_id:hid,name:name.trim(),category,state,price_low_cents:low,price_high_cents:high,dietary_status:'unknown',notes,fatigue_tau:{fast:2,casual:4,friday:6,date:10,special:21,cake:3}[category],version:1,deleted_at:null,initial_tried:tried});
    const rawTags=text(row.cuisines===undefined?'':row.cuisines,200);
    for(const tag of new Set(rawTags.split(/[;|]/).map(x=>x.trim().toLowerCase()).filter(Boolean))){const cid=await uuid5('boofood/cuisine/'+tag);if(!tags.has(cid)){tables.cuisines.push({id:cid,label:tag});tags.add(cid)}tables.restaurant_cuisines.push({restaurant_id:rid,cuisine_id:cid})}
    for(const [i,k]of ['user1_target','user2_target'].entries()){const raw=row[k];if(raw===undefined||raw===null||raw==='')continue;const target=Number(raw);check(Number.isFinite(target)&&target>=0&&target<=1,'Invalid subjective prior');tables.prior_preferences.push({household_id:hid,restaurant_id:rid,user_id:users[i],target,strength:tried===1?4:2,source:'private handoff subjective target'})}
    categories[category]=(categories[category]||0)+1;
  }
  check(categories.cake===1,'Expected 36 dinner destinations and one separate cake destination');
  return [tables,{rows:37,categories,invented_visits:0,observed_ratings:0,dietary_status:'unknown until reviewed',price_buffer_percent:30}];
}
