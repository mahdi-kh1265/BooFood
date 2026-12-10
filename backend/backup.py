"""Versioned private backups. Authentication tables are never exported or restored."""
import json
import math
import uuid
from datetime import date
from catalog_details import profile as validate_profile,menu as validate_menu,PROFILE,MENU

COLUMNS={
 'cuisines':'id label',
 'restaurants':'id household_id name category state price_low_cents price_high_cents dietary_status notes fatigue_tau version deleted_at initial_tried',
 'restaurant_cuisines':'restaurant_id cuisine_id',
 'locations':'id household_id restaurant_id label address map_url website_url menu_url hours_checked_at version deleted_at',
 'restaurant_profiles':'restaurant_id household_id official_name description website_url menu_url source_url verified_at operating_status price_basis uncertainty version',
 'location_details':'location_id household_id phone hours_source_url source_kind verified_at uncertainty version',
 'menu_items':'id household_id restaurant_id location_id vendor name category description price_cents portion availability suitability dietary_notes source_url verified_at version deleted_at',
 'kitchens':'id household_id location_id name cuisine_id linked_restaurant_id version deleted_at',
 'hours_intervals':'id location_id start_minute end_minute',
 'hours_exceptions':'id location_id local_date closed note intervals_json',
 'origins':'id household_id name',
 'travel_estimates':'origin_id location_id minutes updated_at',
 'prior_preferences':'household_id restaurant_id user_id target strength source',
 'settings':'household_id config_json version',
 'decisions':'id household_id local_date context_json status accepted_roll_id version created_at',
 'rolls':'id household_id decision_id created_by restaurant_id location_id probability distribution_json context_json model_version data_revision created_at',
 'feedback':'id household_id roll_id user_id response reason created_at version',
 'visits':'id household_id restaurant_id location_id decision_id meal_kind local_date started_at occasion total_cents diners notes created_by created_at version deleted_at',
 'visit_items':'id household_id visit_id user_id kitchen_id cuisine_id item_name price_cents',
 'ratings':'household_id visit_id user_id stars value_stars notes updated_at version',
}
CATALOG_TABLES={'restaurant_profiles','location_details','menu_items'}
DIRECT={t for t,c in COLUMNS.items() if 'household_id' in c.split()}
WHERE={
 'cuisines':('id IN (SELECT rc.cuisine_id FROM restaurant_cuisines rc JOIN restaurants r ON r.id=rc.restaurant_id WHERE r.household_id=?) OR id IN (SELECT cuisine_id FROM kitchens WHERE household_id=?) OR id IN (SELECT cuisine_id FROM visit_items WHERE household_id=?)',3),
 'restaurant_cuisines':('restaurant_id IN (SELECT id FROM restaurants WHERE household_id=?)',1),
 'hours_intervals':('location_id IN (SELECT id FROM locations WHERE household_id=?)',1),
 'hours_exceptions':('location_id IN (SELECT id FROM locations WHERE household_id=?)',1),
 'travel_estimates':('origin_id IN (SELECT id FROM origins WHERE household_id=?)',1),
}

async def export_backup(db,hid):
    result={'format':'boofood-backup','version':2,'household_id':hid,'tables':{}}
    for table,columns in COLUMNS.items():
        where,n=('household_id=?',1) if table in DIRECT else WHERE[table]
        values=await db.all('SELECT '+','.join(columns.split())+' FROM '+table+' WHERE '+where+' LIMIT 5001',(hid,)*n)
        if len(values)>5000:raise ValueError('Backup exceeds supported size; use a private database export')
        result['tables'][table]=values
    if len(json.dumps(result,allow_nan=False).encode())>1000000:raise ValueError('Backup exceeds 1 MB; use a private database export')
    return result

def validate_backup(value,hid,users):
    legacy=value.get('version')==1
    expected=set(COLUMNS)-CATALOG_TABLES if legacy else set(COLUMNS)
    if value.get('format')!='boofood-backup' or type(value.get('version')) is not int or value.get('version') not in {1,2} or value.get('household_id')!=hid or not isinstance(value.get('tables'),dict) or set(value['tables'])!=expected:raise ValueError('Backup format or household mismatch')
    tables={t:value['tables'].get(t,[]) for t in COLUMNS};maps={};count=0
    enums={'category':{'fast','casual','friday','date','special','cake'},'occasion':{'fast','casual','friday','date','special','cake'},'state':{'active','experimental','paused','excluded'},'dietary_status':{'eligible','unknown','blocked'},'meal_kind':{'dinner','lunch','dessert','home','other'},'status':{'open','accepted','cancelled','completed'},'response':{'accept','reject','skip'},'reason':{'mood','price','distance','closed','food','dietary','recent','other'}}
    for table,columns in COLUMNS.items():
        rows=tables[table]
        if not isinstance(rows,list) or len(rows)>5000:raise ValueError('Invalid table size')
        keys=set(columns.split());seen=set();maps[table]={}
        for row in rows:
            count+=1
            if not isinstance(row,dict) or set(row)!=keys:raise ValueError('Backup columns mismatch')
            for key,field in row.items():
                if field is None:continue
                if isinstance(field,(dict,list)) or type(field) not in (int,float,str):raise ValueError('Invalid field type')
                if isinstance(field,float) and not math.isfinite(field):raise ValueError('Invalid numeric field')
                if isinstance(field,str) and len(field)>(200000 if key.endswith('_json') else 2000):raise ValueError('Field too long')
                if key=='household_id' and field!=hid:raise ValueError('Cross-household backup')
                if key in {'user_id','created_by'} and field not in users:raise ValueError('Unknown backup user')
                if key=='local_date':date.fromisoformat(field)
                if key.endswith('_url') and field and not field.startswith('https://'):raise ValueError('Only HTTPS links allowed')
                if key in {'stars','value_stars'} and (type(field) is not int or not 1<=field<=5):raise ValueError('Invalid stars')
                if key.endswith('_cents') and (type(field) is not int or field<0):raise ValueError('Invalid money')
                if key in enums and not (table=='menu_items' and key=='category') and field not in enums[key]:raise ValueError('Invalid backup enum')
                if key=='version' and (type(field) is not int or field<1):raise ValueError('Invalid version')
                if key=='diners' and (type(field) is not int or not 1<=field<=30):raise ValueError('Invalid diner count')
                if key in {'target','probability'} and (type(field) not in (int,float) or not 0<=field<=1 or key=='probability' and field==0):raise ValueError('Invalid model value')
                if key in {'fatigue_tau','strength'} and (type(field) not in (int,float) or field<=0):raise ValueError('Invalid model scale')
            if 'id' in row:
                uuid.UUID(row['id']);pk=row['id'];maps[table][pk]=row
            else:
                pk=tuple(row[k] for k in columns.split() if k.endswith('_id'))
            if pk in seen:raise ValueError('Duplicate backup identity')
            seen.add(pk)
    if count>10000:raise ValueError('Backup exceeds supported row count')
    def parent(table,key):
        if key is None:return None
        if key not in maps[table]:raise ValueError('Missing backup parent')
        return maps[table][key]
    for row in tables['locations']:parent('restaurants',row['restaurant_id'])
    for row in tables['restaurant_profiles']:
        parent('restaurants',row['restaurant_id']);validate_profile({k:row[k] for k in PROFILE})
    for row in tables['location_details']:
        parent('locations',row['location_id'])
        if row['source_kind'] not in {'official','secondary','unknown'}:raise ValueError('Invalid hours source')
        if row['verified_at']:date.fromisoformat(row['verified_at'])
    for row in tables['menu_items']:
        parent('restaurants',row['restaurant_id']);loc=parent('locations',row['location_id'])
        if loc and loc['restaurant_id']!=row['restaurant_id']:raise ValueError('Menu branch mismatch')
        validate_menu({k:row[k] for k in MENU})
    for row in tables['kitchens']:
        parent('locations',row['location_id']);parent('cuisines',row['cuisine_id']);parent('restaurants',row['linked_restaurant_id'])
    for row in tables['restaurant_cuisines']:
        parent('restaurants',row['restaurant_id']);parent('cuisines',row['cuisine_id'])
    for table in ('hours_intervals','hours_exceptions'):
        for row in tables[table]:parent('locations',row['location_id'])
    for row in tables['travel_estimates']:
        parent('origins',row['origin_id']);parent('locations',row['location_id'])
    for row in tables['prior_preferences']:parent('restaurants',row['restaurant_id'])
    for row in tables['rolls']:
        parent('decisions',row['decision_id']);parent('restaurants',row['restaurant_id'])
        loc=parent('locations',row['location_id'])
        if loc and loc['restaurant_id']!=row['restaurant_id']:raise ValueError('Roll branch mismatch')
    for row in tables['decisions']:
        roll=parent('rolls',row['accepted_roll_id'])
        if roll and roll['decision_id']!=row['id']:raise ValueError('Accepted roll mismatch')
    for row in tables['feedback']:parent('rolls',row['roll_id'])
    for row in tables['visits']:
        parent('restaurants',row['restaurant_id']);parent('decisions',row['decision_id'])
        loc=parent('locations',row['location_id'])
        if loc and loc['restaurant_id']!=row['restaurant_id']:raise ValueError('Visit branch mismatch')
    for row in tables['visit_items']:
        visit=parent('visits',row['visit_id']);kitchen=parent('kitchens',row['kitchen_id']);parent('cuisines',row['cuisine_id'])
        if kitchen and kitchen['location_id']!=visit['location_id']:raise ValueError('Visit kitchen mismatch')
    for row in tables['ratings']:parent('visits',row['visit_id'])
    json.dumps(value,allow_nan=False)
    return {'tables':{t:len(rows) for t,rows in tables.items()},'rows':count,'legacy_metadata_missing':legacy}

def restore_statements(value,hid):
    statements=[]
    for table in reversed(COLUMNS):
        if table=='cuisines':continue  # Shared labels are immutable and are not removed.
        where,n=('household_id=?',1) if table in DIRECT else WHERE[table]
        statements.append(('DELETE FROM '+table+' WHERE '+where,(hid,)*n))
    for table,columns in COLUMNS.items():
        rows=value['tables'].get(table,[])
        if not rows:continue
        names=columns.split();select=','.join("json_extract(value,'$."+name+"')" for name in names)
        prefix='INSERT OR IGNORE' if table=='cuisines' else 'INSERT'
        statements.append((prefix+' INTO '+table+'('+','.join(names)+') SELECT '+select+' FROM json_each(?)',(json.dumps(rows,allow_nan=False),)))
    return statements
