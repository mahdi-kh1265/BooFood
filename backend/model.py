"""BooFood v1 mathematical reference, standard-library only; not a web server.
All prices integer cents per diner. Day indices Monday=0. Scores in [0,1].
"""
from dataclasses import dataclass, field
from math import exp, sqrt, isfinite
from random import Random
from typing import Mapping

CATS = ('fast', 'casual', 'friday', 'date', 'special')
DAY_PRIORS = (
    (.60,.34,.05,.01,0), (.55,.35,.08,.02,0), (.40,.45,.10,.05,0),
    (.25,.45,.20,.10,0), (.10,.25,.40,.23,.02), (.10,.20,.28,.38,.04),
    (.35,.48,.12,.05,0),
)
MODES = {
    'everyday': (.60,.40,0,0,0), 'friday': (0,.15,.60,.25,0),
    'date': (0,.05,.15,.80,0), 'special': (0,0,0,.20,.80),
    'cake': (0,0,0,0,0),
}
RATING_VALUES = (0,.25,.50,.75,1.)

@dataclass(frozen=True)
class Posterior:
    alpha: tuple[float, ...]
    def __post_init__(self):
        if len(self.alpha)!=5 or any(not isfinite(a) or a<=0 for a in self.alpha):
            raise ValueError('five finite positive Dirichlet parameters required')
    @classmethod
    def prior(cls, mean: float, strength: float = 4.0):
        if not 0<=mean<=1 or strength<=0 or not isfinite(strength):
            raise ValueError('invalid prior')
        # 10% uniform base ensures every rating has positive mass.
        # Remaining 90% split between neighboring stars. Prior mean is
        # .05 + .90*mean; mean is a subjective target, not an observation.
        x=4*mean; lo=int(x); hi=min(4,lo+1); t=x-lo
        q=[.02]*5; q[lo]+=.90*(1-t); q[hi]+=.90*t
        return cls(tuple(strength*v for v in q))
    def observe(self, stars: int, weight: float=1.0):
        if stars not in (1,2,3,4,5) or not isfinite(weight) or weight<=0: raise ValueError('invalid rating')
        a=list(self.alpha); a[stars-1]+=weight; return Posterior(tuple(a))
    @property
    def mean(self):
        return sum(a*v for a,v in zip(self.alpha,RATING_VALUES))/sum(self.alpha)
    @property
    def variance(self):
        A=sum(self.alpha); m=self.mean
        return max(0., (sum(a*v*v for a,v in zip(self.alpha,RATING_VALUES))/A-m*m)/(A+1))

@dataclass(frozen=True)
class Place:
    id: str
    category: str
    cuisines: frozenset[str]
    price_cents: int | None # conservative manually estimated ceiling per diner
    p1: Posterior
    p2: Posterior
    tried: bool = False
    active: bool = True
    dietary_ok: bool = True # eligible with safe menu choices; not certification
    opening: str = 'unknown' # open, closed, unknown, computed outside core
    last_days: float | None = None
    fatigue_tau: float = 3.
    cuisine_days: Mapping[str,float] = field(default_factory=dict)
    acceptance: float = .5 # Beta posterior mean; context-specific, neutral default
    travel_minutes: float | None = None

@dataclass(frozen=True)
class Context:
    weekday: int
    mode: str='auto'
    budget_cents: int | None=None
    exploration: float=.25
    allow_special: bool=False
    allow_unknown_hours: bool=True
    allow_unknown_price: bool=False
    vetoes: frozenset[str]=frozenset()
    day_counts: tuple[int,...]=(0,0,0,0,0)
    fairness_deficit: float=0. # positive -> person 1 has been less satisfied
    max_travel_minutes: float | None=None
    beta: float=4.


def day_distribution(ctx: Context):
    if ctx.weekday not in range(7): raise ValueError('weekday')
    if ctx.mode=='cake': return {'cake':1.}
    if ctx.mode=='auto':
        # Dirichlet mean with prior concentration 12; small positive floor
        # for all categories, special permission still enforced separately.
        base=DAY_PRIORS[ctx.weekday]; n=ctx.day_counts
        if len(n)!=5 or any(x<0 for x in n): raise ValueError('day counts')
        raw=[12*(.995*p+.001)+count for p,count in zip(base,n)]
    elif ctx.mode in MODES: raw=list(MODES[ctx.mode])
    else: raise ValueError('mode')
    if not ctx.allow_special and ctx.mode!='special': raw[-1]=0.
    s=sum(raw)
    return dict(zip(CATS,(v/s for v in raw)))


def fatigue(days, tau, floor):
    if days is None: return 1.
    if not isfinite(days) or days<0 or tau<=0: raise ValueError('fatigue input')
    return floor+(1-floor)*(1-exp(-days/tau))


def fairness_weight(deficit):
    return max(.35,min(.65,.5+.30*deficit))


def joint_utility(a,b,w,penalty=.15):
    return w*a+(1-w)*b-penalty*abs(a-b)


def update_deficit(old, rating1, rating2, decay=.90):
    if rating1 not in (1,2,3,4,5) or rating2 not in (1,2,3,4,5): raise ValueError('paired ratings')
    return decay*old+(1-decay)*(rating2-rating1)/4


def distribution(places: list[Place], ctx: Context):
    """Return normalized probabilities and audit details. Group -> category -> place.
    No automatic relaxation of hard constraints; no silent special-occasion fallback.
    """
    if not 0<=ctx.exploration<=1 or not isfinite(ctx.beta) or ctx.beta<0: raise ValueError('context')
    if len({p.id for p in places})!=len(places): raise ValueError('duplicate place id')
    prior=day_distribution(ctx); w=fairness_weight(ctx.fairness_deficit)
    groups={False:{}, True:{}}; details={}; excluded={}
    for p in places:
        reason=None
        if not p.active: reason='inactive'
        elif not p.dietary_ok: reason='dietary'
        elif p.id in ctx.vetoes: reason='veto'
        elif prior.get(p.category,0)<=0: reason='occasion'
        elif p.opening=='closed' or (p.opening=='unknown' and not ctx.allow_unknown_hours): reason='hours'
        elif ctx.budget_cents is not None and (p.price_cents is None and not ctx.allow_unknown_price or p.price_cents is not None and p.price_cents>ctx.budget_cents): reason='budget'
        elif ctx.max_travel_minutes is not None and (p.travel_minutes is None or p.travel_minutes>ctx.max_travel_minutes): reason='travel_limit'
        if reason: excluded[p.id]=reason; continue
        u=joint_utility(p.p1.mean,p.p2.mean,w)
        uncertainty=sqrt((w+.15)**2*p.p1.variance+(1-w+.15)**2*p.p2.variance)
        rf=fatigue(p.last_days,p.fatigue_tau,.15)
        cf=min((fatigue(p.cuisine_days.get(k),2.,.55) for k in p.cuisines),default=1.)
        # Missing travel neutral; manual origin-specific values outside core.
        tr=1. if p.travel_minutes is None else exp(-max(0.,p.travel_minutes-5)/(14 if ctx.weekday<4 else 25))
        af=.65+.70*max(0.,min(1.,p.acceptance))
        novelty_bonus=min(.15,.6*uncertainty) if not p.tried else 0.
        score=ctx.beta*(u+novelty_bonus)
        weight=exp(score)*rf*cf*tr*af
        groups[not p.tried].setdefault(p.category,[]).append((p.id,weight))
        details[p.id]={'utility':u,'uncertainty':uncertainty,'restaurant_fatigue':rf,'cuisine_fatigue':cf,'travel_factor':tr,'acceptance_factor':af,'unknown_hours':p.opening=='unknown','unknown_price':p.price_cents is None,'weight':weight}
    if not any(groups.values()): return {},details,excluded
    q=ctx.exploration if groups[True] and groups[False] else float(bool(groups[True]))
    probs={}
    for fresh,cats in groups.items():
        mass=q if fresh else 1-q
        ctotal=sum(prior[c] for c in cats)
        for c,items in cats.items():
            subtotal=sum(v for _,v in items)
            for id,v in items: probs[id]=mass*(prior[c]/ctotal)*(v/subtotal)
    return probs,details,excluded


def sample(probs: dict[str,float], rng: Random | None=None):
    if not probs or sum(probs.values())<=0: return None
    rng=rng or Random(); x=rng.random()*sum(probs.values())
    last=None
    for id,p in probs.items():
        if p<=0: continue
        last=id; x-=p
        if x<0: return id
    return last
