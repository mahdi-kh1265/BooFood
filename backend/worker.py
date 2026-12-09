"""Cloudflare Python entry point. Private routes fail closed until implemented."""
import hashlib
import json
from urllib.parse import urlsplit
from workers import WorkerEntrypoint, Response
from js import crypto
from d1 import D1

HEADERS={
    'Content-Type':'application/json; charset=utf-8',
    'Cache-Control':'no-store',
    'X-Content-Type-Options':'nosniff',
    'Referrer-Policy':'no-referrer',
    'Content-Security-Policy':"default-src 'self'; object-src 'none'; frame-ancestors 'none'",
    'Strict-Transport-Security':'max-age=31536000',
}

def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def reply(value,status=200,cookie=None):
    headers=dict(HEADERS)
    if cookie:headers['Set-Cookie']=cookie
    return Response(json.dumps(value,allow_nan=False),status=status,headers=headers)

class Default(WorkerEntrypoint):
    async def fetch(self,request):
        url=urlsplit(request.url)
        if not url.path.startswith('/api/'):
            return await self.env.ASSETS.fetch(request)
        db=D1(self.env.DB)
        try:
            if url.path=='/api/v1/health':
                await db.first('SELECT 1 AS ready')
                return reply({'ok':True,'runtime':'python-worker','stage':'infrastructure-only'})
            # Never serve household metadata or create insecure sessions from an incomplete runtime.
            return reply({'error':{'code':'unavailable','message':'Production authentication is not enabled yet'}},503)
        except Exception:
            return reply({'error':{'code':'unavailable','message':'Service temporarily unavailable'}},503)

