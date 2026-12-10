"""Render a synthetic SQLite fixture as INSERT statements for local D1 only."""
import json
import sqlite3
import sys
from pathlib import Path
from browser_setup import setup
directory=Path(sys.argv[1])
data=setup(directory)
db=sqlite3.connect(data['db'])
order=['households','users','login_keys','password_credentials','scram_credentials','restaurants']
lines=[line for line in db.iterdump() if line.startswith('INSERT INTO')]
sql='\n'.join(line for table in order for line in lines if line.startswith('INSERT INTO "'+table+'"'))
db.close()
(directory/'fixture.sql').write_text(sql,encoding='utf-8')
(directory/'fixture.json').write_text(json.dumps(data),encoding='utf-8')
