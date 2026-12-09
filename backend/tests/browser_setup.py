"""Disposable synthetic CI database. Never run against a production DB."""
import hashlib
import json
import secrets
import sys
import uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from storage import init

def setup(directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    path=directory/'browser.sqlite';db=init(path)
    household=str(uuid.uuid4());people=[];keys=[]
    db.execute('INSERT INTO households(id,name) VALUES(?,?)',(household,'Synthetic CI'))
    for i in range(2):
        uid=str(uuid.uuid4());key=secrets.token_urlsafe(32);people.append(uid);keys.append(key)
        db.execute('INSERT INTO users(id,household_id,display_name,role) VALUES(?,?,?,?)',(uid,household,'Tester '+str(i+1),'owner' if i==0 else 'member'))
        db.execute("INSERT INTO login_keys VALUES(?,?,?,datetime('now'),NULL)",(str(uuid.uuid4()),uid,hashlib.sha256(key.encode()).hexdigest()))
    catalog=[]
    for i,(category,state,diet,tried) in enumerate([('fast','active','eligible',1),('casual','active','eligible',1),('friday','experimental','eligible',0),('cake','active','eligible',1),('date','excluded','eligible',1),('fast','active','blocked',0)]):
        rid=str(uuid.uuid4());catalog.append(rid)
        db.execute('INSERT INTO restaurants(id,household_id,name,category,state,dietary_status,initial_tried,price_low_cents,price_high_cents) VALUES(?,?,?,?,?,?,?,?,?)',(rid,household,'Synthetic '+category+' '+str(i),category,state,diet,tried,1000,1500+i*500))
    other_household=str(uuid.uuid4());other_user=str(uuid.uuid4());other_place=str(uuid.uuid4());other_key=secrets.token_urlsafe(32)
    db.execute('INSERT INTO households(id,name) VALUES(?,?)',(other_household,'Other synthetic household'))
    db.execute('INSERT INTO users(id,household_id,display_name,role) VALUES(?,?,?,?)',(other_user,other_household,'Other tester','owner'))
    db.execute("INSERT INTO login_keys VALUES(?,?,?,datetime('now'),NULL)",(str(uuid.uuid4()),other_user,hashlib.sha256(other_key.encode()).hexdigest()))
    db.execute("INSERT INTO restaurants(id,household_id,name,category,state,dietary_status) VALUES(?,?,'Other synthetic place','fast','active','eligible')",(other_place,other_household))
    db.close()
    return {'db':str(path),'keys':keys,'people':people,'restaurants':catalog,'other_key':other_key,'other_place':other_place,'household':household}

if __name__=='__main__':
    directory=Path(sys.argv[1]);data=setup(directory)
    (directory/'fixture.json').write_text(json.dumps(data),encoding='utf-8')


