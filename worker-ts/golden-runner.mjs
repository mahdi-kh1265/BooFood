import {distribution,Posterior,sample,updateDeficit} from './model.ts';
let input='';for await(const chunk of process.stdin)input+=chunk;
const vectors=JSON.parse(input);
console.log(JSON.stringify(vectors.map(v=>{const result=distribution(v.places,v.context);return {distribution:result,samples:v.draws.map(x=>sample(result[0],x)),priors:v.priors.map(([m,s,stars])=>{let p=Posterior.prior(m,s);for(const n of stars)p=p.observe(n);return {alpha:p.alpha,mean:p.mean,variance:p.variance}}),deficit:v.pairs.reduce((old,[a,b])=>updateDeficit(old,a,b),0)}})));
