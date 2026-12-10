/* Device-local private data. This is never a substitute for server authorization. */
const BooFoodOffline=(()=>{
  const name='boofood-offline-v1';
  async function database(){return new Promise((resolve,reject)=>{
    const r=indexedDB.open(name,2);
    r.onupgradeneeded=()=>{for(const s of ['queue','state'])if(!r.result.objectStoreNames.contains(s))r.result.createObjectStore(s,{keyPath:s==='queue'?'op_id':'key'})};
    r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);r.onblocked=()=>reject(Error('Close older BooFood tabs to enable offline storage'));
  })}
  async function transaction(store,mode,action){const db=await database();return new Promise((resolve,reject)=>{
    const tx=db.transaction(store,mode);let request;
    try{request=action(tx.objectStore(store))}catch(e){db.close();reject(e);return}
    tx.oncomplete=()=>{db.close();resolve(request?.result)};
    tx.onabort=tx.onerror=()=>{db.close();reject(tx.error||Error('Local storage write failed'))};
  })}
  const scope=user=>user.household_id+':'+user.id;
  const stateGet=async key=>(await transaction('state','readonly',s=>s.get(key)))?.value;
  const statePut=(key,value)=>transaction('state','readwrite',s=>s.put({key,value}));
  const stateDelete=key=>transaction('state','readwrite',s=>s.delete(key));
  const identity=user=>({id:user.id,household_id:user.household_id,name:user.name,role:user.role});
  async function snapshot(user,data){const key=scope(user);await statePut('snapshot:'+key,{me:identity(user),...data});await statePut('active',key)}
  async function cached(){const key=await stateGet('active');return key?stateGet('snapshot:'+key):null}
  async function clear(user){await stateDelete('active');if(user){await stateDelete('snapshot:'+scope(user));await stateDelete('draft:'+scope(user))}}
  return {scope,snapshot,cached,clear,
    draft:(user,value)=>value===undefined?stateGet('draft:'+scope(user)):statePut('draft:'+scope(user),value),
    put:(user,data)=>transaction('queue','readwrite',s=>s.put({op_id:data.op_id,actor:user.id,household:user.household_id,data})),
    list:()=>transaction('queue','readonly',s=>s.getAll()),
    remove:id=>transaction('queue','readwrite',s=>s.delete(id))};
})();
