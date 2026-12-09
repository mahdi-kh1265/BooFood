"""Render a synthetic SQLite fixture as INSERT statements for local D1 only."""
import json
import sqlite3
import sys
from pathlib import Path
from browser_setup import setup
directory=Path(sys.argv[1])
data=setup(directory)
db=sqlite3.connect(data['db'])
sql='\n'.join(line for line in db.iterdump() if line.startswith('INSERT INTO'))
db.close()
(directory/'fixture.sql').write_text(sql,encoding='utf-8')
(directory/'fixture.json').write_text(json.dumps(data),encoding='utf-8')
