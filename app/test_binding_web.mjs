import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve, sep } from 'node:path';
import { once } from 'node:events';
import { request } from 'node:http';
import { SqliteBucket, makeServer } from './binding-web.mjs';
const root=mkdtempSync(join(tmpdir(),'qs-binding-'));
const bucket=new SqliteBucket(join(root,'state.sqlite'));
const token='synthetic-token-for-local-tests';
let roomIp='127.0.0.1';
const server=makeServer({bucket,token,publicKey:{kty:'RSA'},origin:'https://connect.example',roomAddress:async()=>roomIp});
server.listen(0,'127.0.0.1');await once(server,'listening');
const base='http://127.0.0.1:'+server.address().port;
const code='a'.repeat(32),hash=createHash('sha256').update(code).digest('hex');
async function post(path,body={},internal=false,origin='https://connect.example'){
  const response=await fetch(base+path,{method:'POST',headers:{'Content-Type':'application/json',Origin:origin,...(internal?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body)});
  return {status:response.status,value:await response.json()};
}
try {
  assert.equal((await post('/api/roll/login',{qq:'bad'})).status,400);
  assert.equal((await post('/api/roll/start',{code:'b'.repeat(32)})).status,400);
  assert.equal((await post('/api/roll/result',{code:'b'.repeat(32)})).status,400);
  // 50 real browser workflows can easily exceed 900 progress reads per minute.
  // Only issued tickets have separate budgets. One noisy tab must not stall the room.
  const seats=await Promise.all(Array.from({length:50},()=>post('/api/roll/login',{qq:'12345678'})));
  const poll=({value})=>post('/api/roll/session',{code:value.code});
  for(let i=0;i<20;i++){
    const reads=await Promise.all(seats.map(poll));
    assert.ok(reads.every(r=>r.status===200&&r.value.status==='awaiting_qq'));
  }
  const burst=await Promise.all(Array.from({length:71},()=>poll(seats[0])));
  assert.equal(burst.filter(r=>r.status===429).length,1);
  assert.equal((await poll(seats[1])).status,200);
  await Promise.all(seats.map(({value})=>post('/api/roll/close',{code:value.code})));
  const session=(await post('/api/roll/login',{qq:'87654321'})).value;
  assert.equal(session.status,'awaiting_qq');
  assert.deepEqual(session.accounts,[]);
  const lookup=(await post('/internal/roll-lookup',{confirmation:session.confirmation},true)).value;
  assert.equal(lookup.scope,'roll');
  const accountId='cn1',stats='H4sIYQ==';
  const ticket={code:session.code,accountId,preset:'greyRoll'};
  assert.equal((await post('/api/roll/start',{...ticket,numberMatched:true})).status,400);
  assert.equal((await post('/api/roll/result',ticket)).status,400);
  const conf={...lookup,accounts:[{id:accountId,server:'ios'}],numberMatched:true};
  for(const numberMatched of [false,undefined,1,'true']){
    assert.equal((await post('/internal/confirm',{...conf,numberMatched},true)).status,403);
  }
  assert.equal((await post('/internal/confirm',conf)).status,401);
  assert.equal((await post('/internal/confirm',conf,true)).status,200);
  assert.equal((await post('/internal/confirm',conf,true)).status,400);
  const access=await fetch(base+'/api/roll/session',{method:'POST',headers:{Origin:'https://connect.example','Content-Type':'application/json'},body:JSON.stringify({code:session.code})});
  assert.equal(access.headers.get('set-cookie'),null);
  const ready=await access.json();
  assert.equal(ready.status,'ready');
  assert.equal(ready.numberMatched,true);
  assert.deepEqual(ready.accounts,conf.accounts);
  assert.equal((await post('/api/roll/start',{code:session.code,accountId:'unknown'})).status,400);
  assert.equal((await post('/api/roll/start',{code:session.code,accountId})).status,200);
  assert.equal((await post('/internal/next',{},true)).value.operation,'roll');
  assert.equal((await post('/internal/finish',{hash:lookup.hash,status:'complete',stats,accountId,preset:'greyRoll'},true)).status,200);
  assert.equal((await post('/api/roll/result',ticket)).value.stats,stats);
  assert.equal((await post('/api/strength/result',ticket)).status,400);
  async function legacyRoom() {
    const req=request(base+'/api/strength/result',{method:'POST',headers:{Host:'binding-web:6192',Origin:'https://connect.example','Content-Type':'application/json'}});
    req.end(JSON.stringify(ticket));
    const [res]=await once(req,'response');
    let result='';for await(const part of res)result+=part;
    return JSON.parse(result).stats;
  }
  assert.equal(await legacyRoom(),stats);
  roomIp='192.0.2.1';
  assert.equal(await legacyRoom(),undefined);
  await post('/api/roll/close',{code:session.code});
  assert.equal((await post('/api/roll/result',ticket)).status,400);
  // A group member without a numeric QQ link can approve only this roll ticket.
  // The bot attests to the sender, never to the number entered in the browser.
  {
    const login=(await post('/api/roll/login',{qq:'55555555'})).value;
    const command={confirmation:login.confirmation};
    const {hash:rollHash}=(await post('/internal/roll-lookup',command,true)).value;
    const accounts=[{id:'jp1',label:'日服1',server:'jp',default:true}];
    const proof={hash:rollHash,scope:'roll',accounts,numberMatched:false,
      senderVerified:true,senderConfirmation:login.confirmation};
    const access={code:login.code,accountId:'jp1'};
    assert.equal((await post('/internal/confirm',proof)).status,401);
    assert.equal((await post('/api/roll/start',{...access,...proof})).status,400);
    for(const senderVerified of [false,undefined,1,'true']){
      assert.equal((await post('/internal/confirm',{...proof,senderVerified},true)).status,403);
    }
    const wrong=(login.confirmation[0]==='F'?'E':'F')+login.confirmation.slice(1);
    for(const senderConfirmation of [wrong,undefined]){
      assert.equal((await post('/internal/confirm',{...proof,senderConfirmation},true)).status,403);
    }
    const pending=(await post('/api/roll/session',{...access,...proof})).value;
    assert.equal(pending.status,'awaiting_qq');
    assert.deepEqual(pending.accounts,[]);
    assert.equal((await post('/internal/confirm',proof,true)).status,200);
    assert.equal((await post('/internal/confirm',proof,true)).status,400);
    assert.equal((await post('/internal/roll-lookup',command,true)).status,400);
    const saved=await (await bucket.get('tickets/'+rollHash)).json();
    assert.equal(saved.senderVerified,true);
    assert.equal(saved.numberMatched,false);
    const state=(await post('/api/roll/session',access)).value;
    assert.equal(state.status,'ready');
    assert.equal(state.numberMatched,false);
    assert.deepEqual(state.accounts,accounts);
    for(const endpoint of ['/api/session','/api/strength/session','/api/bind','/api/account-action']){
      assert.equal((await post(endpoint,{...access,action:'default'})).status,400);
    }
    assert.equal((await post('/api/roll/start',{...access,accountId:'cn1'})).status,400);
    assert.equal((await post('/api/roll/start',access)).status,200);
    const job=(await post('/internal/next',{},true)).value;
    assert.equal(job.hash,rollHash);
    assert.equal(job.operation,'roll');
    assert.equal(job.accountId,'jp1');
    assert.equal((await post('/internal/finish',{hash:rollHash,status:'complete',stats,accountId:'jp1',preset:'greyRoll'},true)).status,200);
    assert.equal((await post('/api/roll/result',access)).value.stats,stats);
    assert.equal((await post('/api/roll/result',{...access,accountId:'cn1'})).status,400);
    assert.equal((await post('/api/strength/result',access)).status,400);
    await post('/api/roll/close',access);
  }
  assert.equal((await post('/internal/ticket')).status,401);
  assert.equal((await post('/internal/ticket',{hash,confirmation:'123456ABCDEF',expires:Math.floor(Date.now()/1000)+600},true)).status,200);
  assert.equal((await post('/api/bind',{code,server:'ios',envelope:{key:'AAAA',iv:'BBBB',ciphertext:'CCCC'}})).status,400);
  assert.equal((await post('/internal/confirm',{hash},true)).status,200);
  assert.equal((await post('/api/session',{code},false,'https://evil.example')).status,403);
  assert.equal((await post('/api/bind',{code,server:'android',envelope:{key:'AAAA',iv:'BBBB',ciphertext:'CCCC'}})).status,200);
  const jobs=await Promise.all([post('/internal/next',{},true),post('/internal/next',{},true)]);
  assert.equal(jobs.filter(v=>v.value.hash===hash).length,1);
  assert.equal((await post('/internal/challenge',{hash,challenge:{id:'challenge-id',parameters:{gt:'a',challenge:'b'},expires:Date.now()/1000+120}},true)).status,200);
  assert.equal((await post('/api/verify',{code,id:'challenge-id',result:{challenge:'a',validate:'b',seccode:'c'}})).status,200);
  assert.equal((await post('/internal/verification',{hash,id:'challenge-id'},true)).value.result.validate,'b');
  assert.equal((await post('/internal/finish',{hash,status:'complete',uid:'123456789',server:'android'},true)).status,200);
  assert.equal((await post('/api/session',{code})).value.uid,'123456789');
  assert.equal((await bucket.list({prefix:'jobs/'})).objects.length,0);
  const old=await bucket.get('tickets/'+hash);assert.equal(await bucket.put('tickets/'+hash,'{}',{onlyIf:{etagMatches:'stale'}}),null);
  assert.equal((await bucket.get('tickets/'+hash)).etag,old.etag);
  const reopened=new SqliteBucket(join(root,'state.sqlite'));assert.equal((await(await reopened.get('tickets/'+hash)).json()).uid,'123456789');reopened.close();
  // A confirmed management link can add another account or manage accounts
  // without repeating QQ ownership confirmation, until its original expiry.
  assert.equal((await post('/api/bind',{code,server:'jp',envelope:{key:'AAAA',iv:'BBBB',ciphertext:'CCCC'}})).status,200);
  const secondJob=(await post('/internal/next',{},true)).value;
  assert.equal(secondJob.hash,hash);
  const profiles=[{id:'cn1',label:'国服1',server:'ios',default:true},{id:'jp1',label:'日服1',server:'jp',default:false}];
  assert.equal((await post('/internal/finish',{hash,status:'complete',accountId:'jp1',server:'jp',uid:'123456789',accounts:profiles},true)).status,200);
  const management=(await post('/api/session',{code})).value;
  assert.deepEqual(management.accounts,profiles);assert.equal(management.accountLimit,3);assert.ok(management.publicKey);
  assert.equal((await post('/api/account-action',{code,action:'delete',accountId:'jp1'})).status,400);
  assert.equal((await post('/api/account-action',{code,action:'default',accountId:'jp1'})).status,200);
  const action=(await post('/internal/next',{},true)).value;assert.equal(action.operation,'default');assert.equal(action.accountId,'jp1');
  assert.equal((await post('/internal/finish',{hash,status:'complete',accounts:profiles.map(a=>({...a,default:a.id==='jp1'}))},true)).status,200);
  assert.equal((await post('/api/account-action',{code,action:'delete',accountId:'foreign/profile'})).status,400);
  const sessionCode='b'.repeat(32),sessionHash=createHash('sha256').update(sessionCode).digest('hex');
  assert.equal((await post('/internal/session-challenge',{hash:sessionHash,challenge:{id:'session-challenge',parameters:{gt:'a',challenge:'b'},expires:Math.floor(Date.now()/1000)+180}},true)).status,200);
  assert.equal((await post('/api/session',{code:sessionCode})).value.verificationOnly,true);
  assert.equal((await post('/api/verify',{code:sessionCode,id:'session-challenge',result:{challenge:'a',validate:'b',seccode:'c'}})).status,200);
  assert.equal((await post('/internal/finish',{hash:sessionHash,status:'complete',message:'验证结果已提交'},true)).status,200);
  assert.equal((await post('/api/session',{code:sessionCode})).value.verificationOnly,true);
  const users=Array.from({length:10},(_,n)=>{const code=(n+1).toString(16).padStart(32,'0');return {code,hash:createHash('sha256').update(code).digest('hex'),uid:String(100000000+n)};});
  await Promise.all(users.map(async user=>{
    assert.equal((await post('/internal/ticket',{hash:user.hash,confirmation:'123456ABCDEF',expires:Math.floor(Date.now()/1000)+600},true)).status,200);
    assert.equal((await post('/internal/confirm',{hash:user.hash},true)).status,200);
    assert.equal((await post('/api/bind',{code:user.code,server:'ios',envelope:{key:'AAAA',iv:'BBBB',ciphertext:'CCCC'}})).status,200);
  }));
  const claimed=[];
  for(let n=0;n<10;n++)claimed.push((await post('/internal/next',{},true)).value.hash);
  assert.equal(new Set(claimed).size,10);
  assert.deepEqual(new Set(claimed),new Set(users.map(user=>user.hash)));
  await Promise.all(users.map(async user=>{
    assert.equal((await post('/internal/finish',{hash:user.hash,status:'complete',uid:user.uid,server:'ios'},true)).status,200);
    const result=(await post('/api/session',{code:user.code})).value;
    assert.equal(result.uid,user.uid);assert.equal(result.envelope,undefined);
  }));
  assert.equal((await bucket.list({prefix:'jobs/'})).objects.length,0);
  console.log('PASS: binding protocol, exclusive claim, ten simultaneous user submissions and isolated results, verification, cleanup, persistence');
} finally {server.close();await once(server,'close');bucket.close();assert.ok(resolve(root).startsWith(resolve(tmpdir())+sep));rmSync(root,{recursive:true,force:true});}
