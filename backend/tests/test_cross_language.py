"""Deterministic synthetic golden vectors from canonical Python to TypeScript."""
import dataclasses,json,random,shutil,subprocess,unittest
from pathlib import Path
from model import Posterior,Place,Context,distribution,sample,update_deficit

def plain(value):
    if isinstance(value,(set,frozenset,tuple)):return list(value)
    raise TypeError(type(value).__name__)

class Fixed:
    def __init__(self,x):self.x=x
    def random(self):return self.x

class CrossLanguageTests(unittest.TestCase):
    def assertClose(self,a,b,path='root'):
        if isinstance(a,dict):
            self.assertEqual(set(a),set(b),path)
            for k in a:self.assertClose(a[k],b[k],path+'.'+str(k))
        elif isinstance(a,(list,tuple)):
            self.assertEqual(len(a),len(b),path)
            for i,(x,y) in enumerate(zip(a,b)):self.assertClose(x,y,path+'.'+str(i))
        elif isinstance(a,float):self.assertAlmostEqual(a,b,delta=2e-12*max(1,abs(a)),msg=path)
        else:self.assertEqual(a,b,path)

    def test_python_golden_vectors(self):
        node=shutil.which('node') or ('C:/Program Files/nodejs/node.exe' if Path('C:/Program Files/nodejs/node.exe').exists() else None)
        self.assertIsNotNone(node,'Node 22+ is required for cross-language release checks')
        rng=random.Random(20261209);vectors=[];expected=[]
        for case in range(84):
            c=Context(weekday=case%7,mode=['auto','everyday','friday','date','special','cake'][case%6],budget_cents=None if case%3 else 2200,exploration=[0,.25,1][case%3],allow_special=bool(case%2),allow_unknown_hours=bool(case%4),allow_unknown_price=bool(case%3),vetoes=frozenset(['p3']) if case%2 else frozenset(),day_counts=tuple(rng.randrange(20) for _ in range(5)),fairness_deficit=rng.uniform(-2,2),max_travel_minutes=25 if case%5==0 else None)
            places=[]
            for i in range(18 if case else 0):
                places.append(Place('p'+str(i),['fast','casual','friday','date','special','cake'][i%6],frozenset(['c'+str(i%3)]),None if i%4==0 else rng.randrange(500,4000),Posterior.prior(rng.random()).observe(1+i%5),Posterior.prior(rng.random(),2+i),tried=i%3==0,active=i%11!=0,dietary_ok=i%13!=0,opening=['open','unknown','closed'][i%3],last_days=None if i%3 else i/2,fatigue_tau=2+i,cuisine_days={'c'+str(i%3):i/3},acceptance=rng.random(),travel_minutes=None if i%5==0 else i*2))
            priors=[[0,2,[1,5]],[.5,4,[2,3,4]],[1,8,[]],[.731,3,[5,5,1]]];draws=[0,.1,.499,.9,.999999];pairs=[[rng.randrange(1,6),rng.randrange(1,6)] for _ in range(120)]
            result=distribution(places,c);post=[];deficit=0
            for mean,strength,stars in priors:
                p=Posterior.prior(mean,strength)
                for n in stars:p=p.observe(n)
                post.append({'alpha':p.alpha,'mean':p.mean,'variance':p.variance})
            for a,b in pairs:deficit=update_deficit(deficit,a,b)
            expected.append({'distribution':result,'samples':[sample(result[0],Fixed(x)) for x in draws],'priors':post,'deficit':deficit})
            vectors.append({'places':[dataclasses.asdict(p) for p in places],'context':dataclasses.asdict(c),'draws':draws,'priors':priors,'pairs':pairs})
        runner=Path(__file__).resolve().parents[2]/'worker-ts/golden-runner.mjs'
        completed=subprocess.run([node,'--experimental-strip-types',str(runner)],input=json.dumps(vectors,default=plain),capture_output=True,text=True,check=True)
        actual=json.loads(completed.stdout)
        self.assertClose(expected,actual)
