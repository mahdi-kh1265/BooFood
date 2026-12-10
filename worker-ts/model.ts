// Port of backend/model.py. Python remains the mathematical authority.
export const CATS=['fast','casual','friday','date','special'];
const DAYS=[[.60,.34,.05,.01,0],[.55,.35,.08,.02,0],[.40,.45,.10,.05,0],[.25,.45,.20,.10,0],[.10,.25,.40,.23,.02],[.10,.20,.28,.38,.04],[.35,.48,.12,.05,0]];
const MODES={everyday:[.60,.40,0,0,0],friday:[0,.15,.60,.25,0],date:[0,.05,.15,.80,0],special:[0,0,0,.20,.80],cake:[0,0,0,0,0]};
const VALUES=[0,.25,.50,.75,1];
const sum=xs=>xs.reduce((a,b)=>a+b,0);
function check(ok,message){if(!ok)throw Error(message)}
export class Posterior{
  constructor(alpha){check(alpha.length===5&&alpha.every(x=>Number.isFinite(x)&&x>0),'five finite positive Dirichlet parameters required');this.alpha=[...alpha]}
  static prior(mean,strength=4){check(mean>=0&&mean<=1&&strength>0&&Number.isFinite(strength),'invalid prior');const x=4*mean,lo=Math.floor(x),hi=Math.min(4,lo+1),t=x-lo,q=Array(5).fill(.02);q[lo]+=.9*(1-t);q[hi]+=.9*t;return new Posterior(q.map(v=>strength*v))}
  observe(stars,weight=1){check(Number.isInteger(stars)&&stars>=1&&stars<=5&&Number.isFinite(weight)&&weight>0,'invalid rating');const a=[...this.alpha];a[stars-1]+=weight;return new Posterior(a)}
  get mean(){return sum(this.alpha.map((a,i)=>a*VALUES[i]))/sum(this.alpha)}
  get variance(){const A=sum(this.alpha),m=this.mean;return Math.max(0,(sum(this.alpha.map((a,i)=>a*VALUES[i]**2))/A-m*m)/(A+1))}
}
export function dayDistribution(c){check(Number.isInteger(c.weekday)&&c.weekday>=0&&c.weekday<7,'weekday');if(c.mode==='cake')return {cake:1};let raw;if(c.mode==='auto'){const counts=c.day_counts;check(counts.length===5&&counts.every(x=>x>=0),'day counts');raw=DAYS[c.weekday].map((p,i)=>12*(.995*p+.001)+counts[i])}else{check(Object.hasOwn(MODES,c.mode),'mode');raw=[...MODES[c.mode]]}if(!c.allow_special&&c.mode!=='special')raw[4]=0;const total=sum(raw);return Object.fromEntries(CATS.map((k,i)=>[k,raw[i]/total]))}
export function fatigue(days,tau,floor){if(days===null||days===undefined)return 1;check(Number.isFinite(days)&&days>=0&&tau>0,'fatigue input');return floor+(1-floor)*(1-Math.exp(-days/tau))}
export const fairnessWeight=d=>Math.max(.35,Math.min(.65,.5+.30*d));
export const jointUtility=(a,b,w,penalty=.15)=>w*a+(1-w)*b-penalty*Math.abs(a-b);
export function updateDeficit(old,a,b,decay=.90){check([a,b].every(x=>Number.isInteger(x)&&x>=1&&x<=5),'paired ratings');return decay*old+(1-decay)*(b-a)/4}
export function context(input){return {mode:'auto',budget_cents:null,exploration:.25,allow_special:false,allow_unknown_hours:true,allow_unknown_price:false,vetoes:[],day_counts:[0,0,0,0,0],fairness_deficit:0,max_travel_minutes:null,beta:4,...input}}
export function distribution(input,options){const c=context(options);check(c.exploration>=0&&c.exploration<=1&&Number.isFinite(c.beta)&&c.beta>=0,'context');check(new Set(input.map(p=>p.id)).size===input.length,'duplicate place id');const prior=dayDistribution(c),w=fairnessWeight(c.fairness_deficit),groups=[new Map(),new Map()],details={},excluded={};
  for(const source of input){const p={tried:false,active:true,dietary_ok:true,opening:'unknown',last_days:null,fatigue_tau:3,cuisine_days:{},acceptance:.5,travel_minutes:null,...source};let reason=null;
    if(!p.active)reason='inactive';else if(!p.dietary_ok)reason='dietary';else if(c.vetoes.includes(p.id))reason='veto';else if(!(prior[p.category]>0))reason='occasion';else if(p.opening==='closed'||p.opening==='unknown'&&!c.allow_unknown_hours)reason='hours';else if(c.budget_cents!==null&&(p.price_cents===null&&!c.allow_unknown_price||p.price_cents!==null&&p.price_cents>c.budget_cents))reason='budget';else if(c.max_travel_minutes!==null&&(p.travel_minutes===null||p.travel_minutes>c.max_travel_minutes))reason='travel_limit';
    if(reason){excluded[p.id]=reason;continue}
    const a=p.p1 instanceof Posterior?p.p1:new Posterior(p.p1.alpha),b=p.p2 instanceof Posterior?p.p2:new Posterior(p.p2.alpha);
    const utility=jointUtility(a.mean,b.mean,w),uncertainty=Math.sqrt((w+.15)**2*a.variance+(1-w+.15)**2*b.variance),rf=fatigue(p.last_days,p.fatigue_tau,.15),cf=Math.min(1,...p.cuisines.map(k=>fatigue(Object.hasOwn(p.cuisine_days,k)?p.cuisine_days[k]:null,2,.55))),tr=p.travel_minutes===null?1:Math.exp(-Math.max(0,p.travel_minutes-5)/(c.weekday<4?14:25)),af=.65+.70*Math.max(0,Math.min(1,p.acceptance)),novelty=p.tried?0:Math.min(.15,.6*uncertainty),weight=Math.exp(c.beta*(utility+novelty))*rf*cf*tr*af;
    const group=groups[p.tried?0:1];if(!group.has(p.category))group.set(p.category,[]);group.get(p.category).push([p.id,weight]);details[p.id]={utility,uncertainty,restaurant_fatigue:rf,cuisine_fatigue:cf,travel_factor:tr,acceptance_factor:af,unknown_hours:p.opening==='unknown',unknown_price:p.price_cents===null,weight};
  }
  if(!groups.some(g=>g.size))return [{},details,excluded];
  const q=groups[0].size&&groups[1].size?c.exploration:Number(groups[1].size>0),probs={};
  for(const [index,cats] of groups.entries()){const mass=index?q:1-q,ctotal=sum([...cats.keys()].map(k=>prior[k]));for(const [category,items] of cats){const total=sum(items.map(x=>x[1]));for(const [id,v] of items)probs[id]=mass*(prior[category]/ctotal)*(v/total)}}
  return [probs,details,excluded];
}
export function sample(probs,random){const total=sum(Object.values(probs));if(!(total>0))return null;let x=random*total,last=null;for(const [id,p] of Object.entries(probs)){if(p<=0)continue;last=id;x-=p;if(x<0)return id}return last}
