"""Minimal production-account benchmark, synthetic constants only."""
import hashlib
import hmac
from workers import WorkerEntrypoint,Response
from js import crypto
from urllib.parse import urlsplit
import json

isolate=None
invocations=0

class Default(WorkerEntrypoint):
    async def fetch(self,request):
        global isolate,invocations
        if isolate is None:isolate=str(crypto.randomUUID())
        cold=invocations==0;invocations+=1
        path=urlsplit(request.url).path
        result={'runtime':'python-benchmark','isolate':isolate,'cold':cold,'invocation':invocations}
        if path in {'/d1','/auth-equivalent'}:
            for i in range(7):
                await self.env.DB.prepare('SELECT ? AS ready').bind(i).first()
            result['queries']=7
        if path in {'/crypto','/auth-equivalent'}:
            nonce=str(crypto.randomUUID())+str(crypto.randomUUID())
            digest=hashlib.sha256(('synthetic:'+nonce).encode()).hexdigest()
            for text in ['salt:synthetic','stored:synthetic','server:synthetic']:
                hmac.digest(b'synthetic-fixed-key',text.encode(),'sha256')
            hmac.digest(digest.encode(),('n=synthetic,r='+nonce).encode(),'sha256')
            result['crypto']=True
        if path not in {'/','/d1','/crypto','/auth-equivalent'}:return Response('Not found',status=404)
        return Response(json.dumps(result),headers={'Content-Type':'application/json','Cache-Control':'no-store','Access-Control-Allow-Origin':'*','Access-Control-Expose-Headers':'cf-ray'})
