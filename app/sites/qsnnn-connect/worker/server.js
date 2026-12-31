import { page } from './page.js';

const headers = {'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'};
const reply = (value,status=200) => Response.json(value,{status,headers});
const cookieName='__Secure-grey-strength';
function strengthCookie(code,age){
  return {'Set-Cookie':cookieName+'='+code+'; Path=/api/strength/; Max-Age='+age+'; HttpOnly; Secure; SameSite=Strict'};
}
function browserSession(request){
  const raw=(request.headers.get('cookie')||'').split(';').map(s=>s.trim()).find(s=>s.startsWith(cookieName+'='));
  const code=raw?.slice(cookieName.length+1);
  return /^[0-9a-f]{32}$/.test(code)?code:null;
}
const hex = data => Array.from(new Uint8Array(data),b=>b.toString(16).padStart(2,'0')).join('');
const hash = async text => hex(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)));
const validHash = value => typeof value==='string' && /^[a-f0-9]{64}$/.test(value);
const limits = new Map();
// Issued, expiring roll tickets get independent read budgets. A made-up code
// cannot allocate a bucket. This is not an authorization check.
const rollPolls = new Map();
const reportResults=new Map(),reportNumbers=new Map();
const reportScope=ticket=>ticket?.rollOnly?'roll':ticket?.strengthOnly?'strength':null;
const friendExports = new Map();
const sweepExports=()=>{for(const map of [friendExports,reportResults,reportNumbers,rollPolls])for(const [key,item] of map)if(item.expires<=Date.now()/1000)map.delete(key)};
const exportTimer=setInterval(sweepExports,30000);exportTimer.unref?.();
async function body(request) {
  const raw=await request.text();
  if(raw.length>(new URL(request.url).pathname==='/internal/finish'?500000:10000)) throw Error('请求过大');
  const value=JSON.parse(raw);
  if(!value || typeof value!=='object' || Array.isArray(value)) throw Error('请求无效');
  return value;
}
async function read(env,key) { const object=await env.BUCKET.get(key);return object?{value:await object.json(),etag:object.etag}:null; }
async function write(env,key,value,etag) {
  const saved=await env.BUCKET.put(key,JSON.stringify(value),etag?{onlyIf:{etagMatches:etag}}:{});
  if(!saved) throw Error('状态已更新，请重试');
}
function publicState(ticket,env) {
  const value={status:ticket.status,message:ticket.message||'',expires:ticket.expires,
    server:ticket.server,uid:ticket.uid,verificationOnly:ticket.verificationOnly===true,
    accounts:ticket.accounts||[],accountLimit:3,accountId:ticket.accountId,friendLogin:ticket.friendLogin===true,friendReport:ticket.friendReport};
  if(reportScope(ticket)){
    const state={status:ticket.status,expires:ticket.expires,message:ticket.message||'',accounts:ticket.accounts||[],
      numberMatched:ticket.numberMatched===true,accountId:ticket.accountId};
    if(ticket.status==='awaiting_qq')state.confirmation=ticket.confirmation;
    if(ticket.preset)state.preset=ticket.preset;
    return state;
  }
  if(ticket.status==='awaiting_qq') value.confirmation=ticket.confirmation;
  if(['ready','complete','error'].includes(ticket.status)&&!ticket.verificationOnly) value.publicKey=JSON.parse(env.PUBLIC_KEY_JWK);
  if(ticket.status==='verification') value.challenge=ticket.challenge;
  return value;
}
async function publicTicket(env,code) {
  if(typeof code!=='string' || !/^[a-f0-9]{32}$/.test(code)) throw Error('请使用机器人发送的专属绑定链接');
  const id=await hash(code), record=await read(env,'tickets/'+id);
  if(!record || record.value.expires<Date.now()/1000) throw Error('绑定链接已过期，请回 QQ 重新获取');
  return {id,...record};
}

export default {
  async fetch(request,env) {
    const url=new URL(request.url);
    if(request.method==='GET' && ['/', '/connect','/connect/'].includes(url.pathname))
      return new Response(page,{headers:{...headers,'Content-Type':'text/html; charset=utf-8'}});
    if(request.method==='GET' && url.pathname==='/health') return reply({ok:true});
    if(request.method!=='POST') return reply({error:'未找到页面'},404);
    try {
      if(!env.BUCKET || !env.AGENT_TOKEN || !env.PUBLIC_KEY_JWK) return reply({error:'绑定服务尚未配置完成'},503);
      const internal=url.pathname.startsWith('/internal/');
      if(internal) {
        if(request.headers.get('authorization')!=='Bearer '+env.AGENT_TOKEN) return reply({error:'未授权'},401);
        const value=await body(request), action=url.pathname.slice('/internal/'.length);
        if(action==='next') {
          const listing=await env.BUCKET.list({prefix:'jobs/',limit:50});
          for(const item of listing.objects) {
            const job=await read(env,item.key);
            if(!job) continue;
            const record=await read(env,'tickets/'+job.value.hash);
            if(!record || record.value.expires<Date.now()/1000) {await env.BUCKET.delete(item.key);continue;}
            if(record.value.status==='queued') {
              record.value.status='authenticating';record.value.message='正在通过官方接口登录…';
              await write(env,'tickets/'+job.value.hash,record.value,record.etag);
              return reply({...job.value,jobKey:item.key});
            }
          }
          return reply({});
        }
        if(action==='strength-lookup'||action==='roll-lookup'){
          if(!/^[A-F0-9]{12}$/.test(value.confirmation||''))throw Error('确认码格式无效');
          const item=reportNumbers.get(value.confirmation);
          if(!item||item.expires<=Date.now()/1000)throw Error('确认码已失效');
          const pending=await read(env,'tickets/'+item.hash);
          if(reportScope(pending?.value)!==action.split('-')[0]||pending.value.status!=='awaiting_qq'||pending.value.confirmation!==value.confirmation)throw Error('请重新验证');
          return reply({...item,scope:reportScope(pending.value)});
        }
        if(action==='friends-lookup') {
          if(!/^[A-F0-9]{12}$/.test(value.confirmation||''))throw Error('确认码格式无效');
          const link=await read(env,'friend-confirmations/'+value.confirmation);
          if(!link||link.value.expires<Date.now()/1000)throw Error('登录指令已过期，请在网页重新获取');
          const pending=await read(env,'tickets/'+link.value.hash);
          if(!pending||!pending.value.friendLogin||pending.value.status!=='awaiting_qq')throw Error('登录指令已使用，请勿重复发送');
          return reply({hash:link.value.hash,expires:pending.value.expires});
        }
        if(!validHash(value.hash)) return reply({error:'请求无效'},400);
        const key='tickets/'+value.hash;
        if(action==='session-challenge') {
          const challenge=value.challenge;
          if(!challenge?.id||!challenge.parameters?.gt||!challenge.parameters?.challenge||
             challenge.expires<Date.now()/1000||challenge.expires>Date.now()/1000+200) throw Error('验证请求无效');
          await write(env,key,{status:'verification',verificationOnly:true,expires:challenge.expires,
                              challenge,message:'请完成官方验证，完成后机器人会继续本次登录。'});
          return reply({ok:true});
        }
        if(action==='ticket') {
          if(!/^[A-F0-9]{12}$/.test(value.confirmation)||value.expires<Date.now()/1000||value.expires>Date.now()/1000+920)
            throw Error('绑定请求无效');
          await write(env,key,{status:'awaiting_qq',expires:value.expires,confirmation:value.confirmation});
          return reply({ok:true});
        }
        const record=await read(env,key);
        if(!record || record.value.expires<Date.now()/1000) throw Error('绑定链接已过期');
        const ticket=record.value;
        let usedConfirmation;
        if(action==='confirm') {
          if(ticket.status!=='awaiting_qq') throw Error('该链接已经确认或使用');
          const scope=reportScope(ticket);
          if(scope?value.scope!==scope:['strength','roll'].includes(value.scope))throw Error('验证用途不符');
          // Only the authenticated bot can attest to the sender. This does not
          // establish ownership of the typed number or authorize other scopes.
          if(scope==='roll'&&value.numberMatched!==true){
            const pending=reportNumbers.get(ticket.confirmation);
            if(value.numberMatched!==false||value.senderVerified!==true||
               value.senderConfirmation!==ticket.confirmation||pending?.hash!==value.hash||
               pending.expires<=Date.now()/1000)
              return reply({error:'请用本人 QQ 发送本页生成的报菜名指令。'},403);
            ticket.senderVerified=true;
          }
          if(scope){
            usedConfirmation=ticket.confirmation;
            ticket.numberMatched=value.numberMatched===true;
          }
          if(ticket.friendLogin)await env.BUCKET.delete('friend-confirmations/'+ticket.confirmation);
          ticket.status='ready';delete ticket.confirmation;
          ticket.accounts=Array.isArray(value.accounts)?value.accounts:[];
        } else if(action==='challenge') {
          const challenge=value.challenge;
          if(!['authenticating','verification'].includes(ticket.status) || !challenge?.id ||
             !challenge.parameters?.gt || !challenge.parameters?.challenge) throw Error('当前无法发起验证');
          ticket.status='verification';ticket.challenge=challenge;delete ticket.verification;
        } else if(action==='verification') {
          if(ticket.challenge?.id!==value.id) throw Error('验证已更新');
          return reply({result:ticket.verification||null});
        } else if(action==='finish') {
          if(!['authenticating','verification'].includes(ticket.status) || !['complete','error'].includes(value.status))
            throw Error('绑定状态不正确');
          ticket.status=value.status;ticket.message=String(value.message||'').slice(0,300);
          if(reportScope(ticket)&&value.status==='complete'){
            if((ticket.rollOnly?'greyRoll':undefined)!==value.preset)throw Error('统计用途不符');
            if(ticket.accountId!==value.accountId||typeof value.stats!=='string'||value.stats.length>460000||!/^H4sI[A-Za-z0-9+/=]+$/.test(value.stats))throw Error('统计结果无效');
            sweepExports();
            if(reportResults.size>=64)throw Error('分析繁忙，请稍后重试');
            reportResults.set(value.hash,{scope:reportScope(ticket),stats:value.stats,expires:Math.min(ticket.expires,Date.now()/1000+120)});
          }
          if(value.uid && /^\d{1,32}$/.test(value.uid)) ticket.uid=value.uid;
          if(value.server) ticket.server=value.server;
          if(value.accountId)ticket.accountId=value.accountId;
          if(Array.isArray(value.accounts))ticket.accounts=value.accounts;
          if(value.status==='complete' && value.friendExport) {
            const file=value.friendExport;
            if(typeof file.data!=='string'||file.data.length>450000||!/^UEs[A-Za-z0-9+/=]+$/.test(file.data))throw Error('导出文件无效');
            sweepExports();if(friendExports.size>=64&&!friendExports.has(value.hash))throw Error('导出任务较多，请稍后重试');
            if(file.rows!==undefined&&(!Array.isArray(file.rows)||file.rows.length>5000||!file.rows.every(r=>Array.isArray(r)&&r.length===9&&r.every(c=>typeof c==='string'&&c.length<=4096))))throw Error('名单字段无效');
            friendExports.set(value.hash,{data:file.data,rows:file.rows||[],expires:ticket.expires});
            ticket.friendReport={uid:String(file.uid||''),count:Number(file.count),other_count:Number(file.other_count),capture_time:String(file.capture_time||''),ready:true};
          }
          delete ticket.challenge;delete ticket.verification;
          if(ticket.jobKey) {await env.BUCKET.delete(ticket.jobKey);delete ticket.jobKey;}
        } else return reply({error:'未找到接口'},404);
        await write(env,key,ticket,record.etag);
        if(usedConfirmation)reportNumbers.delete(usedConfirmation);
        return reply({ok:true});
      }
      if(request.headers.get('origin')!==url.origin) return reply({error:'请求来源无效'},403);
      const ip=request.headers.get('CF-Connecting-IP')||'unknown', now=Date.now();
      let value, poll;
      if(url.pathname==='/api/roll/session'){
        value=await body(request);
        if(typeof value.code==='string'&&/^[a-f0-9]{32}$/.test(value.code)){
          poll=rollPolls.get(await hash(value.code));
          if(poll&&poll.expires<=now/1000)poll=null;
        }
      }
      const rate=poll||limits.get(ip)||{start:now,count:0};
      if(now-rate.start>60000){rate.start=now;rate.count=0;}
      if(++rate.count>(poll?90:900)) return reply({error:'请求过于频繁，请稍后重试'},429);
      if(!poll){limits.set(ip,rate);if(limits.size>2000)limits.clear();}
      value??=await body(request);
      const roll=url.pathname.startsWith('/api/roll/');
      const strength=url.pathname.startsWith('/api/strength/');
      const scope=roll?'roll':strength?'strength':null;
      const endpoint='/api/'+scope+'/';
      if(scope&&value.preset!==undefined&&(!roll||value.preset!=='greyRoll'))throw Error(value.preset==='greyRoll'?'请刷新报菜名网页，使用新的报菜名指令重新验证。':'不支持的统计用途');
      if(scope&&url.pathname===endpoint+'login'){
        if(typeof value.qq!=='string'||!/^[1-9][0-9]{4,11}$/.test(value.qq))throw Error('请填写自己的 QQ 号');
        sweepExports();
        if(reportNumbers.size>=150)return reply({error:'当前请求较多，请稍后重试'},429);
        const code=hex(crypto.getRandomValues(new Uint8Array(16))),id=await hash(code);
        const confirmation=hex(crypto.getRandomValues(new Uint8Array(6))).toUpperCase(),expires=Math.floor(now/1000)+900;
        const pending={status:'awaiting_qq',expires,confirmation,...(roll?{rollOnly:true,preset:'greyRoll'}:{strengthOnly:true})};
        await write(env,'tickets/'+id,pending);
        reportNumbers.set(confirmation,{hash:id,expires,qq:value.qq});
        if(roll&&rollPolls.size<2000)rollPolls.set(id,{start:now,count:0,expires});
        const state={code,...publicState(pending,env)};
        if(strength&&value.resume===true)return Response.json(state,{headers:{...headers,...strengthCookie(code,900)}});
        return reply(state);
      }
      if(url.pathname==='/api/friends/login') {
        const gate=limits.get('friend-login')||{start:now,count:0};
        if(now-gate.start>60000){gate.start=now;gate.count=0}
        if(++gate.count>20)return reply({error:'当前请求较多，请稍后重试'},429);
        limits.set('friend-login',gate);
        const code=hex(crypto.getRandomValues(new Uint8Array(16))),id=await hash(code);
        const confirmation=hex(crypto.getRandomValues(new Uint8Array(6))).toUpperCase(),expires=Math.floor(now/1000)+900;
        const pending={status:'awaiting_qq',friendLogin:true,expires,confirmation};
        await write(env,'tickets/'+id,pending);
        await write(env,'friend-confirmations/'+confirmation,{hash:id,expires});
        return reply({code,...publicState(pending,env)});
      }
      // The cookie is scoped to strength only. A restored page gets a public
      // handle, never the cookie secret. A replaced cookie cannot switch tabs
      // silently to a different user's account.
      const browser=strength?browserSession(request):null;
      if(url.pathname==='/api/strength/session'&&value.resume===true){
        if(!browser)return reply({status:'none'});
        const id=await hash(browser), stored=await read(env,'tickets/'+id);
        const t=stored?.value;
        if(reportScope(t)!=='strength'||t.preset!==undefined||t.expires<=now/1000||
           (t.status==='awaiting_qq'&&!reportNumbers.has(t.confirmation)))return reply({status:'expired'});
        return reply({...publicState(t,env),resumeId:id});
      }
      let record;
      if(strength && value.resumeId!==undefined){
        if(!browser||await hash(browser)!==value.resumeId)return reply({error:'本次验证已失效，请重新验证。'},410);
        record=await publicTicket(env,browser);
        if(!record.value.strengthOnly)return reply({error:'验证用途不符'},403);
      }else record=await publicTicket(env,value.code);
      const ticket=record.value;
      if(reportScope(ticket)!==scope)throw Error('验证用途不符');
      if(scope){
        if(ticket.preset!==(roll?'greyRoll':undefined))throw Error('统计用途不符');
        if(roll&&ticket.status==='awaiting_qq'&&url.pathname===endpoint+'session'&&
           reportNumbers.get(ticket.confirmation)?.hash!==record.id)
          return reply({error:'旧指令已失效，请点「重新验证」获取新指令，再用本人 QQ 发送。'},410);
        if(roll&&ticket.status!=='awaiting_qq'&&ticket.numberMatched!==true&&ticket.senderVerified!==true&&url.pathname!==endpoint+'close')
          return reply({error:'请重新验证本人 QQ。'},403);
        if(url.pathname===endpoint+'session')return reply(publicState(ticket,env));
        if(url.pathname===endpoint+'close'){
          await write(env,'tickets/'+record.id,{[scope+'Only']:true,expires:0,status:'closed'},record.etag);
          reportNumbers.delete(ticket.confirmation);reportResults.delete(record.id);
          if(roll)rollPolls.delete(record.id);
          if(browser&&await hash(browser)===record.id)
            return Response.json({ok:true},{headers:{...headers,...strengthCookie('',0)}});
          return reply({ok:true});
        }
        if(url.pathname===endpoint+'start'){
          if(!['ready','complete','error'].includes(ticket.status))throw Error('请先用 QQ 确认，并等待上次读取完成');
          const account=ticket.accounts.find(x=>x.id===value.accountId);
          if(!account||!['ios','android','jp'].includes(account.server))throw Error('请选择本人已绑定的账号');
          ticket.accountId=account.id;ticket.status='queued';
          ticket.message=ticket.preset==='greyRoll'?'正在读取所选账号的从者图鉴…':'正在读取所选账号的召唤记录…';
          ticket.jobKey='jobs/'+Date.now()+'-'+crypto.randomUUID();
          await write(env,'tickets/'+record.id,ticket,record.etag);
          reportResults.delete(record.id);
          await write(env,ticket.jobKey,{hash:record.id,operation:scope,accountId:account.id,preset:ticket.preset});
          return reply(publicState(ticket,env));
        }
        if(url.pathname===endpoint+'result'){
          sweepExports();
          const file=reportResults.get(record.id);
          if(ticket.status!=='complete'||!file||ticket.accountId!==value.accountId)throw Error('统计已过期，请重新读取');
          if(file.scope!==scope)throw Error('统计用途不符');
          return reply({stats:file.stats});
        }
        throw Error('验证用途不符');
      }
      if(url.pathname==='/api/session') return reply(publicState(ticket,env));
      if(url.pathname==='/api/friends/rows') {
        sweepExports();const file=friendExports.get(record.id);
        if(ticket.status!=='complete'||!ticket.friendReport?.ready||!file)throw Error('名单已过期，请重新读取');
        return reply({columns:['昵称','UID','等级','关系状态','原始昵称','关系创建时间','更新时间','最后登录时间','多久前登录'],rows:file.rows});
      }
      if(url.pathname==='/api/friends/download') {
        sweepExports();const file=friendExports.get(record.id);
        if(ticket.status!=='complete'||!ticket.friendReport?.ready||!file)throw Error('下载已过期，请重新导出');
        return new Response(Uint8Array.from(atob(file.data),c=>c.charCodeAt(0)),{headers:{...headers,'Content-Type':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','Content-Disposition':'attachment; filename="FGO-friends.xlsx"'}});
      }
      if(url.pathname==='/api/friends/start') {
        if(!['ready','complete','error'].includes(ticket.status)||ticket.verificationOnly)throw Error('请先用发起链接的 QQ 确认归属');
        const account=(ticket.accounts||[]).find(a=>a.id===value.accountId);
        if(!account||!['ios','android'].includes(account.server))throw Error('请选择该 QQ 已绑定的国服账号');
        friendExports.delete(record.id);delete ticket.friendReport;
        ticket.status='queued';ticket.message='正在读取已绑定账号的好友名单…';ticket.jobKey='jobs/'+Date.now()+'-'+crypto.randomUUID();
        await write(env,'tickets/'+record.id,ticket,record.etag);
        await write(env,ticket.jobKey,{hash:record.id,operation:'friends',accountId:account.id});
        return reply(publicState(ticket,env));
      }
      if(url.pathname==='/api/bind') {
        if(!['ready','complete','error'].includes(ticket.status)||ticket.verificationOnly) throw Error('请先确认 QQ 归属，并等待当前操作结束');
        if(!['ios','android','jp'].includes(value.server)) throw Error('请选择区服');
        const envelope=value.envelope;
        if(!envelope || Object.keys(envelope).sort().join(',')!=='ciphertext,iv,key' ||
           !Object.values(envelope).every(v=>typeof v==='string' && /^[A-Za-z0-9+/=]+$/.test(v)&&v.length<=8000))
          throw Error('加密提交无效');
        ticket.status='queued';ticket.server=value.server;ticket.message='账号信息已加密提交，等待验证登录。';
        ticket.jobKey='jobs/'+Date.now()+'-'+crypto.randomUUID();
        await write(env,'tickets/'+record.id,ticket,record.etag);
        await write(env,ticket.jobKey,{hash:record.id,envelope});
        return reply(publicState(ticket,env));
      }
      if(url.pathname==='/api/account-action') {
        if(!['ready','complete','error'].includes(ticket.status)||ticket.verificationOnly)throw Error('请先确认 QQ 归属，并等待当前操作结束');
        if(value.action!=='default'||!/^(cn|jp)[1-9][0-9]*$/.test(value.accountId||''))throw Error('账号操作无效');
        ticket.status='queued';ticket.message='正在更新账号设置…';ticket.jobKey='jobs/'+Date.now()+'-'+crypto.randomUUID();
        await write(env,'tickets/'+record.id,ticket,record.etag);
        await write(env,ticket.jobKey,{hash:record.id,operation:value.action,accountId:value.accountId});
        return reply(publicState(ticket,env));
      }
      if(url.pathname==='/api/verify') {
        if(ticket.status!=='verification'||ticket.challenge?.id!==value.id||ticket.verification||
           ticket.challenge.expires<Date.now()/1000) throw Error('验证已过期或已提交');
        const proof=value.result;
        if(!proof || Object.keys(proof).sort().join(',')!=='challenge,seccode,validate' ||
           !Object.values(proof).every(v=>typeof v==='string' && /^[\x21-\x7e]{1,1024}$/.test(v)))
          throw Error('验证数据无效');
        ticket.verification=proof;ticket.status='authenticating';ticket.message='验证已提交，正在继续登录。';
        await write(env,'tickets/'+record.id,ticket,record.etag);
        return reply({ok:true});
      }
      return reply({error:'未找到接口'},404);
    } catch(error) {
      return reply({error:error instanceof SyntaxError?'请求格式无效':String(error.message||'服务暂时不可用').slice(0,180)},400);
    }
  }
};
