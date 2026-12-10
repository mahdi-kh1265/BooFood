'use strict';
// A bounded commissioning sampler for the actual deployed API. It has no
// arbitrary-URL input, credential capture, journal writes or payload export.
const rows=[],status=document.querySelector('#status'),run=document.querySelector('#run'),download=document.querySelector('#download');
const previewOnly=new URLSearchParams(location.search).has('preview');
const endpoints=previewOnly?['/recommendations/preview']:['/me','/restaurants','/visits','/decisions','/stats','/recommendations/preview'];
let runtime='unknown',csrf=null,detailId=null;
function summarize(){
  document.querySelector('#results').replaceChildren();
  for(const endpoint of [...endpoints,...(detailId?['/restaurants/:id/details']:[])]){
    const group=rows.filter(r=>r.endpoint===endpoint),times=group.filter(r=>r.ok).map(r=>r.latency_ms).sort((a,b)=>a-b);
    const tr=document.createElement('tr');
    for(const value of [endpoint,group.length,times.length?times[Math.ceil(times.length*.95)-1].toFixed(1)+'ms':'â€”',group.filter(r=>!r.ok).length]){
      const td=document.createElement('td');td.textContent=String(value);tr.append(td);
    }
    document.querySelector('#results').append(tr);
  }
}
run.onclick=async()=>{
  run.disabled=true;download.disabled=true;rows.length=0;status.textContent='Checking the existing sessionâ€¦';
  try{
    const health=await fetch('/api/v1/health',{cache:'no-store',credentials:'same-origin'});runtime=(await health.json()).runtime||'unknown-local';
    const current=await fetch('/api/v1/me',{cache:'no-store',credentials:'same-origin'});
    if(!current.ok)throw Error('Sign in to BooFood in this browser first.');
    const me=await current.json();csrf=me.csrf;
    const catalog=await fetch('/api/v1/restaurants',{cache:'no-store',credentials:'same-origin'});
    const places=await catalog.json();detailId=previewOnly?null:places.restaurants?.[0]?.id||null;
    const date=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Chicago',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
    const paths=[...endpoints,...(detailId?['/restaurants/:id/details']:[])],n=Math.max(1,Math.min(100,Number(document.querySelector('#samples').value)||100));
    for(let i=0;i<n;i++)for(const endpoint of paths){
      const start=performance.now(),preview=endpoint==='/recommendations/preview',path=endpoint.replace(':id',detailId);
      try{
        const response=await fetch('/api/v1'+path,{method:preview?'POST':'GET',cache:'no-store',credentials:'same-origin',headers:preview?{'Content-Type':'application/json','X-CSRF-Token':csrf}:{},...(preview?{body:JSON.stringify({local_date:date,local_time:'18:00',mode:'auto',exploration:.25,allow_unknown_hours:true})}:{})});
        await response.arrayBuffer(); // Complete timing includes reading the body; never retain it.
        rows.push({endpoint,sample:i+1,started_at:new Date().toISOString(),latency_ms:performance.now()-start,status:response.status,ok:response.ok,cf_ray:response.headers.get('cf-ray')});
        if(response.status===401)throw Error('Session expired; sign in and run the remaining checks again.');
      }catch(error){
        if(!rows.length||rows.at(-1).endpoint!==endpoint||rows.at(-1).sample!==i+1)rows.push({endpoint,sample:i+1,latency_ms:performance.now()-start,ok:false,error:'Network request failed'});
        if(error.message.startsWith('Session expired'))throw error;
      }
      summarize();status.textContent=rows.length+' / '+(n*paths.length)+' requests completed';
      await new Promise(resolve=>setTimeout(resolve,100));
    }
    status.textContent='Finished '+rows.length+' read-only requests; '+rows.filter(r=>!r.ok).length+' errors. CPU still requires Cloudflare logs.';
  }catch(error){status.textContent=error.message}
  finally{run.disabled=false;download.disabled=rows.length===0;csrf=null}
};
download.onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify({format:'boofood-commissioning-v1',runtime,rows},null,2)],{type:'application/json'})),link=document.createElement('a');
  link.href=url;link.download='BooFood-application-measurements.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),10000);
};

