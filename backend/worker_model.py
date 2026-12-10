"""Bounded grouped D1 model inputs, independent of HTTP and sampling."""
import json
from collections import defaultdict
from datetime import date
from model import Place,Posterior,Context,distribution,update_deficit
from hours import opening,validate_arrival

async def recommend(db,user,context):
    hid=user['household_id'];day=date.fromisoformat(context['local_date'])
    validate_arrival(context)
    people=await db.all("SELECT id FROM users WHERE household_id=? AND active=1 ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END,id",(hid,))
    if len(people)!=2:raise ValueError('Two active accounts required')
    ids=[p['id'] for p in people]
    places=await db.all("SELECT r.*,COALESCE(p.operating_status,'unknown') operating_status FROM restaurants r LEFT JOIN restaurant_profiles p ON p.restaurant_id=r.id AND p.household_id=r.household_id WHERE r.household_id=? AND r.deleted_at IS NULL LIMIT 201",(hid,))
    if len(places)>200:raise ValueError('Catalog exceeds supported size')
    # Results are bounded by restaurants x two users x five stars, independent of history length.
    counts=await db.all("SELECT v.restaurant_id,r.user_id,r.stars,COUNT(*) n FROM visits v JOIN ratings r ON r.visit_id=v.id AND r.household_id=v.household_id WHERE v.household_id=? AND v.meal_kind='dinner' AND v.deleted_at IS NULL AND v.local_date<=? GROUP BY v.restaurant_id,r.user_id,r.stars",(hid,day.isoformat()))
    priors=await db.all('SELECT * FROM prior_preferences WHERE household_id=?',(hid,))
    prior_map={(x['restaurant_id'],x['user_id']):x for x in priors}
    grouped=defaultdict(list)
    for x in counts:grouped[(x['restaurant_id'],x['user_id'])].append(x)
    latest=await db.all("SELECT restaurant_id,MAX(local_date) last_date FROM visits WHERE household_id=? AND meal_kind='dinner' AND deleted_at IS NULL AND local_date<=? GROUP BY restaurant_id",(hid,day.isoformat()))
    last={x['restaurant_id']:x['last_date'] for x in latest}
    weekday=(day.weekday()+1)%7
    categories=['fast','casual','friday','date','special']
    habits=await db.all("SELECT COALESCE(v.occasion,r.category) category,COUNT(*) n FROM visits v LEFT JOIN restaurants r ON r.id=v.restaurant_id AND r.household_id=v.household_id WHERE v.household_id=? AND v.meal_kind='dinner' AND v.deleted_at IS NULL AND v.local_date<=? AND CAST(strftime('%w',v.local_date) AS INTEGER)=? GROUP BY COALESCE(v.occasion,r.category)",(hid,day.isoformat(),weekday))
    day_counts=[sum(x['n'] for x in habits if x['category']==c) for c in categories]
    # Bounded EWMA tail: omitted influence <= .9**100. Exact correction is replayed within tail.
    pairs=await db.all("SELECT v.local_date,v.id,a.stars a,b.stars b FROM visits v JOIN ratings a ON a.visit_id=v.id AND a.household_id=v.household_id AND a.user_id=? JOIN ratings b ON b.visit_id=v.id AND b.household_id=v.household_id AND b.user_id=? WHERE v.household_id=? AND v.deleted_at IS NULL AND v.meal_kind='dinner' AND v.local_date<=? ORDER BY v.local_date DESC,v.id DESC LIMIT 100",(ids[0],ids[1],hid,day.isoformat()))
    deficit=0.
    for p in reversed(pairs):deficit=update_deficit(deficit,p['a'],p['b'])
    cuisines=await db.all('SELECT rc.restaurant_id,c.label FROM restaurant_cuisines rc JOIN restaurants r ON r.id=rc.restaurant_id JOIN cuisines c ON c.id=rc.cuisine_id WHERE r.household_id=?',(hid,))
    tags=defaultdict(set)
    for x in cuisines:tags[x['restaurant_id']].add(x['label'])
    cuisine_last={}
    for rid,d in last.items():
        for tag in tags[rid]:cuisine_last[tag]=max(cuisine_last.get(tag,d),d)
    feedback=await db.all("SELECT ro.restaurant_id,f.response,f.reason,COUNT(*) n FROM feedback f JOIN rolls ro ON ro.id=f.roll_id AND ro.household_id=f.household_id WHERE f.household_id=? AND json_extract(ro.context_json,'$.mode')=? GROUP BY ro.restaurant_id,f.response,f.reason",(hid,context.get('mode','auto')))
    model=[]
    locations=await db.all('SELECT id,restaurant_id,hours_checked_at FROM locations WHERE household_id=? AND deleted_at IS NULL LIMIT 601',(hid,))
    if len(locations)>600:raise ValueError('Too many branches')
    hours=await db.all('SELECT h.location_id,h.start_minute,h.end_minute FROM hours_intervals h JOIN locations l ON l.id=h.location_id WHERE l.household_id=? AND l.deleted_at IS NULL',(hid,))
    exceptions=await db.all("SELECT e.* FROM hours_exceptions e JOIN locations l ON l.id=e.location_id WHERE l.household_id=? AND e.local_date BETWEEN ? AND date(?,'+1 day')",(hid,day.isoformat(),day.isoformat()))
    exception_map={(e['location_id'],e['local_date']):e for e in exceptions};branches={}
    locations_by_place=defaultdict(list);periods_by_location=defaultdict(list)
    for loc in locations:locations_by_place[loc['restaurant_id']].append(loc)
    for h in hours:periods_by_location[h['location_id']].append((h['start_minute'],h['end_minute']))
    for x in places:
        rid=x['id'];tried=x['initial_tried']==1 or rid in last;posterior=[]
        for person in ids:
            prior=prior_map.get((rid,person));p=Posterior.prior(prior['target'] if prior else .5,prior['strength'] if prior else (4 if tried else 2))
            for rating in grouped[(rid,person)]:p=p.observe(rating['stars'],rating['n'])
            posterior.append(p)
        accepted=sum(f['n'] for f in feedback if f['restaurant_id']==rid and f['response']=='accept')
        rejected=sum(f['n'] for f in feedback if f['restaurant_id']==rid and f['response']=='reject' and f['reason']=='food')
        days=(day-date.fromisoformat(last[rid])).days if rid in last else None
        cd={tag:(day-date.fromisoformat(cuisine_last[tag])).days for tag in tags[rid] if tag in cuisine_last}
        states=[]
        for loc in locations_by_place[rid]:
            periods=periods_by_location[loc['id']]
            states.append((loc,opening(loc,periods,exception_map,context)))
        status='open' if any(s=='open' for _,s in states) else ('closed' if states and all(s=='closed' for _,s in states) else 'unknown')
        feasible=[loc for loc,s in states if s=='open'] or [loc for loc,s in states if s=='unknown' and context.get('allow_unknown_hours',True)]
        branches[rid]=sorted(loc['id'] for loc in feasible)
        model.append(Place(rid,x['category'],frozenset(tags[rid]),x['price_high_cents'],posterior[0],posterior[1],tried,x['state'] in {'active','experimental'} and x['operating_status'] in {'operating','unknown'},x['dietary_status']=='eligible',status,days,x['fatigue_tau'],cd,(2+accepted)/(4+accepted+rejected)))
    ctx=Context(weekday=day.weekday(),mode=context.get('mode','auto'),budget_cents=context.get('budget_cents'),exploration=context.get('exploration',.25),allow_special=context.get('allow_special',False),allow_unknown_hours=context.get('allow_unknown_hours',True),allow_unknown_price=context.get('allow_unknown_price',False),vetoes=frozenset(context.get('veto_ids',[])),day_counts=tuple(day_counts),fairness_deficit=deficit if context.get('fairness',True) else 0.)
    probs,details,excluded=distribution(model,ctx)
    for rid,detail in details.items():detail['eligible_location_ids']=branches[rid]
    return places,{k:v for k,v in probs.items() if v>0},details,excluded

