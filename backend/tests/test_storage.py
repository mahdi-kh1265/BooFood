import hashlib
import json
import os
import tempfile
import unittest
import uuid
from io import BytesIO
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from storage import init

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.addCleanup(self.dir.cleanup)
        server.DB_PATH=str(Path(self.dir.name)/'test.sqlite')
        self.db=init(server.DB_PATH)
        self.hid=str(uuid.uuid4());self.people=[str(uuid.uuid4()),str(uuid.uuid4())]
        self.db.execute('INSERT INTO households(id,name) VALUES(?,?)',(self.hid,'Synthetic'))
        self.keys=[]
        for i,p in enumerate(self.people):
            k='synthetic-'+str(uuid.uuid4());self.keys.append(k)
            self.db.execute('INSERT INTO users(id,household_id,display_name,role) VALUES(?,?,?,?)',(p,self.hid,'Tester '+str(i),'member'))
            self.db.execute("INSERT INTO login_keys VALUES(?,?,?,datetime('now'),NULL)",(str(uuid.uuid4()),p,hashlib.sha256(k.encode()).hexdigest()))
        self.rid=str(uuid.uuid4())
        self.db.execute("INSERT INTO restaurants(id,household_id,name,category,state,price_high_cents,dietary_status,initial_tried) VALUES(?,?,'Synthetic Bistro','casual','active',2000,'eligible',1)",(self.rid,self.hid))
        self.db.close()
    def call(self,path,method='GET',data=None,cookie=None,csrf=None):
        payload=json.dumps(data).encode() if data is not None else None
        req=server.Handler.__new__(server.Handler)
        req.path='/api/v1'+path;req.command=method
        req.headers={'Content-Length':str(len(payload)) if payload else '0','Host':'localhost',**({'Cookie':cookie} if cookie else {}),**({'X-CSRF-Token':csrf} if csrf else {})}
        req.rfile=BytesIO(payload or b'')
        req.respond=lambda obj,status=200,cookie=None: (status,obj,{'Set-Cookie':cookie})
        try:
            return req.dispatch()
        except server.ApiError as e:
            return e.status,{'error':{'code':e.code,'message':e.message}},{}
    def login(self,index):
        status,data,headers=self.call('/auth/login','POST',{'key':self.keys[index]})
        self.assertEqual(status,200)
        return headers.get('Set-Cookie').split(';')[0],data['csrf']
    def test_schema_and_sessions(self):
        db=init(server.DB_PATH)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()[0],28)
        self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        db.close()
        self.assertEqual(self.call('/restaurants')[0],401)
        cookie,csrf=self.login(0)
        self.assertEqual(self.call('/me',cookie=cookie)[1]['id'],self.people[0])
        self.assertEqual(self.call('/auth/logout','POST',{},cookie)[0],403)
        self.assertEqual(self.call('/auth/logout','POST',{},cookie,csrf)[0],200)
        self.assertEqual(self.call('/me',cookie=cookie)[0],401)
    def test_roll_persistence_and_visit_learning(self):
        cookie,csrf=self.login(0)
        d='2026-12-09';status,created,_=self.call('/decisions','POST',{'local_date':d},cookie,csrf)
        self.assertEqual(status,201);decision=created['decision'];op=str(uuid.uuid4())
        body={'op_id':op,'expected_version':1,'context':{'local_date':d,'mode':'everyday','exploration':.25}}
        # Casual synthetic place is eligible in everyday mode.
        status,roll,_=self.call('/decisions/'+decision['id']+'/roll','POST',body,cookie,csrf)
        self.assertEqual(status,201);self.assertEqual(roll['probability'],1)
        self.assertEqual(self.call('/decisions/'+decision['id']+'/roll','POST',body,cookie,csrf)[1]['roll_id'],op)
        self.assertEqual(self.call('/decisions/'+decision['id']+'/accept','POST',{'roll_id':op,'expected_version':2},cookie,csrf)[0],200)
        visit=str(uuid.uuid4());entry={'op_id':visit,'restaurant_id':self.rid,'local_date':d,'meal_kind':'dinner','total_cents':3400,'diners':2}
        self.assertEqual(self.call('/visits','POST',entry,cookie,csrf)[0],201)
        self.assertEqual(self.call('/visits','POST',entry,cookie,csrf)[0],200)
        self.assertEqual(self.call('/visits','POST',{**entry,'total_cents':3500},cookie,csrf)[0],409)
        second,csrf2=self.login(1)
        self.assertEqual(self.call('/visits/'+visit+'/rating','PUT',{'stars':5,'expected_version':0},cookie,csrf)[0],200)
        self.assertEqual(self.call('/visits/'+visit+'/rating','PUT',{'stars':3,'expected_version':0},second,csrf2)[0],200)
        self.assertEqual(self.call('/visits/'+visit+'/rating','PUT',{'stars':1,'expected_version':0},cookie,csrf)[0],409)
        self.assertEqual(self.call('/stats',cookie=cookie)[1]['observed'],{'dinners':1,'known_bills':1,'known_spend_cents':3400})
        self.assertEqual(len(self.call('/visits',cookie=second)[1]['visits'][0]['ratings']),2)
    def test_household_scope(self):
        db=init(server.DB_PATH);other=str(uuid.uuid4());db.execute('INSERT INTO households(id,name) VALUES(?,?)',(other,'Other'));db.close()
        cookie,csrf=self.login(0)
        self.assertEqual(self.call('/restaurants',cookie=cookie)[1]['restaurants'][0]['id'],self.rid)
        self.assertEqual(self.call('/visits','POST',{'op_id':str(uuid.uuid4()),'restaurant_id':str(uuid.uuid4()),'local_date':'2026-12-09'},cookie,csrf)[0],404)
    def test_versioned_catalog_and_corrections(self):
        cookie,csrf=self.login(0)
        status,updated,_=self.call('/restaurants/'+self.rid,'PATCH',{'expected_version':1,'price_high_cents':2200,'dietary_status':'blocked'},cookie,csrf)
        self.assertEqual(status,200);self.assertEqual(updated['version'],2)
        self.assertEqual(self.call('/restaurants/'+self.rid,'PATCH',{'expected_version':1,'state':'excluded'},cookie,csrf)[0],409)
        self.assertEqual(self.call('/restaurants/'+self.rid,'PATCH',{'expected_version':2,'state':'active','dietary_status':'eligible','price_high_cents':1900},cookie,csrf)[0],200)
        entry={'op_id':str(uuid.uuid4()),'restaurant_id':self.rid,'local_date':'2026-12-09','meal_kind':'dinner','total_cents':3500}
        self.assertEqual(self.call('/visits','POST',entry,cookie,csrf)[0],201)
        vid=entry['op_id']
        self.assertEqual(self.call('/visits/'+vid+'/rating','PUT',{'stars':5,'expected_version':0},cookie,csrf)[0],200)
        self.assertEqual(self.call('/stats',cookie=cookie)[1]['observed']['dinners'],1)
        self.assertEqual(self.call('/visits/'+vid,'PATCH',{'expected_version':1,'total_cents':None},cookie,csrf)[0],200)
        self.assertEqual(self.call('/stats',cookie=cookie)[1]['observed']['known_bills'],0)
        self.assertEqual(self.call('/visits/'+vid,'DELETE',{'expected_version':1},cookie,csrf)[0],409)
        self.assertEqual(self.call('/visits/'+vid,'DELETE',{'expected_version':2},cookie,csrf)[0],200)
        self.assertEqual(self.call('/stats',cookie=cookie)[1]['observed']['dinners'],0)
        db=init(server.DB_PATH);user,pmap,probs,details,excluded=server.snapshot(db,self.people[0],{'local_date':'2026-12-09','mode':'everyday'});db.close()
        self.assertIn(self.rid,probs)

if __name__=='__main__':unittest.main()
