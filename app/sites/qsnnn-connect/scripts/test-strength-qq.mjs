import assert from 'node:assert/strict';
import worker from '../worker/server.js';
class Bucket {
  data=new Map(); counter=0;
  async get(key){const item=this.data.get(key);return item?{etag:item.etag,json:async()=>JSON.parse(item.body)}:null;}
  async put(key,body,options={}){if(options.onlyIf&&this.data.get(key)?.etag!==options.onlyIf.etagMatches)return null;const etag=String(++this.counter);this.data.set(key,{body,etag});return{etag};}
  async list({prefix}){return{objects:[...this.data.keys()].filter(k=>k.startsWith(prefix)).sort().map(key=>({key}))};}
  async delete(key){this.data.delete(key);}
}
const env={BUCKET:new Bucket(),AGENT_TOKEN:'synthetic-agent',PUBLIC_KEY_JWK:'{}'};
const origin='https://connect.example',code='a'.repeat(32);
const digest=Buffer.from(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(code))).toString('hex');
async function call(path,value={},auth=false,override={}){
  const response=await worker.fetch(new Request(origin+path,{method:'POST',headers:{'Content-Type':'application/json',Origin:origin,...(auth?{Authorization:'Bearer '+env.AGENT_TOKEN}:{}),...override},body:JSON.stringify(value)}),env);
  return{status:response.status,value:await response.json(),cookie:response.headers.get('set-cookie')};
}
import {gzipSync} from 'node:zlib';
const login=await call('/api/strength/login',{qq:'12345678'});
assert.equal(login.status,200);
const {code:token,confirmation}=login.value;
const api=(path,data={})=>call('/api/strength/'+path,{code:token,...data});
assert.equal((await call('/api/strength/login',{qq:'x'})).status,400);
assert.equal((await api('session')).value.status,'awaiting_qq');
assert.equal((await api('start',{accountId:'cn1'})).status,400);
assert.equal((await call('/internal/strength-lookup',{confirmation})).status,401);
assert.equal((await call('/internal/roll-lookup',{confirmation},true)).status,400);
const item=(await call('/internal/strength-lookup',{confirmation},true)).value;
const hash=item.hash;
assert.equal(item.qq,'12345678');
assert.equal((await call('/internal/confirm',{hash,accounts:[]},true)).status,400);
const accounts=[{id:'cn1',label:'国服1',server:'ios',default:true},{id:'jp1',label:'日服1',server:'jp'}];
assert.equal((await call('/internal/confirm',{hash,scope:'roll',accounts},true)).status,400);
assert.equal((await call('/internal/confirm',{hash,scope:'strength',accounts},true)).status,200);
assert.equal((await call('/internal/strength-lookup',{confirmation},true)).status,400);
assert.equal((await call('/api/session',{code:token})).status,400);
assert.equal((await call('/api/friends/start',{code:token,accountId:'cn1'})).status,400);
assert.equal((await call('/api/account-action',{code:token,accountId:'cn1',action:'default'})).status,400);
assert.equal((await api('start',{accountId:'cn2'})).status,400);
assert.deepEqual((await api('session')).value.accounts,accounts);
for(const account of accounts){
 const opts={accountId:account.id};
 assert.equal((await api('start',opts)).status,200);
 assert.equal((await api('start',opts)).status,400);
 const job=(await call('/internal/next',{},true)).value;
 assert.equal(job.operation,'strength');assert.equal(job.accountId,account.id);
 const stats=gzipSync('{"cache":{}}').toString('base64');
 assert.equal((await call('/internal/finish',{hash,status:'complete',...opts,stats},true)).status,200);
 assert.equal((await api('result',{accountId:'cn2'})).status,400);
 assert.equal((await api('result',opts)).value.stats,stats);
 assert.ok(!env.BUCKET.data.get('tickets/'+hash).body.includes(stats));
}
const roll={accountId:'jp1',preset:'greyRoll'};
assert.equal((await api('result',roll)).status,400);
assert.equal((await api('start',{...roll,preset:'unsupported'})).status,400);
assert.equal((await api('start',roll)).status,400);
assert.equal((await call('/api/strength/login',{qq:'12345678',preset:'greyRoll'})).status,400);
const entry=await call('/api/roll/login',{qq:'12345678',resume:true});
assert.equal(entry.status,200);
assert.equal(entry.cookie,null);
const rollCode=entry.value.code;
const rollApi=(path,data={})=>call('/api/roll/'+path,{code:rollCode,...data});
const lookupRoll={confirmation:entry.value.confirmation};
assert.equal((await call('/internal/roll-lookup',lookupRoll)).status,401);
assert.equal((await call('/internal/strength-lookup',lookupRoll,true)).status,400);
const rollHash=(await call('/internal/roll-lookup',lookupRoll,true)).value.hash;
assert.equal((await rollApi('session')).value.status,'awaiting_qq');
assert.equal((await rollApi('start',roll)).status,400);
for(const action of ['session','start','result','close']){
 assert.equal((await rollApi(action,{code:token,accountId:'jp1'})).status,400);
 assert.equal((await api(action,{code:rollCode,accountId:'jp1'})).status,400);
}
assert.equal((await call('/internal/confirm',{hash:rollHash,scope:'strength',accounts},true)).status,400);
assert.equal((await call('/internal/confirm',{hash:rollHash,accounts},true)).status,400);
assert.equal((await call('/internal/confirm',{hash:rollHash,scope:'roll',accounts},true)).status,403);
assert.equal((await call('/internal/confirm',{hash:rollHash,scope:'roll',accounts,numberMatched:true},true)).status,200);
assert.equal((await call('/internal/roll-lookup',lookupRoll,true)).status,400);
assert.equal((await call('/api/session',{code:rollCode})).status,400);
assert.equal((await call('/api/friends/start',{code:rollCode,accountId:'cn1'})).status,400);
assert.equal((await rollApi('start',{accountId:'other'})).status,400);
assert.equal((await rollApi('start',{accountId:'jp1',preset:'other'})).status,400);
assert.equal((await rollApi('start',{accountId:'jp1'})).status,200);
assert.equal((await rollApi('session')).value.preset,'greyRoll');
const rollJob=(await call('/internal/next',{},true)).value;
assert.equal(rollJob.operation,'roll');
assert.equal(rollJob.preset,'greyRoll');
const rollStats=gzipSync('{"greyRoll":1,"players":[]}').toString('base64');
const finishRoll={hash:rollHash,status:'complete',accountId:roll.accountId,stats:rollStats};
assert.equal((await call('/internal/finish',finishRoll,true)).status,400);
assert.equal((await call('/internal/finish',{...finishRoll,...roll},true)).status,200);
assert.equal((await api('result',{code:rollCode,accountId:'jp1'})).status,400);
assert.equal((await rollApi('result',{...roll,accountId:'cn1'})).status,400);
assert.equal((await rollApi('result',{accountId:'jp1'})).value.stats,rollStats);
assert.equal((await rollApi('result',roll)).value.stats,rollStats);
assert.ok(!env.BUCKET.data.get('tickets/'+rollHash).body.includes(rollStats));
await rollApi('close');
assert.equal((await rollApi('result',roll)).status,400);
assert.equal((await api('start',{accountId:'jp1'})).status,200);
assert.equal((await api('result',roll)).status,400);
assert.equal((await call('/internal/next',{},true)).value.preset,undefined);
assert.equal((await call('/internal/finish',{...finishRoll,hash,...roll},true)).status,400);
assert.equal((await call('/internal/finish',{...finishRoll,hash,stats:gzipSync('{}').toString('base64')},true)).status,200);
assert.equal((await api('result',{accountId:'jp1'})).status,200);
await api('close');
assert.equal((await api('session')).status,400);
assert.equal((await api('result',{accountId:'jp1'})).status,400);
const late=await call('/api/strength/login',{qq:'12345678'});
const current=Date.now;Date.now=()=>current()+901000;
assert.equal((await call('/api/strength/session',{code:late.value.code})).status,400);
assert.equal((await call('/internal/strength-lookup',{confirmation:late.value.confirmation},true)).status,400);Date.now=current;
console.log('PASS: QQ strength-only scopes, queue, CN/JP profiles, expiry, revocation and isolation');
// A mobile browser may discard its tab between generating and sending the command.
const mobile=await call('/api/strength/login',{qq:'12345678',resume:true});
assert.match(mobile.cookie,/Path=\/api\/strength\/; Max-Age=900; HttpOnly; Secure; SameSite=Strict/);
const cookie=mobile.cookie.split(';')[0];
const fromBrowser=(path,data={},headers={})=>call('/api/strength/'+path,data,false,{cookie,...headers});
assert.equal((await call('/api/strength/session',{resume:true})).value.status,'none');
assert.equal((await fromBrowser('session',{resume:true}, {Origin:'https://other.example'})).status,403);
const waiting=(await fromBrowser('session',{resume:true})).value;
assert.equal(waiting.confirmation,mobile.value.confirmation);
assert.ok(!waiting.code && !waiting.qq);
const ref={resumeId:waiting.resumeId};
assert.equal((await call('/api/strength/session',ref)).status,410);
assert.equal((await fromBrowser('session',{resumeId:'different'})).status,410);
assert.equal((await fromBrowser('start',{...ref,accountId:'cn1'})).status,400);
const lookup=await call('/internal/strength-lookup',{confirmation:waiting.confirmation},true);
assert.equal((await call('/internal/confirm',{hash:lookup.value.hash,scope:'strength',accounts},true)).status,200);
assert.deepEqual((await fromBrowser('session',{resume:true})).value.accounts,accounts);
assert.equal((await fromBrowser('start',{...ref,accountId:'jp1'})).status,200);
assert.equal((await fromBrowser('session',{resume:true})).value.accountId,'jp1');
assert.equal((await fromBrowser('session',ref)).value.status,'queued');
Date.now=()=>current()+901000;
assert.equal((await fromBrowser('session',{resume:true})).value.status,'expired');
Date.now=current;
assert.match((await fromBrowser('close',ref)).cookie,/Max-Age=0/);
assert.equal((await fromBrowser('session',{resume:true})).value.status,'expired');
console.log('PASS: scoped mobile recovery, origin, expiry, stale tab and logout');
