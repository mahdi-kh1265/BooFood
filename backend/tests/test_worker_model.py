import asyncio
import sqlite3
import unittest
import uuid
from storage import migrate
from worker_model import recommend

class AsyncSQLite:
    def __init__(self,connection):self.db=connection;self.returned=0
    async def all(self,sql,args=()):
        result=[dict(x) for x in self.db.execute(sql,args)];self.returned+=len(result);return result

class WorkerModelTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row;migrate(self.db)
        self.hid=str(uuid.uuid4());self.people=[str(uuid.uuid4()),str(uuid.uuid4())]
        self.db.execute('INSERT INTO households(id,name) VALUES(?,?)',(self.hid,'Synthetic'))
        for i,p in enumerate(self.people):self.db.execute('INSERT INTO users(id,household_id,display_name,role) VALUES(?,?,?,?)',(p,self.hid,'Tester','owner' if i==0 else 'member'))
        self.ids=[]
        for c in ('fast','casual','friday','cake'):
            rid=str(uuid.uuid4());self.ids.append(rid)
            self.db.execute("INSERT INTO restaurants(id,household_id,name,category,state,dietary_status,initial_tried,price_high_cents) VALUES(?,?,?,?,'active','eligible',1,2000)",(rid,self.hid,'Synthetic '+c,c))
    def distribution(self,**kwargs):
        adapter=AsyncSQLite(self.db);result=asyncio.run(recommend(adapter,{'household_id':self.hid},{'local_date':'2026-12-14',**kwargs}));return result,adapter.returned
    def test_day_and_hard_filters(self):
        (_,m,_,_),_=self.distribution()
        (_,f,_,_),_=self.distribution(local_date='2026-12-18')
        self.assertAlmostEqual(sum(m.values()),1);self.assertGreater(f[self.ids[2]],m[self.ids[2]])
        self.assertNotIn(self.ids[3],m)
        self.assertEqual(self.distribution(budget_cents=1999)[0][1],{})
        self.assertEqual(self.distribution(allow_unknown_hours=False)[0][1],{})
    def test_known_closure_is_hard_excluded(self):
        self.db.execute("INSERT INTO restaurant_profiles(restaurant_id,household_id,operating_status) VALUES(?,?,'permanently_closed')",(self.ids[0],self.hid))
        self.assertNotIn(self.ids[0],self.distribution()[0][1])
        self.db.execute("UPDATE restaurant_profiles SET operating_status='operating'")
        self.assertIn(self.ids[0],self.distribution()[0][1])
    def test_actual_rating_and_delete_recompute(self):
        before=self.distribution()[0][2][self.ids[0]]['utility']
        vid=str(uuid.uuid4())
        self.db.execute("INSERT INTO visits(id,household_id,restaurant_id,meal_kind,local_date,created_by,created_at) VALUES(?,?,?,'dinner','2026-12-12',?,datetime('now'))",(vid,self.hid,self.ids[0],self.people[0]))
        self.assertEqual(before,self.distribution()[0][2][self.ids[0]]['utility'])
        self.db.execute("INSERT INTO ratings(household_id,visit_id,user_id,stars,updated_at) VALUES(?,?,?,5,datetime('now'))",(self.hid,vid,self.people[0]))
        self.assertGreater(self.distribution()[0][2][self.ids[0]]['utility'],before)
        self.db.execute("UPDATE visits SET deleted_at=datetime('now') WHERE id=?",(vid,))
        self.assertEqual(self.distribution()[0][2][self.ids[0]]['utility'],before)
    def test_returned_model_rows_bounded_with_long_history(self):
        for i in range(2000):
            vid=str(uuid.uuid4())
            self.db.execute("INSERT INTO visits(id,household_id,restaurant_id,meal_kind,local_date,created_by,created_at) VALUES(?,?,?,'dinner','2026-12-12',?,datetime('now'))",(vid,self.hid,self.ids[0],self.people[0]))
            for p in self.people:self.db.execute("INSERT INTO ratings(household_id,visit_id,user_id,stars,updated_at) VALUES(?,?,?,4,datetime('now'))",(self.hid,vid,p))
        _,returned=self.distribution();self.assertLess(returned,125)
