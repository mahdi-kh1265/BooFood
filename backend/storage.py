"""SQLite adapter for local development. No household data belongs in source control."""
import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).parent / 'migrations' / '0001_initial.sql'

def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA busy_timeout=10000')
    return db

def migrate(db):
    db.executescript(SCHEMA.read_text(encoding='utf-8'))
    db.execute('ALTER TABLE restaurants ADD COLUMN initial_tried INTEGER CHECK(initial_tried IN (0,1))')
    db.executescript((SCHEMA.parent/'0007_public_catalog.sql').read_text(encoding='utf-8'))

def init(path):
    db = connect(path)
    if not db.execute("SELECT name FROM sqlite_master WHERE name='households'").fetchone():
        migrate(db)
    elif not db.execute("SELECT name FROM sqlite_master WHERE name='menu_items'").fetchone():
        db.executescript((SCHEMA.parent/'0007_public_catalog.sql').read_text(encoding='utf-8'))
    return db
