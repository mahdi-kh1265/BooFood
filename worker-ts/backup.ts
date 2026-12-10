// Backup schema stays compatible with canonical Python version 1/2 exports.
import {check,day,ident} from './common.ts';
import {profile,menu,PROFILE,MENU,bulkInsert} from './catalog-data.ts';
const CATALOG_TABLES=new Set(['restaurant_profiles','location_details','menu_items']);
const direct=table=>COLUMNS[table].includes('household_id');
const where=table=>direct(table)?['household_id=?',1]:WHERE[table];
export async function exportBackup(db,hid){
  const tables=Object.keys(COLUMNS),queries=tables.map(t=>{const [filter,n]=where(t);return ['SELECT '+COLUMNS[t].join(',')+' FROM '+t+' WHERE '+filter+' LIMIT 5001',Array(n).fill(hid)]});
  const result=await db.batch(queries),backup={format:'boofood-backup',version:2,household_id:hid,tables:{}};
  for(const [i,t]of tables.entries()){check(result[i].results.length<=5000,'Backup exceeds supported size; use a private database export');backup.tables[t]=result[i].results}
  check(new TextEncoder().encode(JSON.stringify(backup)).length<=1000000,'Backup exceeds 1 MB; use a private database export');return backup;
}
export function validateBackup(value,hid,users){
  check(value&&typeof value==='object'&&!Array.isArray(value),'Backup required');const legacy=value.version===1,expected=Object.keys(COLUMNS).filter(t=>!legacy||!CATALOG_TABLES.has(t));
  check(value.format==='boofood-backup'&&Number.isInteger(value.version)&&[1,2].includes(value.version)&&value.household_id===hid&&value.tables&&typeof value.tables==='object'&&!Array.isArray(value.tables)&&Object.keys(value.tables).length===expected.length&&expected.every(t=>Object.hasOwn(value.tables,t)),'Backup format or household mismatch');
  const tables=Object.fromEntries(Object.keys(COLUMNS).map(t=>[t,value.tables[t]??[]])),maps={};let count=0;
  const enums={category:['fast','casual','friday','date','special','cake'],occasion:['fast','casual','friday','date','special','cake'],state:['active','experimental','paused','excluded'],dietary_status:['eligible','unknown','blocked'],meal_kind:['dinner','lunch','dessert','home','other'],status:['open','accepted','cancelled','completed'],response:['accept','reject','skip'],reason:['mood','price','distance','closed','food','dietary','recent','other']};
  for(const [table,columns]of Object.entries(COLUMNS)){
    const rows=tables[table];check(Array.isArray(rows)&&rows.length<=5000,'Invalid table size');const seen=new Set();maps[table]=new Map();
    for(const row of rows){
      count++;check(row&&typeof row==='object'&&!Array.isArray(row)&&Object.keys(row).length===columns.length&&columns.every(k=>Object.hasOwn(row,k)),'Backup columns mismatch');
      for(const [key,field]of Object.entries(row)){
        if(field===null)continue;
        check(['number','string'].includes(typeof field),'Invalid field type');if(typeof field==='number')check(Number.isFinite(field),'Invalid numeric field');
        if(typeof field==='string')check(Array.from(field).length<=(key.endsWith('_json')?200000:2000),'Field too long');
        if(key==='household_id')check(field===hid,'Cross-household backup');
        if(['user_id','created_by'].includes(key))check(users.has(field),'Unknown backup user');
        if(key==='local_date')day(field);
        if(key.endsWith('_url')&&field)check(typeof field==='string'&&field.startsWith('https://'),'Only HTTPS links allowed');
        if(['stars','value_stars'].includes(key))check(Number.isInteger(field)&&field>=1&&field<=5,'Invalid stars');
        if(key.endsWith('_cents'))check(Number.isInteger(field)&&field>=0,'Invalid money');
        if(Object.hasOwn(enums,key)&&!(table==='menu_items'&&key==='category'))check(enums[key].includes(field),'Invalid backup enum');
        if(key==='version')check(Number.isInteger(field)&&field>=1,'Invalid version');
        if(key==='diners')check(Number.isInteger(field)&&field>=1&&field<=30,'Invalid diner count');
        if(['target','probability'].includes(key))check(typeof field==='number'&&field>=0&&field<=1&&(key!=='probability'||field>0),'Invalid model value');
        if(['fatigue_tau','strength'].includes(key))check(typeof field==='number'&&field>0,'Invalid model scale');
      }
      let pk;if(Object.hasOwn(row,'id')){ident(row.id);pk=row.id;maps[table].set(pk,row)}else pk=JSON.stringify(columns.filter(k=>k.endsWith('_id')).map(k=>row[k]));
      check(!seen.has(pk),'Duplicate backup identity');seen.add(pk);
    }
  }
  check(count<=10000,'Backup exceeds supported row count');
  const parent=(t,k)=>{if(k===null)return null;check(maps[t].has(k),'Missing backup parent');return maps[t].get(k)};
  for(const row of tables.locations)parent('restaurants',row.restaurant_id);
  for(const row of tables.restaurant_profiles){parent('restaurants',row.restaurant_id);profile(Object.fromEntries(PROFILE.map(k=>[k,row[k]])))}
  for(const row of tables.location_details){parent('locations',row.location_id);check(['official','secondary','unknown'].includes(row.source_kind),'Invalid hours source');if(row.verified_at)day(row.verified_at)}
  for(const row of tables.menu_items){parent('restaurants',row.restaurant_id);const loc=parent('locations',row.location_id);check(!loc||loc.restaurant_id===row.restaurant_id,'Menu branch mismatch');menu(Object.fromEntries(MENU.map(k=>[k,row[k]])))}
  for(const row of tables.kitchens){parent('locations',row.location_id);parent('cuisines',row.cuisine_id);parent('restaurants',row.linked_restaurant_id)}
  for(const row of tables.restaurant_cuisines){parent('restaurants',row.restaurant_id);parent('cuisines',row.cuisine_id)}
  for(const t of ['hours_intervals','hours_exceptions'])for(const row of tables[t])parent('locations',row.location_id);
  for(const row of tables.travel_estimates){parent('origins',row.origin_id);parent('locations',row.location_id)}
  for(const row of tables.prior_preferences)parent('restaurants',row.restaurant_id);
  for(const row of tables.rolls){parent('decisions',row.decision_id);parent('restaurants',row.restaurant_id);const loc=parent('locations',row.location_id);check(!loc||loc.restaurant_id===row.restaurant_id,'Roll branch mismatch')}
  for(const row of tables.decisions){const roll=parent('rolls',row.accepted_roll_id);check(!roll||roll.decision_id===row.id,'Accepted roll mismatch')}
  for(const row of tables.feedback)parent('rolls',row.roll_id);
  for(const row of tables.visits){parent('restaurants',row.restaurant_id);parent('decisions',row.decision_id);const loc=parent('locations',row.location_id);check(!loc||loc.restaurant_id===row.restaurant_id,'Visit branch mismatch')}
  for(const row of tables.visit_items){const visit=parent('visits',row.visit_id),kitchen=parent('kitchens',row.kitchen_id);parent('cuisines',row.cuisine_id);check(!kitchen||kitchen.location_id===visit.location_id,'Visit kitchen mismatch')}
  for(const row of tables.ratings)parent('visits',row.visit_id);
  return {tables:Object.fromEntries(Object.entries(tables).map(([t,rows])=>[t,rows.length])),rows:count,legacy_metadata_missing:legacy};
}
export function restoreStatements(value,hid){
  const result=[];
  for(const t of Object.keys(COLUMNS).reverse()){if(t==='cuisines')continue;const [filter,n]=where(t);result.push(['DELETE FROM '+t+' WHERE '+filter,Array(n).fill(hid)])}
  for(const [t,columns]of Object.entries(COLUMNS)){const rows=value.tables[t]??[];if(rows.length)result.push(bulkInsert(t,columns,rows,t==='cuisines'?'INSERT OR IGNORE':'INSERT'))}
  return result;
}
export const COLUMNS={"cuisines":["id","label"],"restaurants":["id","household_id","name","category","state","price_low_cents","price_high_cents","dietary_status","notes","fatigue_tau","version","deleted_at","initial_tried"],"restaurant_cuisines":["restaurant_id","cuisine_id"],"locations":["id","household_id","restaurant_id","label","address","map_url","website_url","menu_url","hours_checked_at","version","deleted_at"],"restaurant_profiles":["restaurant_id","household_id","official_name","description","website_url","menu_url","source_url","verified_at","operating_status","price_basis","uncertainty","version"],"location_details":["location_id","household_id","phone","hours_source_url","source_kind","verified_at","uncertainty","version"],"menu_items":["id","household_id","restaurant_id","location_id","vendor","name","category","description","price_cents","portion","availability","suitability","dietary_notes","source_url","verified_at","version","deleted_at"],"kitchens":["id","household_id","location_id","name","cuisine_id","linked_restaurant_id","version","deleted_at"],"hours_intervals":["id","location_id","start_minute","end_minute"],"hours_exceptions":["id","location_id","local_date","closed","note","intervals_json"],"origins":["id","household_id","name"],"travel_estimates":["origin_id","location_id","minutes","updated_at"],"prior_preferences":["household_id","restaurant_id","user_id","target","strength","source"],"settings":["household_id","config_json","version"],"decisions":["id","household_id","local_date","context_json","status","accepted_roll_id","version","created_at"],"rolls":["id","household_id","decision_id","created_by","restaurant_id","location_id","probability","distribution_json","context_json","model_version","data_revision","created_at"],"feedback":["id","household_id","roll_id","user_id","response","reason","created_at","version"],"visits":["id","household_id","restaurant_id","location_id","decision_id","meal_kind","local_date","started_at","occasion","total_cents","diners","notes","created_by","created_at","version","deleted_at"],"visit_items":["id","household_id","visit_id","user_id","kitchen_id","cuisine_id","item_name","price_cents"],"ratings":["household_id","visit_id","user_id","stars","value_stars","notes","updated_at","version"]};
const WHERE={"cuisines":["id IN (SELECT rc.cuisine_id FROM restaurant_cuisines rc JOIN restaurants r ON r.id=rc.restaurant_id WHERE r.household_id=?) OR id IN (SELECT cuisine_id FROM kitchens WHERE household_id=?) OR id IN (SELECT cuisine_id FROM visit_items WHERE household_id=?)",3],"restaurant_cuisines":["restaurant_id IN (SELECT id FROM restaurants WHERE household_id=?)",1],"hours_intervals":["location_id IN (SELECT id FROM locations WHERE household_id=?)",1],"hours_exceptions":["location_id IN (SELECT id FROM locations WHERE household_id=?)",1],"travel_estimates":["origin_id IN (SELECT id FROM origins WHERE household_id=?)",1]};
