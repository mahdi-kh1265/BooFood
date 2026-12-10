import {ApiError,Database,body,reply,receipt} from './common.ts';
import {authentication,authenticate} from './authentication.ts';
import {catalog} from './catalog.ts';
import {journal} from './journal.ts';
import {decisions} from './decisions.ts';
export default {async fetch(request,env){
  const url=new URL(request.url),path=url.pathname,method=request.method;
  if(!path.startsWith('/api/'))return env.ASSETS.fetch(request);
  const db=new Database(env.DB);
  try{
    if(path==='/api/v1/health'){await db.first('SELECT 1 AS ready');return reply({ok:true,runtime:'typescript-worker',model_version:'v1.1-worker'})}
    if(!['GET','HEAD'].includes(method)&&request.headers.get('Origin')!==url.origin)throw new ApiError('Origin required',403);
    const login=await authentication(request,db,path);if(login)return login;
    const {user,csrf}=await authenticate(request,db),hid=user.household_id,actor=user.user_id;user._mutation_path=method+':'+path;
    let data=null;
    if(['POST','PUT','PATCH','DELETE'].includes(method)&&path!=='/api/v1/auth/logout'&&!path.startsWith('/api/v1/sessions/')){
      data=await body(request,path.startsWith('/api/v1/import/')||path.startsWith('/api/v1/catalog/')?1000000:65536);
      if(data.op_id){const old=await receipt(db,user,data);if(old)return reply(old);user._checkedOp=data.op_id}
    }
    if(path==='/api/v1/me'&&method==='GET')return reply({id:actor,household_id:hid,name:user.display_name,role:user.role,revision:user.revision,csrf});
    if(path==='/api/v1/auth/logout'&&method==='POST'){
      await db.run("UPDATE sessions SET revoked_at=datetime('now') WHERE id_hash=?",[user.id_hash]);return reply({ok:true},200,'__Host-boofood=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0');
    }
    if(path==='/api/v1/sessions'&&method==='GET')return reply({sessions:await db.all('SELECT id_hash id,created_at,expires_at FROM sessions WHERE user_id=? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT 50',[actor])});
    const parts=path.split('/');if(parts.length===5&&parts[3]==='sessions'&&method==='DELETE'){
      await db.run("UPDATE sessions SET revoked_at=datetime('now') WHERE id_hash=? AND user_id=?",[parts[4],actor]);return reply({ok:true});
    }
    for(const handler of [catalog,journal,decisions]){const response=await handler(db,user,path,method,data);if(response)return response}
    throw new ApiError('Endpoint not implemented',404);
  }catch(error){
    if(error instanceof ApiError)return reply({error:{code:'request_error',message:error.message}},error.status);
    if(error instanceof TypeError||error instanceof SyntaxError)return reply({error:{code:'validation',message:'Invalid input'}},400);
    // Never log request bodies, credentials, cookies, SQL arguments or user data.
    console.error('Worker failure type:',error?.name||'Unknown');return reply({error:{code:'unavailable',message:'Service temporarily unavailable'}},503);
  }
}};
