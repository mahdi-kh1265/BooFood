import asyncio
import copy
import json
import tempfile
import unittest
from pathlib import Path
from browser_setup import setup
from storage import init
from backup import export_backup,validate_backup,restore_statements

class Adapter:
    def __init__(self,db):self.db=db
    async def all(self,sql,args=()):return [dict(x) for x in self.db.execute(sql,args)]

class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.fixture=setup(self.tmp.name);self.db=init(self.fixture['db']);self.addCleanup(self.db.close)
        self.hid=self.fixture['household'];self.users=set(self.fixture['people'])
        self.backup=asyncio.run(export_backup(Adapter(self.db),self.hid))
    def test_export_and_restore_roundtrip(self):
        summary=validate_backup(self.backup,self.hid,self.users)
        self.assertEqual(summary['tables']['restaurants'],6)
        self.assertNotIn('login_keys',json.dumps(self.backup))
        self.assertNotIn('sessions',self.backup['tables'])
        before=self.db.execute('SELECT COUNT(*) FROM login_keys').fetchone()[0]
        self.db.execute('BEGIN IMMEDIATE')
        for sql,args in restore_statements(self.backup,self.hid):self.db.execute(sql,args)
        self.db.execute('COMMIT')
        self.assertEqual(asyncio.run(export_backup(Adapter(self.db),self.hid)),self.backup)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM login_keys').fetchone()[0],before)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM restaurants WHERE id=?',(self.fixture['other_place'],)).fetchone()[0],1)
    def test_foreign_backup_and_injection_rejected(self):
        bad=copy.deepcopy(self.backup);bad['household_id']='foreign'
        with self.assertRaises(ValueError):validate_backup(bad,self.hid,self.users)
        bad=copy.deepcopy(self.backup);bad['tables']['restaurants'][0]['state']='unrecognized'
        with self.assertRaises(ValueError):validate_backup(bad,self.hid,self.users)
        bad=copy.deepcopy(self.backup);bad['tables']['sessions']=[]
        with self.assertRaises(ValueError):validate_backup(bad,self.hid,self.users)
    def test_failed_restore_rolls_back(self):
        bad=copy.deepcopy(self.backup);bad['tables']['restaurants'][0]['fatigue_tau']=-1
        self.db.execute('BEGIN IMMEDIATE')
        try:
            for sql,args in restore_statements(bad,self.hid):self.db.execute(sql,args)
        except Exception:self.db.execute('ROLLBACK')
        else:self.fail('Invalid restore should fail')
        self.assertEqual(asyncio.run(export_backup(Adapter(self.db),self.hid)),self.backup)
    def test_menu_metadata_roundtrip_and_parent_validation(self):
        rid=self.fixture['restaurants'][0]
        self.db.execute("INSERT INTO restaurant_profiles(restaurant_id,household_id,operating_status,source_url) VALUES(?,?,'operating','https://example.com')",(rid,self.hid))
        import uuid
        self.db.execute("INSERT INTO menu_items(id,household_id,restaurant_id,name,category,price_cents,suitability) VALUES(?,?,?,'Synthetic bowl','Bowls',NULL,'confirm')",(str(uuid.uuid4()),self.hid,rid))
        value=asyncio.run(export_backup(Adapter(self.db),self.hid))
        self.assertEqual(value['version'],2);validate_backup(value,self.hid,self.users)
        self.db.execute('BEGIN IMMEDIATE')
        for sql,args in restore_statements(value,self.hid):self.db.execute(sql,args)
        self.db.execute('COMMIT')
        self.assertEqual(asyncio.run(export_backup(Adapter(self.db),self.hid)),value)
        bad=copy.deepcopy(value);bad['tables']['menu_items'][0]['restaurant_id']=str(uuid.uuid4())
        with self.assertRaises(ValueError):validate_backup(bad,self.hid,self.users)
    def test_legacy_backup_explicitly_reports_missing_metadata(self):
        value=copy.deepcopy(self.backup);value['version']=1
        for table in ['restaurant_profiles','location_details','menu_items']:value['tables'].pop(table)
        self.assertTrue(validate_backup(value,self.hid,self.users)['legacy_metadata_missing'])
