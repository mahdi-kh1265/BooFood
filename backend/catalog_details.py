"""Validated, manually maintained public restaurant facts; separate from preferences."""
import json
import uuid
from datetime import date
from urllib.parse import urlsplit
from hours import validate_schedule

PROFILE='official_name description website_url menu_url source_url verified_at operating_status price_basis uncertainty'.split()
MENU='location_id vendor name category description price_cents portion availability suitability dietary_notes source_url verified_at'.split()
BRANCH='label address map_url website_url menu_url phone hours_source_url source_kind uncertainty'.split()

def text(value,limit=2000):
    if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid text field')
    return value

def link(value):
    if value in (None,''):return None
    text(value,1000);u=urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Use a public HTTPS source link')
    return value

def verified(value):
    if not value:return None
    date.fromisoformat(value);return value

def branch(data):
    if not isinstance(data,dict) or set(data)-set(BRANCH):raise ValueError('Unexpected branch fields')
    result={k:link(data.get(k)) if k.endswith('_url') else text(data.get(k,''),500) for k in BRANCH}
    if not result['label'].strip():raise ValueError('Branch label required')
    if result['source_kind'] not in {'official','secondary','unknown'}:raise ValueError('Invalid hours source')
    return result

def profile(data):
    if not isinstance(data,dict) or set(data)-set(PROFILE):raise ValueError('Unexpected profile fields')
    result={k:text(data.get(k,'')) for k in PROFILE if not k.endswith('_url') and k not in {'verified_at','operating_status'}}
    result.update({k:link(data.get(k)) for k in PROFILE if k.endswith('_url')})
    result['verified_at']=verified(data.get('verified_at'));result['operating_status']=data.get('operating_status','unknown')
    if result['operating_status'] not in {'operating','temporarily_closed','permanently_closed','not_yet_open','unknown'}:raise ValueError('Invalid operating status')
    return result

def menu(data):
    if not isinstance(data,dict) or set(data)-set(MENU):raise ValueError('Unexpected menu fields')
    result={k:text(data.get(k,''),120 if k=='name' else 2000) for k in MENU if k not in {'location_id','price_cents','source_url','verified_at','suitability'}}
    if not result['name'].strip():raise ValueError('Menu item name required')
    price=data.get('price_cents')
    if price is not None and (type(price) is not int or not 0<=price<=1000000):raise ValueError('Invalid published price')
    location=data.get('location_id')
    if location is not None:location=str(uuid.UUID(location))
    suitability=data.get('suitability','unknown')
    if suitability not in {'suitable','confirm','unsuitable','unknown'}:raise ValueError('Invalid menu suitability')
    result.update(location_id=location,price_cents=price,source_url=link(data.get('source_url')),verified_at=verified(data.get('verified_at')),suitability=suitability)
    return result

def bulk_insert(table,columns,rows):
    values=json.dumps(rows,separators=(',',':'),allow_nan=False)
    return ('INSERT OR IGNORE INTO '+table+'('+','.join(columns)+') SELECT '+','.join("json_extract(value,'$."+k+"')" for k in columns)+' FROM json_each(?)',(values,))

def enrichment(data,hid,existing,existing_locations=()):
    if not isinstance(data,dict) or set(data)-{'entries','op_id','expected_revision','confirm'}:raise ValueError('Unexpected enrichment fields')
    entries=data.get('entries')
    if not isinstance(entries,list) or not 1<=len(entries)<=37:raise ValueError('Expected up to 37 researched destinations')
    tables={t:[] for t in ['restaurant_profiles','locations','location_details','hours_intervals','menu_items']};seen=set()
    for entry in entries:
        if not isinstance(entry,dict) or set(entry)-{'source_id','profile','locations','menu_items'}:raise ValueError('Unexpected destination fields')
        rid=str(uuid.uuid5(uuid.NAMESPACE_URL,hid+'/boofood/'+text(entry.get('source_id'),120)))
        if rid not in existing or rid in seen:raise ValueError('Unknown or duplicate catalog destination')
        seen.add(rid);p=profile(entry.get('profile',{}));tables['restaurant_profiles'].append({'restaurant_id':rid,'household_id':hid,**p,'version':1})
        locations=entry.get('locations',[])
        if not isinstance(locations,list) or len(locations)>5:raise ValueError('Too many branches')
        location_ids=set()
        for loc in locations:
            if not isinstance(loc,dict) or set(loc)-{'key','label','address','map_url','website_url','menu_url','phone','intervals','verified_at','hours_source_url','source_kind','uncertainty'}:raise ValueError('Unexpected branch fields')
            key=text(loc.get('key','primary-location'),120);lid=str(uuid.uuid5(uuid.NAMESPACE_URL,rid+'/'+key))
            if not key or lid in location_ids:raise ValueError('Duplicate branch identity')
            location_ids.add(lid)
            schedule=loc.get('intervals');checked=verified(loc.get('verified_at')) if schedule is not None else None
            if schedule is not None:schedule=validate_schedule(schedule)
            if lid in existing_locations:continue
            tables['locations'].append({'id':lid,'household_id':hid,'restaurant_id':rid,'label':text(loc.get('label','Primary location'),120),'address':text(loc.get('address',''),500),'map_url':link(loc.get('map_url')),'website_url':link(loc.get('website_url')),'menu_url':link(loc.get('menu_url')),'hours_checked_at':checked,'version':1,'deleted_at':None})
            kind=loc.get('source_kind','unknown')
            if kind not in {'official','secondary','unknown'}:raise ValueError('Invalid hours source')
            tables['location_details'].append({'location_id':lid,'household_id':hid,'phone':text(loc.get('phone',''),80),'hours_source_url':link(loc.get('hours_source_url')),'source_kind':kind,'verified_at':checked,'uncertainty':text(loc.get('uncertainty','')),'version':1})
            for start,end in schedule or []:tables['hours_intervals'].append({'id':str(uuid.uuid5(uuid.NAMESPACE_URL,lid+'/'+str(start)+'/'+str(end))),'location_id':lid,'start_minute':start,'end_minute':end})
        items=entry.get('menu_items',[])
        if not isinstance(items,list) or len(items)>60:raise ValueError('Too many curated items')
        item_ids=set()
        for item in items:
            if not isinstance(item,dict):raise ValueError('Invalid menu item')
            item=dict(item);source_key=text(item.pop('key',''),160)
            if not source_key or source_key in item_ids:raise ValueError('Duplicate menu identity')
            item_ids.add(source_key)
            if item.get('location_key'):
                item['location_id']=str(uuid.uuid5(uuid.NAMESPACE_URL,rid+'/'+text(item.pop('location_key'),120)))
                if item['location_id'] not in location_ids:raise ValueError('Menu branch mismatch')
            m=menu(item)
            if m['location_id'] is not None and m['location_id'] not in location_ids:raise ValueError('Menu branch mismatch')
            tables['menu_items'].append({'id':str(uuid.uuid5(uuid.NAMESPACE_URL,rid+'/menu/'+source_key)),'household_id':hid,'restaurant_id':rid,**m,'version':1,'deleted_at':None})
    return tables,{'destinations':len(seen),'locations':len(tables['locations']),'menu_items':len(tables['menu_items']),'verified_schedules':sum(bool(x['hours_checked_at']) for x in tables['locations']),'existing_manual_changes':'preserved'}

def statements(tables):
    return [bulk_insert(t,list(rows[0]),rows) for t,rows in tables.items() if rows]
