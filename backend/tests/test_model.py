import unittest
from dataclasses import replace
from random import Random
from model import *

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.a=Place('a','fast',frozenset({'mexican'}),1500,Posterior.prior(.9),Posterior.prior(.7),tried=True)
        self.b=Place('b','fast',frozenset({'mediterranean'}),1400,Posterior.prior(.7),Posterior.prior(.9),tried=True)
        self.c=Place('c','casual',frozenset({'chinese'}),1800,Posterior.prior(.8),Posterior.prior(.8))
        self.d=Place('d','special',frozenset({'korean'}),5000,Posterior.prior(.9),Posterior.prior(.9),tried=True)
        self.e=Place('e','cake',frozenset({'dessert'}),1000,Posterior.prior(.9),Posterior.prior(.9),tried=True)
    def test_posterior(self):
        p=Posterior.prior(.5); self.assertAlmostEqual(p.mean,.5); self.assertGreater(p.observe(5).mean,p.mean); self.assertLess(p.observe(1).mean,p.mean)
        self.assertLess(p.observe(3).variance,p.variance)
    def test_mass(self):
        p,_,_=distribution([self.a,self.b,self.c,self.d,self.e],Context(0)); self.assertAlmostEqual(sum(p.values()),1); self.assertAlmostEqual(p['c'],.25); self.assertNotIn('d',p); self.assertNotIn('e',p)
    def test_cake(self):
        p,_,_=distribution([self.a,self.e],Context(0,mode='cake')); self.assertEqual(p,{'e':1.})
    def test_special_permission(self):
        p,_,_=distribution([self.d],Context(5,mode='special',budget_cents=5000)); self.assertEqual(p,{'d':1.})
    def test_hard_filters(self):
        a=replace(self.a,opening='closed'); b=replace(self.b,dietary_ok=False)
        p,_,why=distribution([a,b,self.c],Context(0,budget_cents=1500)); self.assertEqual(p,{}); self.assertEqual(why,{'a':'hours','b':'dietary','c':'budget'})
    def test_veto(self):
        p,_,_=distribution([self.a,self.b],Context(0,vetoes=frozenset({'a'}))); self.assertEqual(p,{'b':1.})
    def test_fatigue(self):
        p,_,_=distribution([replace(self.a,last_days=0),self.b],Context(0)); self.assertLess(p['a'],p['b'])
    def test_fairness(self):
        d=update_deficit(0,1,5); self.assertGreater(d,0); self.assertGreater(fairness_weight(d),.5)
        p,_,_=distribution([self.a,self.b],Context(0,fairness_deficit=1)); self.assertGreater(p['a'],p['b'])
    def test_weekday(self):
        f=replace(self.b,category='friday'); p0,_,_=distribution([self.a,f],Context(0)); p5,_,_=distribution([self.a,f],Context(5)); self.assertGreater(p5['b'],p0['b'])
    def test_group_empty(self):
        p,_,_=distribution([self.c],Context(0,exploration=0)); self.assertAlmostEqual(p['c'],1)
    def test_unknown(self):
        p,_,_=distribution([self.a],Context(0,allow_unknown_hours=False)); self.assertEqual(p,{})
        p,_,_=distribution([replace(self.a,price_cents=None)],Context(0,budget_cents=2000)); self.assertEqual(p,{})
    def test_sampling(self):
        rng=Random(42); n=sum(sample({'a':.7,'b':.3},rng)=='a' for _ in range(10000)); self.assertTrue(6800<n<7200)
    def test_category_count(self):
        f=replace(self.a,id='f',category='friday'); p,_,_=distribution([self.a,f],Context(4)); p2,_,_=distribution([self.a,self.b,f],Context(4)); self.assertAlmostEqual(p['f'],p2['f'])
    def test_no_candidates(self): self.assertIsNone(sample({}))
    def test_zero_exploration(self):
        p,_,_=distribution([self.a,self.c],Context(0,exploration=0)); self.assertEqual(p['c'],0); self.assertEqual(sample(p,Random(1)),'a')
if __name__=='__main__': unittest.main(verbosity=2)
