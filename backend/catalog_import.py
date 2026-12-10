"""Validate the private handoff format without shipping any private rows."""
import math
import re
import uuid

def prepare(rows,hid,users):
    if not isinstance(rows,list) or len(rows)!=37 or len(users)!=2:raise ValueError('Expected 37 destinations and two existing accounts')
    tables={t:[] for t in ['restaurants','cuisines','restaurant_cuisines','prior_preferences']}
    seen=set();tags=set();categories={}
    for row in rows:
        if not isinstance(row,dict):raise ValueError('Invalid catalog row')
        source=row.get('id');name=row.get('name');category=row.get('category');state=row.get('state')
        if not isinstance(source,str) or not 1<=len(source)<=120 or source in seen:raise ValueError('Duplicate or invalid source identifier')
        seen.add(source)
        if not isinstance(name,str) or not 1<=len(name.strip())<=120 or category not in {'fast','casual','friday','date','special','cake'} or state not in {'active','experimental','paused','excluded'}:raise ValueError('Invalid catalog identity or state')
        rid=str(uuid.uuid5(uuid.NAMESPACE_URL,hid+'/boofood/'+source));tried={'yes':1,'no':0,'unknown':None,'':None}.get(row.get('tried_confirmed','unknown'),'invalid')
        if tried=='invalid':raise ValueError('Invalid tried status')
        values=[]
        for key in ['price_low_cents','price_high_cents']:
            raw=row.get(key)
            if raw in ('',None):values.append(None);continue
            if isinstance(raw,bool):raise ValueError('Invalid cents')
            n=int(raw)
            if str(n)!=str(raw) or not 0<=n<=1000000:raise ValueError('Cents must be nonnegative integers')
            values.append(math.ceil(n*1.30))
        low,high=values
        if low is not None and high is not None and high<low:raise ValueError('Invalid price range')
        notes=row.get('notes','')
        if not isinstance(notes,str) or len(notes)>1800:raise ValueError('Notes too long')
        notes+='\nImported prices are provisional food-only estimates with a 30% tax/tip buffer; review all-in prices and menu choices.'
        tables['restaurants'].append({'id':rid,'household_id':hid,'name':name.strip(),'category':category,'state':state,'price_low_cents':low,'price_high_cents':high,'dietary_status':'unknown','notes':notes,'fatigue_tau':{'fast':2,'casual':4,'friday':6,'date':10,'special':21,'cake':3}[category],'version':1,'deleted_at':None,'initial_tried':tried})
        rawtags=row.get('cuisines','')
        if not isinstance(rawtags,str) or len(rawtags)>200:raise ValueError('Invalid cuisine tags')
        for tag in set(x.strip().lower() for x in re.split(r'[;|]',rawtags) if x.strip()):
            cid=str(uuid.uuid5(uuid.NAMESPACE_URL,'boofood/cuisine/'+tag))
            if cid not in tags:tables['cuisines'].append({'id':cid,'label':tag});tags.add(cid)
            tables['restaurant_cuisines'].append({'restaurant_id':rid,'cuisine_id':cid})
        for person,key in zip(users,['user1_target','user2_target']):
            raw=row.get(key)
            if raw in ('',None):continue
            target=float(raw)
            if not math.isfinite(target) or not 0<=target<=1:raise ValueError('Invalid subjective prior')
            tables['prior_preferences'].append({'household_id':hid,'restaurant_id':rid,'user_id':person,'target':target,'strength':4 if tried==1 else 2,'source':'private handoff subjective target'})
        categories[category]=categories.get(category,0)+1
    if categories.get('cake')!=1:raise ValueError('Expected 36 dinner destinations and one separate cake destination')
    return tables,{'rows':37,'categories':categories,'invented_visits':0,'observed_ratings':0,'dietary_status':'unknown until reviewed','price_buffer_percent':30}

def statements(tables):
    import json
    result=[]
    for table in ['cuisines','restaurants','restaurant_cuisines','prior_preferences']:
        rows=tables[table]
        if not rows:continue
        columns=list(rows[0]);select=','.join("json_extract(value,'$."+name+"')" for name in columns)
        result.append(('INSERT OR IGNORE INTO '+table+'('+','.join(columns)+') SELECT '+select+' FROM json_each(?)',(json.dumps(rows,allow_nan=False),)))
    return result
