import copy
import sqlite3
import unittest
import uuid
from catalog_details import enrichment,statements,menu,profile
from catalog_import import prepare
from storage import migrate

class CatalogDetailsTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.addCleanup(self.db.close);self.db.execute('PRAGMA foreign_keys=ON');migrate(self.db)
        self.hid=str(uuid.uuid4());self.rid=str(uuid.uuid5(uuid.NAMESPACE_URL,self.hid+'/boofood/synthetic'))
        self.db.execute("INSERT INTO households(id,name) VALUES(?,'Synthetic')",(self.hid,))
        self.db.execute("INSERT INTO restaurants(id,household_id,name,category,state,dietary_status) VALUES(?,?,'Synthetic','fast','experimental','unknown')",(self.rid,self.hid))
        self.entry={'source_id':'synthetic','profile':{'official_name':'Synthetic restaurant','operating_status':'operating','source_url':'https://example.com/menu','verified_at':'2026-12-09'},'locations':[{'key':'primary-location','address':'123 Synthetic St','intervals':[[660,1260]],'verified_at':'2026-12-09','source_kind':'official','hours_source_url':'https://example.com/hours'}],'menu_items':[{'key':'rice','location_key':'primary-location','name':'Rice bowl','category':'Bowls','price_cents':None,'suitability':'confirm','source_url':'https://example.com/menu'}]}

    def apply(self):
        tables,summary=enrichment({'entries':[self.entry]},self.hid,{self.rid})
        for sql,args in statements(tables):self.db.execute(sql,args)
        return tables,summary

    def test_sources_unknown_prices_and_deterministic_manual_preservation(self):
        tables,summary=self.apply()
        self.assertEqual(summary['verified_schedules'],1)
        self.assertIsNone(tables['menu_items'][0]['price_cents'])
        self.db.execute("UPDATE menu_items SET price_cents=1775,version=2")
        self.db.execute("UPDATE restaurant_profiles SET description='Manually corrected',version=2")
        self.apply()
        self.assertEqual(self.db.execute('SELECT count(*) FROM menu_items').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT price_cents FROM menu_items').fetchone()[0],1775)
        self.assertEqual(self.db.execute('SELECT description FROM restaurant_profiles').fetchone()[0],'Manually corrected')
        self.assertEqual(self.db.execute('SELECT count(*) FROM visits').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT dietary_status FROM restaurants').fetchone()[0],'unknown')

    def test_cross_household_and_branch_references_rejected(self):
        with self.assertRaises(ValueError):enrichment({'entries':[self.entry]},str(uuid.uuid4()),{self.rid})
        bad=copy.deepcopy(self.entry);bad['menu_items'][0]['location_key']='foreign'
        with self.assertRaises(ValueError):enrichment({'entries':[bad]},self.hid,{self.rid})
        bad=copy.deepcopy(self.entry);bad['menu_items'][0].pop('location_key');bad['menu_items'][0]['location_id']=str(uuid.uuid4())
        with self.assertRaises(ValueError):enrichment({'entries':[bad]},self.hid,{self.rid})

    def test_existing_manual_schedule_is_not_replaced(self):
        tables,_=self.apply();lid=tables['locations'][0]['id']
        self.db.execute('DELETE FROM hours_intervals')
        result,summary=enrichment({'entries':[self.entry]},self.hid,{self.rid},{lid})
        self.assertEqual(summary['locations'],0)
        self.assertEqual(result['hours_intervals'],[])

    def test_validation_rejects_duplicate_identity_and_unsafe_links(self):
        for bad in [{'name':'Rice','source_url':'javascript:alert(1)'},{'name':'Rice','price_cents':1.2},{'name':'Rice','price_cents':True},{'name':'Rice','suitability':'certified'}]:
            with self.assertRaises(ValueError):menu(bad)
        with self.assertRaises(ValueError):profile({'website_url':'https://user:password@example.com'})
        bad=copy.deepcopy(self.entry);bad['locations']*=2
        with self.assertRaises(ValueError):enrichment({'entries':[bad]},self.hid,{self.rid})
        with self.assertRaises(ValueError):enrichment({'entries':[None]},self.hid,{self.rid})

    def test_private_csv_cuisine_separators(self):
        rows=[{'id':'synthetic-'+str(i),'name':'Synthetic '+str(i),'category':'cake' if i==36 else 'fast','state':'active','cuisines':'synthetic rice;synthetic noodles|synthetic soup'} for i in range(37)]
        tables,_=prepare(rows,self.hid,[str(uuid.uuid4()),str(uuid.uuid4())])
        self.assertEqual({x['label'] for x in tables['cuisines']},{'synthetic rice','synthetic noodles','synthetic soup'})
        self.assertEqual(len(tables['restaurant_cuisines']),37*3)
