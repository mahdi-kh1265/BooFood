"""Compare actual SQL aggregation, correction replay and receipt hashes."""
import asyncio,hashlib,json,random,shutil,sqlite3,subprocess,tempfile,unittest,uuid
from datetime import date,timedelta
from pathlib import Path
from storage import migrate
from worker_model import recommend
from catalog_import import prepare
from catalog_details import enrichment
import test_cross_language as core_tests

def uid(text):return str(uuid.uuid5(uuid.NAMESPACE_URL,'boofood-synthetic-ts:'+text))
class Adapter:
    def __init__(self,db):self.db=db
    async def all(self,sql,args=()):return [dict(r) for r in self.db.execute(sql,args)]

class TypeScriptIntegrationTests(unittest.TestCase):
    def run_node(self,cases):
        runner=Path(__file__).resolve().parents[2]/'worker-ts'/'integration-runner.mjs'
        result=subprocess.run([shutil.which('node') or 'node','--experimental-strip-types',str(runner)],input=json.dumps(cases),text=True,encoding='utf-8',capture_output=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)
        return json.loads(result.stdout)
    def test_catalog_identity_and_enrichment_parity(self):
        hid=uid('household');people=[uid('owner'),uid('member')]
        rows=[dict(id='synthetic-'+str(i),name='Synthetic café '+str(i),category='cake' if i==36 else 'fast',state='active',tried_confirmed='yes' if i%2 else 'unknown',price_low_cents='1010',price_high_cents='1515',cuisines='synthetic',notes='Synthetic note فارسی',user1_target='0.7',user2_target='0.4') for i in range(37)]
        tables,summary=prepare(rows,hid,people);existing=[x['id'] for x in tables['restaurants']]
        entries=[dict(source_id=row['id'],profile=dict(official_name=row['name'],operating_status='operating',source_url='https://example.com/menu'),locations=[dict(key='primary-location',label='Synthetic branch',intervals=[[0,10080]],verified_at='2026-12-09',source_kind='official')],menu_items=[dict(key='item-'+str(j),name='Synthetic item '+str(j),price_cents=None if j==0 else 1200+j*25,location_key='primary-location',suitability='confirm',source_url='https://example.com/menu') for j in range(10 if i<4 else 9)]) for i,row in enumerate(rows)]
        data={'entries':entries};enriched=enrichment(data,hid,set(existing));locations=[x['id'] for x in enriched[0]['locations']]
        expected=[[tables,summary],enriched,enrichment(data,hid,set(existing),set(locations))]
        actual=self.run_node([dict(action='catalog',rows=rows,hid=hid,people=people),dict(action='enrichment',data=data,hid=hid,existing=existing),dict(action='enrichment',data=data,hid=hid,existing=existing,existing_locations=locations)])
        self.assertEqual(actual,json.loads(json.dumps(expected)))
    def test_existing_journal_receipt_hashes(self):
        cases=[];expected=[]
        for n in [None,0,1,2000,0.25,.0001,.00001,.000001,1e-7,1e21]:
            data={'op_id':uid('op'),'notes':'Synthetic café فارسی 🍲\n\x7f','total_cents':2000,'nested':{'x':n}}
            user={'_mutation_path':'POST:/api/v1/visits'}
            # The unchanged frontend serializes JS numbers. Normalizing through
            # its JSON spelling determines Python int versus float parsing.
            cases.append(dict(action='hash',user=user,data=data))
            normalized=json.loads(json.dumps(data))
            if n==1e21:normalized['nested']['x']=1e21
            expected.append(hashlib.sha256(json.dumps({'route':user['_mutation_path'],'data':normalized},sort_keys=True,separators=(',',':')).encode()).hexdigest())
        self.assertEqual(self.run_node(cases),expected)
    def test_sql_model_hours_and_corrections(self):
        rng=random.Random(41);hid=uid('household');people=[uid('owner'),uid('member')];cases=[];expected=[]
        with tempfile.TemporaryDirectory() as directory:
            db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;migrate(db)
            db.execute('INSERT INTO households(id,name) VALUES(?,?)',(hid,'Synthetic SQL parity'))
            for i,person in enumerate(people):db.execute('INSERT INTO users(id,household_id,display_name,role) VALUES(?,?,?,?)',(person,hid,'Synthetic','owner' if i==0 else 'member'))
            ids=[]
            for i,category in enumerate(['fast','casual','friday','date','special','cake','fast','casual']):
                rid=uid('place'+str(i));ids.append(rid)
                db.execute('INSERT INTO restaurants(id,household_id,name,category,state,dietary_status,initial_tried,price_high_cents) VALUES(?,?,?,?,?,?,?,?)',(rid,hid,'Synthetic '+str(i),category,'active','unknown' if i==7 else 'eligible',None if i%3==0 else i%2,None if i==6 else 2000+i*500))
                lid=uid('location'+str(i));db.execute('INSERT INTO locations(id,household_id,restaurant_id,label,hours_checked_at) VALUES(?,?,?,?,?)',(lid,hid,rid,'Synthetic','2026-12-01' if i%2==0 else None))
                db.execute('INSERT INTO hours_intervals VALUES(?,?,?,?)',(uid('hours'+str(i)),lid,0,10080))
                if i==0:db.execute('INSERT INTO hours_exceptions(id,location_id,local_date,closed,intervals_json) VALUES(?,?,?,?,?)',(uid('exception'),lid,'2026-12-15',1,'[]'))
                if i==1:db.execute("INSERT INTO restaurant_profiles(restaurant_id,household_id,operating_status) VALUES(?,?,'permanently_closed')",(rid,hid))
                for j,person in enumerate(people):db.execute('INSERT INTO prior_preferences VALUES(?,?,?,?,?,?)',(hid,rid,person,.3+.4*j,4,'synthetic'))
                tag='tag'+str(i%2);db.execute('INSERT OR IGNORE INTO cuisines VALUES(?,?)',(uid(tag),tag));db.execute('INSERT INTO restaurant_cuisines VALUES(?,?)',(rid,uid(tag)))
            for i in range(150):
                vid=uid('visit'+str(i));d=(date(2026,8,1)+timedelta(days=i)).isoformat();rid=ids[i%7]
                db.execute("INSERT INTO visits(id,household_id,restaurant_id,meal_kind,local_date,created_by,created_at) VALUES(?,?,?,'dinner',?,?,datetime('now'))",(vid,hid,rid,d,people[0]))
                for person in people:db.execute("INSERT INTO ratings(household_id,visit_id,user_id,stars,updated_at) VALUES(?,?,?,?,datetime('now'))",(hid,vid,person,rng.randint(1,5)))
            for phase in range(3):
                if phase==1:
                    db.execute('UPDATE ratings SET stars=1,version=version+1 WHERE user_id=?',(people[0],));db.execute("UPDATE visits SET restaurant_id=?,local_date='2026-12-13',version=version+1 WHERE id=?",(ids[0],uid('visit140')))
                if phase==2:db.execute("UPDATE visits SET deleted_at=datetime('now'),version=version+1 WHERE id IN (?,?)",(uid('visit140'),uid('visit141')))
                db.commit()
                path=Path(directory)/('phase'+str(phase)+'.sqlite');copy=sqlite3.connect(path);db.backup(copy);copy.close()
                for offset in range(7):
                    for mode in ['auto','everyday','friday','date','special','cake']:
                        context={'local_date':(date(2026,12,14)+timedelta(days=offset)).isoformat(),'mode':mode,'allow_unknown_hours':offset%2==0,'fairness':offset%3!=0,'local_time':'23:30' if offset==6 else '18:00','meal_minutes':90,'exploration':.35}
                        result=asyncio.run(recommend(Adapter(db),{'household_id':hid},context))
                        cases.append(dict(db=str(path),user={'household_id':hid},context=context));expected.append(result[1:])
            db.close()
            actual=self.run_node(cases)
        comparison=core_tests.CrossLanguageTests()
        comparison.assertClose(expected,actual)

