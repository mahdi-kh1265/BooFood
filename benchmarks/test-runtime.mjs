import assert from 'node:assert/strict';
import vm from 'node:vm';
import worker from './runtime.ts';
import {runner} from './runner.ts';
new vm.Script(runner.match(/<script>([\s\S]*)<\/script>/)[1]);
let queries=0;
const env={DB:{prepare(sql){assert.equal(sql,'SELECT ? AS ready');return {bind(i){assert.equal(i,queries%7);return {async first(){queries++;return {ready:i}}}}}}}};
for(const path of ['/','/crypto','/d1','/auth-equivalent']){
  const response=await worker.fetch(new Request('https://example.com'+path),env);
  assert.equal(response.status,200);const value=await response.json();
  assert.equal(value.runtime,'typescript-benchmark');assert.equal(value.cold,path==='/');
  assert.equal(response.headers.get('cache-control'),'no-store');
  assert.equal(value.crypto===true,path==='/crypto'||path==='/auth-equivalent');
}
assert.equal(queries,14);
env.DB.prepare=sql=>{assert.equal(sql,'SELECT ? AS ready');return {bind:i=>({i})}};
env.DB.batch=async statements=>{assert.deepEqual(statements.map(x=>x.i),[0,1,2,3,4,5,6]);return statements.map(()=>({results:[{ready:1}]}))};
for(const path of ['/d1-batch','/auth-batch']){
  const response=await worker.fetch(new Request('https://example.com'+path),env);
  assert.equal(response.status,200);const value=await response.json();
  assert.equal(value.queries,7);assert.equal(value.crypto===true,path==='/auth-batch');
}
assert.equal((await worker.fetch(new Request('https://example.com/unknown'),env)).status,404);
const page=await worker.fetch(new Request('https://example.com/runner'),env);
assert.match(page.headers.get('content-type'),/text\/html/);
assert.match(await page.text(),/credentials:'omit'/);
console.log('Synthetic benchmark workloads and runner script: PASS');
