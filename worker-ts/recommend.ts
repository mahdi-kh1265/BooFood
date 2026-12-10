import {Posterior,distribution,updateDeficit} from './model.ts';
import {check,day} from './common.ts';
import {dayNumber,weekday,opening,validateArrival} from './hours.ts';
const grouped=(rows,key)=>{const result=new Map();for(const row of rows){const k=key(row);if(!result.has(k))result.set(k,[]);result.get(k).push(row)}return result};
export async function recommend(db,user,c){
  const hid=user.household_id,date=day(c.local_date),dateNumber=dayNumber(date),week=weekday(date);validateArrival(c);
  // Independent bounded queries share one D1 transaction/bridge crossing.
  const commands=[
    ["SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id",[hid]],
    ["SELECT r.id,r.name,r.category,r.state,r.dietary_status,r.initial_tried,r.price_high_cents,r.fatigue_tau,COALESCE(p.operating_status,'unknown') operating_status FROM restaurants r LEFT JOIN restaurant_profiles p ON p.restaurant_id=r.id AND p.household_id=r.household_id WHERE r.household_id=? AND r.deleted_at IS NULL LIMIT 201",[hid]],
    ["SELECT v.restaurant_id,r.user_id,r.stars,COUNT(*) n FROM visits v JOIN ratings r ON r.visit_id=v.id AND r.household_id=v.household_id WHERE v.household_id=? AND v.meal_kind='dinner' AND v.deleted_at IS NULL AND v.local_date<=? GROUP BY v.restaurant_id,r.user_id,r.stars",[hid,date]],
    ['SELECT restaurant_id,user_id,target,strength FROM prior_preferences WHERE household_id=?',[hid]],
    ["SELECT restaurant_id,MAX(local_date) last_date FROM visits WHERE household_id=? AND meal_kind='dinner' AND deleted_at IS NULL AND local_date<=? GROUP BY restaurant_id",[hid,date]],
    ["SELECT COALESCE(v.occasion,r.category) category,COUNT(*) n FROM visits v LEFT JOIN restaurants r ON r.id=v.restaurant_id AND r.household_id=v.household_id WHERE v.household_id=? AND v.meal_kind='dinner' AND v.deleted_at IS NULL AND v.local_date<=? AND CAST(strftime('%w',v.local_date) AS INTEGER)=? GROUP BY COALESCE(v.occasion,r.category)",[hid,date,(week+1)%7]],
    ['SELECT rc.restaurant_id,c.label FROM restaurant_cuisines rc JOIN restaurants r ON r.id=rc.restaurant_id JOIN cuisines c ON c.id=rc.cuisine_id WHERE r.household_id=?',[hid]],
    ["SELECT ro.restaurant_id,f.response,f.reason,COUNT(*) n FROM feedback f JOIN rolls ro ON ro.id=f.roll_id AND ro.household_id=f.household_id WHERE f.household_id=? AND json_extract(ro.context_json,'$.mode')=? GROUP BY ro.restaurant_id,f.response,f.reason",[hid,c.mode??'auto']],
    ['SELECT id,restaurant_id,hours_checked_at FROM locations WHERE household_id=? AND deleted_at IS NULL LIMIT 601',[hid]],
    ['SELECT h.location_id,h.start_minute,h.end_minute FROM hours_intervals h JOIN locations l ON l.id=h.location_id WHERE l.household_id=? AND l.deleted_at IS NULL',[hid]],
    ["SELECT e.* FROM hours_exceptions e JOIN locations l ON l.id=e.location_id WHERE l.household_id=? AND e.local_date BETWEEN ? AND date(?,'+1 day')",[hid,date,date]],
    ["SELECT v.local_date,v.id,a.stars a,b.stars b FROM visits v JOIN ratings a ON a.visit_id=v.id AND a.household_id=v.household_id AND a.user_id=(SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id LIMIT 1) JOIN ratings b ON b.visit_id=v.id AND b.household_id=v.household_id AND b.user_id=(SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id LIMIT 1 OFFSET 1) WHERE v.household_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' AND v.local_date<=? ORDER BY v.local_date DESC,v.id DESC LIMIT 100",[hid,hid,hid,date]],
  ];
  const [people,places,counts,priors,latest,habits,cuisines,feedback,locations,hours,exceptions,pairs]=(await db.batch(commands)).map(x=>x.results);
  check(people.length===2,'Two active accounts required');check(places.length<=200,'Catalog exceeds supported size');check(locations.length<=600,'Too many branches');
  const ids=people.map(p=>p.id),priorMap=new Map(priors.map(p=>[p.restaurant_id+':'+p.user_id,p])),ratings=grouped(counts,x=>x.restaurant_id+':'+x.user_id),last=new Map(latest.map(x=>[x.restaurant_id,x.last_date]));
  const tags=new Map();for(const x of cuisines){if(!tags.has(x.restaurant_id))tags.set(x.restaurant_id,new Set());tags.get(x.restaurant_id).add(x.label)}
  const cuisineLast=new Map();for(const [rid,date]of last)for(const tag of tags.get(rid)||[])cuisineLast.set(tag,cuisineLast.has(tag)&&cuisineLast.get(tag)>date?cuisineLast.get(tag):date);
  let deficit=0;for(const pair of pairs.slice().reverse())deficit=updateDeficit(deficit,pair.a,pair.b);
  const byPlace=grouped(locations,x=>x.restaurant_id),byLocation=grouped(hours,x=>x.location_id),exceptionMap=new Map(exceptions.map(e=>[e.location_id+':'+e.local_date,e])),branches={},model=[];
  for(const x of places){
    const rid=x.id,active=['active','experimental'].includes(x.state)&&['operating','unknown'].includes(x.operating_status),dietary=x.dietary_status==='eligible';
    // These are the first two hard filters in the canonical distribution. An
    // excluded place never needs posterior, hours or fatigue reconstruction.
    if(!active||!dietary){model.push({id:rid,category:x.category,cuisines:[],price_cents:null,p1:null,p2:null,active,dietary_ok:dietary});continue}
    const tried=x.initial_tried===1||last.has(rid),posterior=[];
    for(const id of ids){const prior=priorMap.get(rid+':'+id);let p=Posterior.prior(prior?prior.target:.5,prior?prior.strength:tried?4:2);for(const r of ratings.get(rid+':'+id)||[])p=p.observe(r.stars,r.n);posterior.push(p)}
    const accepted=feedback.filter(f=>f.restaurant_id===rid&&f.response==='accept').reduce((sum,f)=>sum+f.n,0),rejected=feedback.filter(f=>f.restaurant_id===rid&&f.response==='reject'&&f.reason==='food').reduce((sum,f)=>sum+f.n,0);
    const states=(byPlace.get(rid)||[]).map(loc=>[loc,opening(loc,(byLocation.get(loc.id)||[]).map(h=>[h.start_minute,h.end_minute]),exceptionMap,c)]);
    const status=states.some(([,s])=>s==='open')?'open':states.length&&states.every(([,s])=>s==='closed')?'closed':'unknown';
    const open=states.filter(([,s])=>s==='open'),feasible=open.length?open:states.filter(([,s])=>s==='unknown'&&(c.allow_unknown_hours??true));branches[rid]=feasible.map(([loc])=>loc.id).sort();
    const cuisineDays={};for(const tag of tags.get(rid)||[])if(cuisineLast.has(tag))cuisineDays[tag]=dateNumber-dayNumber(cuisineLast.get(tag));
    model.push({id:rid,category:x.category,cuisines:[...tags.get(rid)||[]],price_cents:x.price_high_cents,p1:posterior[0],p2:posterior[1],tried,active:['active','experimental'].includes(x.state)&&['operating','unknown'].includes(x.operating_status),dietary_ok:x.dietary_status==='eligible',opening:status,last_days:last.has(rid)?dateNumber-dayNumber(last.get(rid)):null,fatigue_tau:x.fatigue_tau,cuisine_days:cuisineDays,acceptance:(2+accepted)/(4+accepted+rejected)});
  }
  const [probs,details,excluded]=distribution(model,{weekday:week,mode:c.mode??'auto',budget_cents:c.budget_cents??null,exploration:c.exploration??.25,allow_special:c.allow_special??false,allow_unknown_hours:c.allow_unknown_hours??true,allow_unknown_price:c.allow_unknown_price??false,vetoes:c.veto_ids??[],day_counts:['fast','casual','friday','date','special'].map(cat=>habits.filter(x=>x.category===cat).reduce((n,x)=>n+x.n,0)),fairness_deficit:(c.fairness??true)?deficit:0});
  for(const [rid,detail]of Object.entries(details))detail.eligible_location_ids=branches[rid];
  return [places,Object.fromEntries(Object.entries(probs).filter(([,p])=>p>0)),details,excluded];
}

