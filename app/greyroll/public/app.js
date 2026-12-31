'use strict';
const $=id=>document.getElementById(id),txt=(id,s)=>$(id).textContent=s
function el(tag,content,cls){let e=document.createElement(tag);if(content!==undefined)e.textContent=content;if(cls)e.className=cls;return e}
const show=(id,on)=>$(id).hidden=!on
const seatNo=n=>String(n).padStart(2,'0')
const pause=ms=>new Promise(r=>setTimeout(r,ms))
let DB,auth='',epoch=0,joining=true,watching=true,account='',room=null,me=null,session=null
let scanning=false,scanPhase='idle',scanExpiry
let busy=false,autoKey='',inventory=[],timer,modalKind='',sound=true
const watchHint=$('message').textContent
function toast(message){
 txt('toast',message);show('toast',true);clearTimeout(timer);timer=setTimeout(()=>show('toast',false),3500)
}
async function post(url,data,keepalive=false){
 let resp
 try{resp=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',credentials:'same-origin',keepalive,
  redirect:'error',referrerPolicy:'strict-origin',mode:'same-origin',signal:AbortSignal.timeout(22000),body:JSON.stringify(data)})}
 catch{throw Error('网络连接中断，请稍后重试。')}
 let body=await resp.json().catch(()=>({}))
 if(!resp.ok)throw Object.assign(Error(body.error||(resp.status===429?'操作较频繁，请稍后再试。':'服务暂不可用，请稍后重试。')),{kind:body.kind,http:resp.status})
 return body
}
function storage(value){
 try{
  if(value===undefined)return JSON.parse(sessionStorage.getItem('grey.seat.v1')||'null')
  if(value===null)sessionStorage.removeItem('grey.seat.v1')
  else sessionStorage.setItem('grey.seat.v1',JSON.stringify(value))
 }catch{}
}
function api(action,data={}){
 if(session?.spectator){
  if(action!=='state')throw Error('参观位仅可观战。')
  return post('api/watch',{code:session.code,since:data.since})
 }
 return post('api/'+action,{...session,...data})
}
function verify(action,data={}){return post('/api/roll/'+action,{code:auth,...data})}
async function progress(n){
 // Only repeat a read. A transient error must never trigger a second game login.
 for(let i=0;n===epoch;i++){
  try{return await verify('session')}
  catch(e){
   if(i>=5||e.http&&![429,500,502,503,504].includes(e.http))throw e
   if(n!==epoch)return
   txt('message','连接暂时中断，正在恢复查询进度…')
   await pause(Math.min(9000,1400*2**i)+Math.random()*900)
  }
 }
}
function lockEntry(locked,submitting=false){
 for(const id of ['create','join','participant','spectator','invite'])$(id).disabled=locked
 for(const id of ['authQQ','authScan','scanCancel','reset'])$(id).disabled=submitting
}
const closeScan=code=>post('/roll/scan/close',{code},true).catch(()=>{})
function clearQr(){
 clearTimeout(scanExpiry)
 show('scanImage',false);$('scanImage').removeAttribute('src')
 show('scanTime',false);txt('scanTime','')
}
function clearAuth(){
 ++epoch
 if(auth){
  if(scanning)closeScan(auth)
  else verify('close').catch(()=>{})
 }
 auth=account=''
 scanPhase='idle'
 clearQr();txt('scanStatus','');txt('scanName','');txt('scanInfo','')
 show('scanProgress',false);show('scanProfile',false);show('scanRefresh',false)
 $('accounts').replaceChildren()
 $('qq').value='';txt('command','')
 show('qqWait',false);show('qqReady',false);show('reset',false)
 $('enter').disabled=$('accounts').disabled=$('practice').disabled=$('fallbackConsent').disabled=false
 lockEntry(false)
}
function resetAuth(){clearAuth();mode(joining,watching)}
function method(scan){
 if(scanning===scan||watching)return
 clearAuth();scanning=scan;mode(joining)
}
$('authQQ').onclick=()=>method(false)
$('authScan').onclick=()=>method(true)
function mode(join,view=false){
 if((joining!==join||watching!==view)&&(scanning||view))clearAuth()
 joining=join
 watching=join&&view
 const qq=!watching&&!scanning,scan=!watching&&scanning
 const readyQQ=qq&&!!auth&&!!$('accounts').length,readyScan=scan&&scanPhase==='complete'
 show('roles',join)
 $('participant').setAttribute('aria-pressed',!watching)
 $('spectator').setAttribute('aria-pressed',watching)
 show('watch',watching)
 $('watch').type=watching?'submit':'button'
 $('watch').disabled=!watching||!DB
 show('authMethods',!watching)
 $('authQQ').setAttribute('aria-pressed',!scanning)
 $('authScan').setAttribute('aria-pressed',scanning)
 $('verify').type=qq?'submit':'button'
 $('verify').disabled=!qq||!DB||!!auth
 $('qq').disabled=!qq||!!auth
 show('qqFirst',qq&&!auth)
 show('qqReady',readyQQ)
 show('entryReady',readyQQ||readyScan)
 show('reset',qq&&!!auth)
 show('scanPanel',scan)
 show('scanConfig',scanPhase==='idle')
 show('scanStart',scanPhase==='idle')
 $('scanStart').type=scan?'submit':'button'
 $('scanStart').disabled=!scan||!DB||scanPhase!=='idle'
 $('scanServer').disabled=!scan||scanPhase!=='idle'
 show('scanGuide',!readyScan)
 show('watchPolicy',watching);show('playerPolicy',!watching)
 txt('message',watching?watchHint:scan?'':
  auth?'已确认发令身份，请选择自己绑定的游戏账号。':'普通群员也能上场，无需额外登记。请用绑定过游戏账号的 QQ 发送验证指令。')
 show('codeBox',join)
 show('practiceBox',!join)
 $('create').setAttribute('aria-pressed',!join);$('join').setAttribute('aria-pressed',join)
 $('invite').required=join
 txt('enter',(readyScan?'确认':'读取图鉴并')+(join?'加入房间':$('practice').checked?'创建测试房':'创建房间'))
}
$('practice').onchange=()=>mode(joining)
$('create').onclick=()=>mode(false);$('join').onclick=()=>mode(true,joining?watching:!auth&&!scanning)
$('spectator').onclick=()=>mode(true,true)
$('participant').onclick=()=>mode(true,false)
$('reset').onclick=resetAuth
const invite=()=>$('invite').value.trim().toUpperCase()
$('invite').oninput=()=>{if(watching)txt('message',watchHint)}
function validInvite(){
 if(joining&&!/^[A-Z2-9]{8}$/.test(invite())){
  txt('message','请填写房主发来的 8 位邀请码。');$('invite').focus();return false
 }
 return true
}
const scanHints={
 generating:'正在生成登录二维码…',waiting_scan:'请用哔哩哔哩 App 扫码',
 waiting_confirm:'已扫码，请在手机上确认登录并完成验证。',reading:'已确认，正在读取个人图鉴…',
 complete:'图鉴已就绪，请确认角色',expired:'二维码已过期，请重新生成。',error:'扫码登录未完成，请重试。'
}
function scanState(status,message){
 scanPhase=status
 const failed=status==='error'||status==='expired'
 if(status!=='waiting_scan')clearQr()
 if(failed){
  if(auth)closeScan(auth)
  auth=account=''
  txt('scanName','');txt('scanInfo','')
 }
 show('scanProgress',true)
 $('scanProgress').dataset.phase=status
 if($('scanStatus').textContent!==(message||scanHints[status]))txt('scanStatus',message||scanHints[status])
 show('scanProfile',status==='complete')
 show('scanRefresh',failed)
 txt('scanCancel',status==='complete'?'换个账号':failed?'返回':'取消扫码')
 mode(joining,watching)
}
function timeToConfirm(seconds){
 if(!Number.isFinite(seconds))return
 const end=Date.now()+seconds*1000
 function tick(){
  if(scanPhase!=='complete')return
  const left=Math.max(0,Math.ceil((end-Date.now())/1000))
  if(!left&&!$('enter').disabled)return scanState('expired','角色确认已过期，请重新扫码。')
  show('scanTime',left>0)
  txt('scanTime',Math.floor(left/60)+':'+String(left%60).padStart(2,'0')+' 内确认入座')
  scanExpiry=setTimeout(tick,1000)
 }
 tick()
}
async function startScan(){
 if(!DB||watching||!scanning||!['idle','error','expired'].includes(scanPhase)||!validInvite())return
 const server=$('scanServer').value,n=++epoch
 const region=$('scanServer').selectedOptions[0].text
 scanState('generating')
 try{
  const {code}=await post('/roll/scan/start',{server})
  if(!/^[0-9a-f]{32}$/i.test(code))throw Error('未能生成登录二维码，请重试。')
  // The player can cancel or switch to QQ before the start request returns.
  if(n!==epoch)return closeScan(code)
  auth=code
  let failures=0
  while(n===epoch){
   await pause(2000)
   if(n!==epoch)return
   let r
   try{
    r=await post('/roll/scan/state',{code,haveQr:$('scanImage').hasAttribute('src')})
    failures=0
   }catch(err){
    if(n!==epoch)return
    if(++failures>4||err.http&&![429,500,502,503,504].includes(err.http))throw err
    clearQr()
    txt('scanStatus','正在恢复连接，请稍候…')
    continue
   }
   if(n!==epoch)return
   if(r.server&&r.server!==server)throw Error('角色区服不匹配，请重新选择区服。')
   if(r.status==='waiting_scan'){
    const firstQr=scanPhase!=='waiting_scan'
    if(r.qr){
     if(!/^data:image\/svg\+xml;base64,[a-zA-Z0-9+/]+=*$/.test(r.qr))throw Error('二维码格式有误，请重试。')
     $('scanImage').src=r.qr
    }
    if(!$('scanImage').hasAttribute('src'))throw Error('未收到二维码，请重新生成。')
    show('scanImage',true)
    show('scanTime',Number.isFinite(r.remaining))
    txt('scanTime',region+' · 剩余 '+Math.max(0,Math.ceil(r.remaining))+' 秒')
    if(firstQr)$('scanProgress').scrollIntoView({block:'nearest'})
   }else if(r.status==='complete'){
    account='scan:'+server
    txt('scanName',r.name||'未命名御主')
    txt('scanInfo',region+(r.lv?' · 御主 Lv.'+r.lv:''))
    scanState('complete')
    $('scanPanel').scrollIntoView({block:'nearest'})
    return timeToConfirm(r.remaining)
   }else if(r.status==='expired'||r.status==='error'){
    return scanState(r.status,r.message)
   }else if(!['generating','waiting_confirm','reading'].includes(r.status)){
    throw Error('无法识别扫码状态，请重新生成。')
   }
   scanState(r.status,r.message)
  }
 }catch(err){
  if(n===epoch)scanState([404,410].includes(err.http)?'expired':'error',err.message)
 }
}
$('scanCancel').onclick=resetAuth
$('scanRefresh').onclick=startScan
window.addEventListener('pagehide',()=>{
 if(scanning&&scanPhase!=='idle'&&!$('enter').disabled)resetAuth()
})
async function copy(s){
 try{await navigator.clipboard.writeText(s);toast('已复制')}
 catch{prompt('请复制以下内容',s)}
}
$('copyCmd').onclick=()=>copy($('command').textContent)
async function spectate(){
 if(!DB||$('watch').disabled||!validInvite())return
 const n=++epoch
 lockEntry(true);$('watch').disabled=true
 txt('message','正在连接展示台…')
 try{
  const state=await post('api/watch',{code:invite()})
  if(n!==epoch)return
  resetAuth()
  await enter({code:state.code,spectator:true},state)
 }catch(err){
  if(n!==epoch)return
  lockEntry(false);$('watch').disabled=false
  txt('message',err.message)
 }
}
$('signin').onsubmit=async e=>{
 e.preventDefault()
 if(watching)return spectate()
 if(scanning)return startScan()
 if($('verify').disabled||auth||!validInvite())return
 const qq=$('qq').value.trim()
 if(!/^[1-9]\d{4,11}$/.test(qq))return txt('message','请填写自己的 QQ 号。')
 const n=++epoch
 lockEntry(true);$('verify').disabled=true
 txt('message','正在生成 QQ 验证指令…')
 show('reset',true)
 try{
  let r=await verify('login',{qq})
  if(n!==epoch){if(r.code)verify('close',{code:r.code}).catch(()=>{});return}
  auth=r.code
  $('qq').value=''
  show('qqFirst',false);show('qqWait',true)
  txt('command','报菜名 '+r.confirmation)
  txt('message','等待本人在 QQ 确认报菜名，确认后可选择游戏账号。')
  while(n===epoch&&r.status==='awaiting_qq'){
   await pause(2300+Math.random()*500)
   if(n!==epoch)return
   r=await progress(n)
  }
  if(n!==epoch)return
  offerAccounts(r)
 }catch(err){if(n===epoch){txt('message',err.message);if(!auth){lockEntry(false);$('verify').disabled=false}}}
}
function offerAccounts(r){
  show('qqWait',false)
  if(r.status!=='ready'||!r.accounts?.length)throw Error('发指令的 QQ 尚未绑定游戏账号。国服可切换到「哔哩哔哩扫码」，或先在群内发送「绑定账号」。')
  for(let a of r.accounts)$('accounts').add(new Option(a.label+' · '+({ios:'国服 iOS',android:'国服安卓',jp:'日服'}[a.server]||'')+(a.default?'（默认）':''),a.id,false,!!a.default))
  lockEntry(false)
  mode(joining)
}
$('enter').onclick=async()=>{
 if(watching||!auth||$('enter').disabled||scanning&&scanPhase!=='complete'||!validInvite())return
 const n=epoch
 const accountId=scanning?account:$('accounts').value
 const practice=!joining&&$('practice').checked,fallback=$('fallbackConsent').checked
 lockEntry(true,true)
 $('practice').disabled=$('fallbackConsent').disabled=$('enter').disabled=$('accounts').disabled=true
 try{
  if(!scanning&&account!==accountId){
   txt('message','正在申请读取图鉴，请稍候。')
   let r=await verify('start',{accountId})
   while(n===epoch&&['authenticating','queued'].includes(r.status)){
    txt('message',r.message||'正在读取图鉴…')
    await pause(1900+Math.random()*550)
    if(n!==epoch)return
    r=await progress(n)
   }
   if(n!==epoch)return
   if(r.status!=='complete'||r.preset!=='greyRoll'||r.accountId!==accountId)throw Error(r.message||'图鉴读取未完成，请重试。')
   account=accountId
  }
  txt('message','正在分配座位…')
  let r=await post('api/'+(joining?'join':'create'),{ticket:auth,accountId,code:invite(),practice,fallback})
  if(n!==epoch)return
  const key={code:r.code,token:r.token,auto:false}
  resetAuth()
  await enter(key,r)
 }catch(err){
  if(n===epoch){
   if(scanning&&err.kind==='VERIFY')return scanState('expired',err.message)
   txt('message',err.message)
   if(err.kind==='VERIFY')account=''
  }
 }finally{
  lockEntry(false)
  $('practice').disabled=$('fallbackConsent').disabled=$('accounts').disabled=$('enter').disabled=false
 }
}
function disconnect(msg,saving=false){
 window.RollReplay?.leave()
 const viewed=session?.spectator===true
 if(viewed){try{sessionStorage.removeItem('grey.roll.watch')}catch{}}
 else if(!saving)storage(null)
 epoch++;room=me=session=null;inventory=[];autoKey='';busy=false
 clearTimeout(clock);clearTimeout(paceTimer);deadline=0
 choice='';clearTimeout(openLetterTimer);$('invitation').classList.remove('opening')
 $('modal').close();$('modalBody').replaceChildren();$('board').replaceChildren();$('inventory').replaceChildren()
 for(let id of ['who','myCard','owned','pin','responses','nextClock','subject'])txt(id,'')
 $('auto').checked=false;Reveal.stop();show('room',false);show('entry',true)
 $('search').value=$('stars').value=$('ownership').value=''
 history.replaceState(null,'',location.pathname)
 show('audio',true)
 mode(viewed,viewed);resetAuth();txt('message',msg);txt('connection','准备就绪')
}
async function enter(key,snapshot){
 const n=++epoch
 const view=key.spectator===true
 session=key
 // The ticket has been redeemed. Keep the entry form locked until the room loads.
 lockEntry(true,true)
 $('watch').disabled=$('verify').disabled=$('scanStart').disabled=true
 if(!view)storage(key)
 $('auto').checked=!!key.auto
 txt('message',view?'正在连接展示台…':'正在同步房间和个人仓库…')
 try{
  const state=snapshot||await api('state')
  if(n!==epoch)return
  if(state.phase==='ended')return finishGame(state)
  if(view){
   try{sessionStorage.setItem('grey.roll.watch',key.code)}catch{}
  }else{
   const data=await api('mine')
   if(n!==epoch)return
   me=data.player
   inventory=Object.keys(DB).filter(k=>state.region==='JP'||DB[k].cn||me.units[k]).sort((a,b)=>DB[a].no-DB[b].no)
  }
  $('room').classList.toggle('spectating',view)
  for(const id of ['playerActions','manage','audio'])show(id,!view)
  document.querySelector('.storage').hidden=view
  document.querySelector('.shared').textContent=view?'参观位':'全房可见'
  history.replaceState(null,'',location.pathname+'#'+key.code)
  show('room',true);show('entry',false)
  window.scrollTo(0,0)
  update(state,true);if(!view)renderWarehouse()
  txt('connection','● 已连接');poll(n)
 }catch(e){
  if(n===epoch){
   if(view||[401,403,404,409].includes(e.http))disconnect(e.message)
   else{txt('message','正在重连…');await pause(2500);if(n===epoch)enter(key)}
  }
 }
}
async function poll(n){
 while(epoch===n&&room){
  try{
   let r=await api('state',{since:room.version})
   if(n!==epoch)return
   if(!r.unchanged)update(r)
   if(n!==epoch)return
   txt('connection','● 已连接')
   // A burst of uploads can share the next snapshot. Stagger big rooms
   // after each wakeup, without delaying the uploader's own response.
   await pause(room?.seats.filter(a=>a.status!=='empty').length>16?240+Math.random()*90:130)
  }catch(err){
   if(n!==epoch)return
   if([401,403,404,409].includes(err.http))return disconnect(err.message)
   txt('connection','正在重连…');await pause(2100+Math.random()*900)
  }
 }
}
async function action(op,fields={}){
 if(!room||room.spectator||busy)return
 const n=epoch,round=room.round
 busy=true;controls()
 try{
  let r=await api(op,{round:room.round,...fields})
  if(n!==epoch)return
  if(r.left)return disconnect('你已离开房间。')
  update(r)
 }catch(e){
  if(n!==epoch)return
  if([401,404].includes(e.http))return disconnect(e.message)
  toast(e.message)
  if(op==='upload'&&room.phase==='playing'&&$('auto').checked){
   autoKey=''
   setTimeout(()=>{if(n===epoch)autoSend()},3000)
  }
 }finally{
  if(n===epoch&&room){busy=false;controls();if(op!=='upload'||round!==room.round)autoSend()}
 }
}
function autoSend(){
 if(!room||room.spectator||busy||!$('auto').checked||room.phase!=='playing'||!me.units[room.svtId]||mySeat().status!=='waiting')return
 let id=room.code+'-'+room.round
 if(autoKey===id)return
 autoKey=id
 action('upload')
}
const mySeat=()=>room.seats[room.seat-1],members=()=>room.seats.filter(s=>s.status!=='empty')
let deadline=0,clock
let paceTimer,paceDeadline
function syncPace(s,old){
 clearTimeout(paceTimer)
 const playing=s.phase==='playing',lobby=s.phase==='lobby'
 show('pace',s.host&&(playing||lobby))
 txt('pace',s.autoAdvance?(lobby?'关闭 8 秒切换':'暂停自动切换'):(lobby?'开启 8 秒切换':'恢复 8 秒切换'))
 show('nextClock',playing)
 if(!playing)return
 if(!s.autoAdvance||!Number.isFinite(s.advanceRemainingMs))return txt('nextClock','手动切换')
 // Server advances the room. Uploads only refresh the clock, never post a next action.
 const end=performance.now()+s.advanceRemainingMs
 // A gap can hide a pause/resume pair, so trust the fresh time after reconnect.
 const continuous=old?.autoAdvance&&old.round===s.round&&s.version===old.version+1
 paceDeadline=continuous&&Number.isFinite(paceDeadline)?Math.min(end,paceDeadline):end
 function countdown(){
  const left=paceDeadline-performance.now(),seconds=Math.ceil(left/1000)
  txt('nextClock',seconds>0?seconds+(s.round===s.total?' 秒后发邀请':' 秒后切换'):'同步中…')
  if(seconds>0)paceTimer=setTimeout(countdown,left-(seconds-1)*1000+10)
 }
 countdown()
}
function uploadLabel(){
 clearTimeout(clock)
 if(!room)return
 let seat=mySeat()
 if(room.phase!=='playing')return txt('upload','↑　上传')
 if(seat.status!=='waiting')return txt('upload',seat.status==='skipped'?'已跳过':seat.timed?'已自动上传':'已上传')
 if(!deadline)return txt('upload','↑　上传')
 const left=deadline-performance.now(),seconds=Math.ceil(left/1000)
 txt('upload',seconds>0?'上传 · '+seconds+'s':'同步中…')
 if(seconds>0)clock=setTimeout(uploadLabel,left-(seconds-1)*1000+12)
}
function controls(){
 if(room.spectator)return
 let playing=room.phase==='playing',seat=mySeat()
 $('pace').disabled=$('grandShortcut').disabled=$('openGrand').disabled=busy
 txt('who',seatNo(room.seat)+' 号 · '+me.name+(room.host?'　房主':''))
 if(room.phase==='grand'){
  const pending=seat.status==='waiting'
  const selected=seat.svtId||choice
  $('advance').disabled=busy||!room.complete
  $('reveal').disabled=busy||room.complete
  txt('reveal',room.canReveal?'立即揭晓':'查看待选')
  show('chooseGrand',pending&&grandPool.length>0)
  $('chooseGrand').disabled=busy
  txt('chooseGrand',choice?'换一骑':'选择从者')
  $('upload').disabled=busy||!pending||!choice
  txt('upload',pending?'↑ 上传':room.complete?(seat.status==='skipped'?'已跳过':'已展示'):'已封存')
  $('skip').disabled=busy||!pending
  const info=selected&&me.units[selected]
  txt('myCard',seat.forcedSkip?'本席未选，座位已保留':seat.status==='skipped'?'本席已跳过':info?DB[selected].rarity+'★ '+DB[selected].name+' · 宝 '+info.np+(info.grand?' · 已戴冠':''):
   !pending?'已回应，等待全员揭晓':grandPool.length?'从仓库选一骑喜欢的从者':'本职阶未持有，请点跳过')
  $('myCard').title=$('myCard').textContent
  return
 }
 $('myCard').removeAttribute('title')
 let allowed=playing&&seat.status==='waiting'&&!busy
 $('advance').disabled=busy
 $('upload').disabled=$('skip').disabled=!allowed
 $('fallback').disabled=busy
 if(!busy)$('fallback').checked=!!room.fallback
 uploadLabel()
 let unit=me.units[room.svtId]
 txt('myCard',!playing?'选好座位后等待开始':unit?'宝具 '+unit.np+'　Lv.'+unit.lv+'　羁绊 '+unit.bond+(unit.grand?'　戴冠':''):'未持有 · 可上传表情或跳过')
}
$('fallback').onchange=()=>action('fallback',{enabled:$('fallback').checked})
$('auto').onchange=()=>{
 if(!session)return
 session.auto=$('auto').checked;storage(session)
 autoKey=''
 toast((session.auto?'持有时立即上传。':'已关闭有卡秒传。')+(room.fallback?'3 秒自动上传仍开启。':''))
 autoSend()
}
$('upload').onclick=()=>action('upload',room?.phase==='grand'?{svtId:choice}:{})
$('skip').onclick=()=>action('skip')
$('share').onclick=()=>copy(location.origin+location.pathname+'#'+room.code)
function showWaiting(waiting){
  const body=modal('待选座位 · '+waiting.length+' 人','waiting')
  body.append(el('p','这局在更新前创建。请以下御主上传或点「跳过」，人齐后自动揭晓。离线后可在原标签页刷新，恢复座位。'))
  for(const a of waiting){
   const line=el('div',undefined,'row')
   line.append(el('b',seatNo(a.seat)+' 号'),el('span',a.name+(a.seat===room.seat?'（我）':'')))
   body.append(line)
  }
  body.append(el('small','「御主管理」中的移出会让该玩家整场无法再加入，请勿用它代替跳过。'))
}
$('reveal').onclick=()=>{
 if(!room?.host||busy||room.phase!=='grand'||room.complete)return
 const waiting=members().filter(a=>a.status==='waiting')
 if(!room.canReveal)return showWaiting(waiting)
 const mine=mySeat().status==='waiting'&&choice?'你选的从者还没上传，也会跳过。\n':''
 const seats=waiting.length<=6?'（'+waiting.map(a=>seatNo(a.seat)).join('、')+' 号）':''
 if(confirm('立即揭晓'+classLabel()+'？\n'+mine+'还有 '+waiting.length+' 人'+seats+'未回应，将只跳过本席，保留座位。'))action('reveal')
}
$('pace').onclick=()=>{
 if(room?.host&&!busy&&['lobby','playing'].includes(room.phase))action('pace',{enabled:!room.autoAdvance})
}
$('advance').onclick=()=>{
 if(!room?.host||busy||room.phase==='grand'&&!room.complete)return
 if(room.phase==='grand'&&room.grandIndex===9&&!confirm('九席已全部揭晓，结束房间？已保存的翻牌可在「本机回放」查看。'))return
 action(room.phase==='lobby'?'start':'next')
}
$('exit').onclick=()=>{
 if(room?.spectator)return disconnect('已退出观战。')
 if(room&&confirm(room.host?'结束本场并清除个人仓库？已公开的翻牌将保留在本机。'+(room.phase==='grand'&&!room.complete?'本席尚未揭晓，不会保存本席。':''):'离开房间并清除你的本场仓库？已公开的翻牌仍在房主回放中。'))action(room.host?'end':'leave')
}
$('audio').onclick=()=>{
 sound=!sound;Reveal.sound(sound);$('audio').setAttribute('aria-pressed',sound);txt('audio',sound?'♪ 音效开':'♪ 音效关')
}
function atlasPosition(img,i){
 img.style.backgroundPosition=(i%22*100/21)+'% '+(Math.floor(i/22)*100/21)+'%'
}
function icon(sid,u,grand=room?.phase==='grand'){
 const img=el('span',undefined,'icon')
 atlasPosition(img,DB[sid].icon)
 if(grand)img.append(el('span',DB[sid].rarity+'★','rarity'))
 else if(u?.np===5)img.append(el('span','★★★★★'))
 if(u?.grand)img.append(el('b','♛','crown'))
 if(u?.lv===120)img.append(el('b','120','max'))
 return img
}
// The catalogue describes available CEs, never a player's ownership.
function heldBonds(sid,u){
 if(!Array.isArray(u?.bondCes))return []
 return (DB[sid].bondCes||[]).filter(ce=>u.bondCes.includes(ce.id))
}
function bondMeter(value){
 const known=Number.isInteger(value)&&value>=0&&value<=15
 const meter=el('span',undefined,'bondMeter')
 const label=el('em',undefined,'bondRank')
 label.append(el('span','羁绊 '),document.createTextNode(known?String(value):'未读'))
 meter.append(label)
 if(!known)return meter
 meter.dataset.rank=value
 const gems=el('span',undefined,'bondStones')
 gems.setAttribute('aria-hidden','true')
 for(let i=0;i<(value>10?15:10);i++){
  gems.append(el('i',undefined,i<value?'lit':''))
 }
 meter.append(gems)
 return meter
}
function bondCard(ce){
 const card=el('span',undefined,'bondCe')
 card.title='羁绊礼装 · '+ce.name
 if(Number.isInteger(ce.icon)){
  const art=el('span',undefined,'ceArt')
  art.setAttribute('aria-hidden','true')
  atlasPosition(art,ce.icon)
  card.append(art)
 }
 card.append(el('span',ce.name,'ceName'))
 return card
}
function modal(title,kind){
 modalKind=kind
 txt('modalTitle',title);$('modalBody').replaceChildren()
 if(!$('modal').open)$('modal').showModal()
 return $('modalBody')
}
$('dismiss').onclick=()=>$('modal').close()
const classes=['剑阶','弓阶','枪阶','骑阶','术阶','杀阶','狂阶','额外Ⅰ','额外Ⅱ']
const subClasses={8:'盾',9:'裁',11:'仇',23:'月',10:'丑',25:'降',28:'伪',33:'兽',38:'兽',40:'异兽'}
const classLabel=()=>classes[room.grandIndex-1]
let choice='',grandPool=[],openLetterTimer
function classLine(node,index=0){
 node.replaceChildren()
 classes.forEach((name,i)=>{
  let token=el('span',i<7?name[0]:name.slice(-1))
  token.title=name
  token.setAttribute('aria-label',name)
  if(index===i+1)token.setAttribute('aria-current','step')
  if(i+1<index)token.classList.add('past')
  node.append(token)
 })
}
classLine(document.querySelector('#letter .classLine'))
$('grandShortcut').onclick=()=>{
 if(room?.host&&room.phase==='playing'&&!busy&&confirm('提前结束五星报菜名，向全房发出戴冠战邀请函？本场无法返回报菜名。'))action('invite')
}
$('waxSeal').onclick=()=>{
 if(room?.phase!=='invitation'||$('waxSeal').disabled)return
 $('waxSeal').disabled=true
 $('invitation').classList.add('opening')
 openLetterTimer=setTimeout(()=>{
  if(room?.phase!=='invitation')return
  show('sealedPost',false);show('letter',true)
  $(room.host?'openGrand':'letter').focus({preventScroll:true})
 },matchMedia('(prefers-reduced-motion: reduce)').matches?0:530)
}
$('openGrand').onclick=()=>{if(room?.phase==='invitation'&&room.host)action('next')}
function selectGrand(sid,round){
 if(room?.phase!=='grand'||room.round!==round||room.spectator||busy||
    mySeat().status!=='waiting'||!grandPool.includes(sid))return
 $('item'+choice)?.classList.remove('chosen')
 choice=sid;$('item'+sid)?.classList.add('chosen')
 $('modal').close();controls()
 const upload=$('upload'),rect=upload.getBoundingClientRect()
 if(rect.top<60||rect.bottom>innerHeight)upload.scrollIntoView({block:'center'})
 upload.focus({preventScroll:true})
}
function pickGrand(){
 if(room?.phase!=='grand'||room.spectator||mySeat().status!=='waiting'||busy)return
 const round=room.round,body=modal(classLabel()+' · 选择从者','grand')
 const search=el('input')
 search.type='search';search.placeholder='按从者名或图鉴编号查找'
 search.setAttribute('aria-label',search.placeholder)
 const grid=el('div',undefined,'grandGrid'),stars=el('div',undefined,'grandStars')
 stars.setAttribute('role','group');stars.setAttribute('aria-label','按从者星级筛选')
 const ownedStars=new Set(grandPool.map(sid=>DB[sid].rarity))
 let rarity=null
 for(const n of [null,1,2,3,4,5,...(ownedStars.has(0)?[0]:[])]){
  const button=el('button',n===null?'全部':n+'★')
  button.disabled=n!==null&&!ownedStars.has(n)
  button.setAttribute('aria-label',n===null?'全部星级':n+' 星'+(button.disabled?'，本席无可选从者':''))
  button.onclick=()=>{rarity=n;filter()}
  button.value=n===null?'':String(n)
  stars.append(button)
 }
 body.append(el('p','本席持有 '+grandPool.length+' 骑 · 1～5 星均可选'),search,stars,grid)
 function filter(){
  const q=search.value.trim().toLowerCase(),items=document.createDocumentFragment()
  for(const b of stars.children)b.setAttribute('aria-pressed',b.value===String(rarity??''))
  for(const sid of grandPool){
   const a=DB[sid],u=me.units[sid]
   if(rarity!==null&&a.rarity!==rarity)continue
   if(q&&!(a.name+' '+String(a.no).padStart(3,'0')).toLowerCase().includes(q))continue
   const pick=el('button',undefined,'grandPick')
   pick.setAttribute('aria-pressed',sid===choice)
   pick.title=a.name+' · '+a.rarity+' 星 · Lv.'+u.lv+' · 宝 '+u.np+' · 羁绊 '+u.bond
   const label=(subClasses[a.cls]?subClasses[a.cls]+' · ':'')+a.name
   pick.append(icon(sid,u),el('b',label),el('small',(u.grand?'戴冠 · ':'')+'宝 '+u.np+' · Lv.'+u.lv))
   pick.onclick=()=>selectGrand(sid,round)
   items.append(pick)
  }
  if(!items.childElementCount)items.append(el('p','没找到对应从者'))
  grid.replaceChildren(items);grid.scrollTop=0
 }
 search.oninput=filter;filter()
}
$('chooseGrand').onclick=pickGrand
$('help').onclick=()=>{
 const body=modal('报菜名怎么玩？','help')
 for(let s of [
 '打开邀请链接，或在「加入房间」选择「参观位」并输入 8 位邀请码，即可观战。观众无需验证 QQ，不占参与席位，只能看展示台和本轮已揭晓的卡片。',
 '开房或上场可用本人 QQ 验证后选择已绑定的账号，也可用哔哩哔哩 App 扫码读取国服图鉴。扫码无需绑定 QQ，请在手机上确认应用和账号，再核对角色后入座。只与信任的人分享邀请码。',
 '入座后按座号排列，开局前点「换座」可选择空位。房主开始后默认每 8 秒切换一骑，无需等待全员回应。房主可提前切换或暂停，恢复后重新计时 8 秒。最后一骑结束后停在邀请函，戴冠战由房主手动推进。',
 '以房主区服为准，按图鉴编号只报五星。点击上传会揭晓当前从者，没有时显示小表情。跳过不公开持有情况。',
 '上方展示台全房可见。你上传时，只有自己会看到完整动画和听到音效。其他人会看到你的座位翻牌，点击卡片可查看本轮详情。',
 '详细卡片展示等级、宝具、主动和追加技能。短横线表示未开启，问号表示数据未读到。点「切换总览」可以缩小卡片。',
 '羁绊石按等级点亮，每五级一组。仅展示在账号或仓库中查到的对应羁绊礼装。未显示礼装时，可以点开卡片查看读取情况。',
 '「有卡秒传」在页面打开时立即上传持有的从者。「3 秒自动上传」由服务器计时，切到后台仍会公开本轮结果，未持有也会显示。两项都关闭即可全程手动。',
 '测试房只有你和 25 名模拟御主。机器人分批翻牌，最后 4 人等到第 3 秒自动上传。普通房间最多 50 人。',
 '最后一骑结束后，房主发出戴冠战邀请函。也可以点「戴冠战邀请函」提前结束报菜名。点火漆拆信，由房主开启第一席。',
 '戴冠战依次展示剑、弓、枪、骑、术、杀、狂、额外Ⅰ、额外Ⅱ。每席从自己仓库手选一骑，1～5 星均可选，无需已戴冠。★ 表示从者星级，宝表示宝具等级，皇冠只标记实际戴冠的从者。此环节暂停自动上传。',
 '选好后点「上传」封存，也可以跳过。全员回应后自动翻牌。房主也可以点「立即揭晓」，未回应的人只跳过本席，保留座位。揭晓后由房主切换到下一席。',
 '房主点「本场回放」查看已公开的翻牌，回放不会让全房换轮。报菜名按回应顺序播放，戴冠战只记录揭晓后的结果。中途跳过不会公开仓库内容。',
 '结束后在原浏览器点「本机回放」，可选整场、单个环节或当前一轮导出无声 WebM 视频。视频会显示游戏昵称。共用电脑请在导出后删除本机场次。',
 '完整仓库只在本场使用。房间空闲 2 小时或创建满 12 小时失效。回放保存在房主本机，清除网站数据、换浏览器或关闭无痕窗口后可能无法找回。'
 ])body.append(el('p',s))
}
function chooseSeat(){
 if(room?.phase!=='lobby'||room.spectator)return
 const refreshing=$('modal').open&&modalKind==='pick'
 const body=refreshing?$('modalBody'):modal('选择座位','pick')
 const grid=refreshing?body.querySelector('.seatPicker'):el('div',undefined,'seatPicker')
 if(!refreshing)body.append(el('p'),grid)
 body.firstChild.textContent='你在 '+seatNo(room.seat)+' 号座。点击空位换座，灰色座位已有人。'
 for(const a of room.seats){
  const btn=refreshing?grid.children[a.seat-1]:el('button',seatNo(a.seat))
  btn.disabled=a.status!=='empty'
  if(a.seat===room.seat)btn.setAttribute('aria-current','true')
  else btn.removeAttribute('aria-current')
  btn.title=seatNo(a.seat)+' 号 · '+(btn.disabled?a.name:'空座')
  btn.setAttribute('aria-label',btn.title)
  if(refreshing)continue
  btn.id='pick'+a.seat
  btn.onclick=()=>{
   if(!busy&&room?.phase==='lobby'){
    $('modal').close()
    action('seat',{seat:a.seat})
   }
  }
  grid.append(btn)
 }
}
$('pick').onclick=chooseSeat
function showMember(){
 let body=modal('御主管理 · '+members().length+' / 50','members')
 body.append(el('p',room.phase==='lobby'?'关闭窗口，点「换座」即可选择空位。':'开局后座位固定。'))
 for(let a of members()){
  let line=el('div',undefined,'row')
  if(room.phase==='grand')line.append(el('small',a.status==='waiting'?'待选择':a.forcedSkip?'本席未选':'已回应'))
  line.append(el('b',seatNo(a.seat)),el('span',a.name+' · Lv.'+a.lv),el('small',a.seat===room.hostSeat?'房主':a.seat===room.seat?'自己':''))
  if(room.host&&a.seat!==room.seat){
   let remove=el('button','移出','quiet')
   remove.onclick=()=>{
    let version=room.version
    if(confirm('移出 '+a.name+'？本场将无法再加入。'))action('kick',{seat:a.seat,version})
   }
   line.append(el('span','','spacer'),remove)
  }
  body.append(line)
 }
}
$('manage').onclick=showMember
function details(sid,u,title){
 const a=DB[sid],body=modal(title||a.name,'unit')
 const head=el('div',undefined,'unitHead')
 const intro=el('div')
 intro.append(el('small','No. '+String(a.no).padStart(3,'0')+'　'+a.rarity+' 星'),el('h2',a.name))
 if(u)intro.append(bondMeter(u.bond))
 head.append(icon(sid,u),intro)
 body.append(head)
 if(!u){body.append(el('p','未持有'));return}
 for(const [key,value] of [['等级','Lv.'+u.lv+(u.grand?' · 戴冠':'')],['宝具',u.np],['主动技能',u.sk.join(' / ')],['追加技能',u.ap.join(' / ')]]){
  let d=el('div',undefined,'row')
  d.append(el('small',key),el('div','','spacer'),el('b',value));body.append(d)
 }
 if(u.sk.includes('?')||u.ap.includes('?'))body.append(el('small','问号表示本次未读到该项技能等级。','unread'))
 const ceList=el('section',undefined,'ceList'),owned=heldBonds(sid,u)
 ceList.append(el('b','羁绊礼装'))
 if(owned.length){
  for(const ce of owned)ceList.append(bondCard(ce))
 }else{
  ceList.append(el('small',!a.bondCes?.length?'暂缺对应礼装资料。':
   !Array.isArray(u.bondCes)?'本次未能确认礼装持有情况。':'账号和仓库中未查到对应礼装。'))
 }
 body.append(ceList)
 if(!title&&room?.phase==='grand'&&!room.spectator&&mySeat().status==='waiting'&&grandPool.includes(sid)){
  const round=room.round,pick=el('button','选为本席从者','primary wide')
  pick.onclick=()=>selectGrand(sid,round)
  body.append(pick)
 }
}
function renderWarehouse(){
 let q=$('search').value.trim().toLowerCase(),star=$('stars').value,own=$('ownership').value
 let frag=document.createDocumentFragment(),n=0
 for(let sid of inventory){
  const a=DB[sid],u=me.units[sid]
  if(star!==''&&+star!==a.rarity||own==='yes'&&!u||own==='no'&&u)continue
  if(q&&!a.name.toLowerCase().includes(q)&&!String(a.no).padStart(3,'0').includes(q))continue
  let cell=el('button',undefined,u?'':'unowned')
  cell.id='item'+sid;cell.classList.toggle('chosen',(room.phase==='grand'?choice:room.svtId)===sid)
  cell.append(icon(sid,u),el('label',a.name),el('small',a.rarity+'★ · '+(u?'宝 '+u.np+' · Lv.'+u.lv:'未持有')))
  cell.onclick=()=>details(sid,u)
  frag.append(cell);n++
 }
 if(!n)frag.append(el('p','未找到从者'))
 $('inventory').replaceChildren(frag);$('inventory').scrollTop=0
 txt('owned','仅自己可见　'+inventory.filter(i=>me.units[i]).length+' / '+inventory.length+' 骑')
}
$('stars').onchange=$('ownership').onchange=$('search').oninput=renderWarehouse
for(let o of $('stars').options)if(o.value){o.value=o.textContent;o.textContent+=' 星'}
function place(a,lobby,flip,frame=room){
 let mine=a.seat===frame.seat,u=a.unit
 let b=el('button',undefined,'place '+a.status+(mine?' mine':''))
 if(frame===room)b.id='seat'+a.seat
 const seat=seatNo(a.seat),host=a.seat===frame.hostSeat
 if(host)b.classList.add('host')
 const label=el('small',seat,'seatNo')
 if(host)label.append(el('span',' · 房主','hostLabel'))
 if(mine)label.append(el('span',' · 我','meLabel'))
 b.append(label)
 if(flip&&(!mine||frame.phase==='grand')&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
  b.classList.add('flip')
  b.addEventListener('animationend',()=>b.classList.remove('flip'),{once:true})
 }
 if(lobby){
  b.append(el('strong',a.name),el('small','Lv.'+a.lv,'masterLv'))
  b.title=seat+' 号 · '+a.name+' · Lv.'+a.lv
  b.onclick=mine?chooseSeat:()=>toast(b.title)
 }else{
  if(u){
   b.classList.toggle('triple',u.grand&&u.lv===120&&u.np===5)
   const stats=el('div',undefined,'details')
   const core=el('b')
   core.append(el('span','Lv.'+u.lv,'level'),el('span','宝 '+u.np,'np'))
   const sid=a.svtId||frame.svtId
   if(a.svtId)stats.append(el('span',DB[sid].name,'choiceName'))
   stats.append(core)
   for(const [kind,caption,values] of [['skills','主动',u.sk],['append','追加',u.ap]]){
    const line=el('div',undefined,kind)
    line.append(el('span',caption))
    for(const value of values)line.append(el('i',String(value)))
    stats.append(line)
   }
   stats.append(bondMeter(u.bond))
   b.append(icon(sid,u,frame.phase==='grand'),stats)
   const ces=heldBonds(sid,u)
   if(ces.length)b.append(bondCard(ces[0]))
   b.onclick=()=>details(sid,u,a.name)
  }else if(a.status==='locked')b.append(el('div','✦','seal'),el('small','已封存','state'))
  else if(frame.phase==='grand'&&a.status==='waiting'){
   b.append(el('div','◇','seal'),el('small','待选择','state'))
   if(mine)b.onclick=pickGrand
  }else if(a.status==='missing')b.append(el('div','😭','missing'),el('small','未持有','state'))
  else b.append(el('div',a.status==='skipped'?'−':'✦','seal'),el('small',a.forcedSkip?'本席未选':a.status==='skipped'?'已跳过':'待上传','state'))
  b.append(el('strong',a.name))
  b.title=seat+' 号 · '+a.name+(mine?'（我）':'')+(host?'（房主）':'')+' · '+(u?'Lv.'+u.lv+' · 宝 '+u.np+' · 羁绊 '+u.bond+'，点击查看详情':b.querySelector('.state').textContent)
  const ce=b.querySelector('.bondCe')
  if(a.svtId)b.title+=' · '+DB[a.svtId].name+' · '+DB[a.svtId].rarity+' 星'
  if(ce)b.title+=' · '+ce.title
  b.setAttribute('aria-label',b.title)
 }
 return b
}
// Each breakpoint lists the largest group suited to one row, two rows, etc.
// Double-width grid tracks allow even and odd rows to share the same centre.
const limits=[
 [519,[3,6,9,12,20,24,28,40,45,50]],
 [760,[4,8,12,20,25,36,42,50]],
 [980,[5,10,15,24,35,42,50]],
 [Infinity,[6,12,18,32,50]]
]
const shortPhone=matchMedia('(max-width: 519px) and (max-height: 779px)')
let overview=false
try{overview=sessionStorage.getItem('grey.roll.layout')==='overview'}catch{}
$('layoutToggle').onclick=()=>{
 overview=!overview
 try{sessionStorage.setItem('grey.roll.layout',overview?'overview':'detail')}catch{}
 boardLayout()
 $('board').scrollTop=0
}
const detailLimits=[[379,2],[519,3],[760,4],[980,5],[1012,6],[1152,7],[1291,8],[1430,9],[Infinity,10]]
function boardLayout(){
 const board=$('board'),n=board.childElementCount
 if(!room||!n)return
 const width=window.innerWidth
 const [,breaks]=limits.find(([max])=>width<=max)
 let lines=breaks.findIndex(max=>n<=max)+1
 // Prefer a complete rectangle if it fits one row fewer without tiny cards.
 if(lines>=4&&n%lines&&n%(lines-1)===0&&n/(lines-1)<=(width<=519?4:width<=980?6:8))lines--
 const playing=room.phase==='playing'||room.phase==='grand'
 const detailed=playing&&!overview
 if(detailed){
  const [,maxCols]=detailLimits.find(([max])=>width<=max)
  lines=Math.max(lines,Math.ceil(n/maxCols))
 }
 const cols=Math.ceil(n/lines),extra=n%lines
 const compact=playing&&overview
 board.classList.toggle('detailed',detailed)
 $('layoutToggle').textContent=overview?'切换详细':'切换总览'
 board.classList.toggle('compact',compact)
 board.classList.toggle('medium',compact&&(width<=980?cols<=4&&lines<=5:cols<=6&&lines<=3))
 board.classList.toggle('pairRows',compact&&lines===2)
 $('room').classList.toggle('crowded',compact||detailed&&lines>1||!playing&&n>12)
 board.style.setProperty('--cols',cols)
 board.style.setProperty('--lines',lines)
 let index=0
 for(let line=0;line<lines;line++){
  const size=Math.floor(n/lines)+(line<extra?1:0)
  for(let j=0;j<size;j++){
   const node=board.children[index++]
   node.style.gridColumn=(1+cols-size+j*2)+' / span 2'
   node.style.gridRow=line+1
  }
 }
}
for(const [max] of detailLimits.slice(0,-1))matchMedia('(max-width: '+max+'px)').addEventListener('change',boardLayout)
shortPhone.addEventListener('change',boardLayout)
function finishGame(s){
 const key=session,save=window.RollReplay?.finish(s,key)
 // Keep the existing tab session until the last round is committed. If the
 // host refreshes while syncing, the ended room can still supply its archive.
 disconnect(save?'房间已结束，正在核对本机回放…':'房间已结束，本场仓库已清除。',!!save)
 const n=epoch
 if(save)save.then(msg=>{
  if(storage()?.token===key.token)storage(null)
  if(n===epoch&&!auth&&!scanning)txt('message',msg)
 })
}
function update(s,initial=false){
 if(room&&s.version<=room.version)return
 if(s.phase==='ended')return finishGame(s)
 window.RollReplay?.observe(s,session)
 const invitation=s.phase==='invitation',grand=s.phase==='grand'
 let old=room,lobby=s.phase==='lobby',changed=!old||old.round!==s.round||old.phase!==s.phase
 if(changed)Reveal.stop()
 room=s
 syncPace(s,old)
 deadline=Number.isFinite(s.remainingMs)?performance.now()+s.remainingMs:0
 let list=members(),n=list.length,board=$('board')
 if(changed){
  clearTimeout(openLetterTimer);clearTimeout(clock)
  $('item'+choice)?.classList.remove('chosen')
  choice='';grandPool=[]
  if(grand&&!s.spectator){
   grandPool=inventory.filter(k=>me.units[k]&&s.grandClasses.includes(DB[k].cls))
   grandPool.sort((a,b)=>Number(me.units[b].grand)-Number(me.units[a].grand)||DB[b].rarity-DB[a].rarity||DB[a].no-DB[b].no)
  }
  if(grand)classLine($('grandTrack'),s.grandIndex)
  if(invitation){
   $('room').classList.remove('crowded')
   $('invitation').classList.remove('opening')
   show('letter',false);show('sealedPost',true);$('waxSeal').disabled=false
  }
  $('item'+old?.svtId)?.classList.remove('chosen')
  $('item'+s.svtId)?.classList.add('chosen')
  board.replaceChildren()
  board.scrollTop=0
  if($('modal').open&&(['unit','pick','grand'].includes(modalKind)||invitation||grand))$('modal').close()
  if(invitation||grand||!lobby&&scrollY>board.offsetTop)window.scrollTo(0,0)
 }
 $('room').classList.toggle('grand',grand)
 txt('roomTitle',invitation?'特别邀请':grand?'戴冠战 · 九席展示':'五星从者报菜名')
 show('invitation',invitation);show('stage',!invitation)
 show('openGrand',invitation&&s.host);show('awaitHost',invitation&&!s.host)
 show('playerActions',!s.spectator&&!invitation)
 document.querySelector('.storage').hidden=s.spectator||invitation
 document.querySelector('.switches').hidden=grand||invitation
 show('grandTrack',grand);show('classMark',grand)
 if(!grand||s.spectator)show('chooseGrand',false)
 show('grandShortcut',s.host&&s.phase==='playing'&&s.round<s.total)
 let card=DB[s.svtId]
 txt('region',(s.region==='JP'?'日服':'国服')+'图鉴　·　'+(s.practice?'测试房 '+n+' 人（模拟 '+list.filter(a=>a.bot).length+'）':'参与 '+n+' / 50 人'))
 show('share',!s.practice&&!s.spectator)
 txt('pin',s.code);txt('exit',s.spectator?'退出观战':s.host?'结束房间':'离开房间')
 if(invitation){
  if($('modal').open&&modalKind==='members')showMember()
  controls();return
 }
 if(grand){
  txt('count','第 '+s.grandIndex+' / 9 席'+(s.complete?'　·　已揭晓':''))
  txt('subject',classLabel())
  txt('classMark',$('grandTrack').children[s.grandIndex-1].textContent)
 }else{
  txt('count',lobby?'准备大厅　·　仅报五星 '+s.total+' 骑':'第 '+s.round+' / '+s.total+' 骑　·　No. '+String(card.no).padStart(3,'0'))
  txt('subject',lobby?'已入座的御主':card.name)
 }
 if(card&&changed){const tile=icon(s.svtId);tile.id='current';$('current').replaceWith(tile)}
 show('current',!!card)
 txt('responses',lobby?(s.spectator?'等待房主开始':'我的座位　'+seatNo(s.seat)+' 号'):'持有 '+list.filter(a=>a.status==='uploaded').length+'　已回应 '+list.filter(a=>a.status!=='waiting').length+' / '+n)
 show('pick',lobby&&!s.spectator)
 show('layoutToggle',!lobby)
 txt('advance',lobby?'开始报菜名　→':grand?s.grandIndex===9?'结束本场':'下一职阶　→':s.round===s.total?'发出邀请函　→':'下一骑　→')
 show('advance',s.host&&(!grand||s.complete))
 show('reveal',s.host&&grand&&!s.complete)
 txt('instruction',lobby?(s.spectator?'开局后自动同步翻牌。':s.practice?'点「开始报菜名」后，模拟玩家会分批翻牌。':'开局前点「换座」选择空位。'):
  (s.timedCount?'3 秒自动上传 '+s.timedCount+' 人　·　':'')+'点已翻开的卡片查看详情。')
 show('legend',!lobby)
 if(grand){
  const responded=list.filter(a=>a.status!=='waiting').length
  const missed=list.filter(a=>a.forcedSkip).length
  const results='已展示 '+list.filter(a=>a.unit).length+' 骑　·　'+(missed?'未选 '+missed+' 人':'已回应 '+n+' / '+n)
  txt('responses',s.complete?results:'已封存 '+responded+' / '+n)
  txt('instruction',s.complete?(missed?'未选的御主已跳过本席，座位保留。':'本席已揭晓，点卡片查看详情。')+(s.host?'':'等待房主继续。'):
   (s.spectator?'':'请手选一骑并上传，或跳过。')+'全员回应后自动翻牌。'+(s.canReveal?'也可以点「立即揭晓」。':''))
  if($('modal').open&&modalKind==='waiting'){
   if(s.complete)$('modal').close()
   else showWaiting(list.filter(a=>a.status==='waiting'))
  }
  if(s.complete&&$('modal').open&&(modalKind==='grand'||modalKind==='unit'&&!old?.complete))$('modal').close()
  if(s.complete&&!s.spectator&&mySeat().forcedSkip&&choice){
   $('item'+choice)?.classList.remove('chosen')
   choice=''
  }
 }
 board.classList.toggle('playing',!lobby)
 let ownArrival=null
 const relayout=changed||n!==board.childElementCount||list.some((a,j)=>board.children[j].id!=='seat'+a.seat)
 for(let node of [...board.children])if(s.seats[Number(node.id.slice(4))-1].status==='empty')node.remove()
 for(let [j,a] of list.entries()){
  let prev=old?.seats[a.seat-1],node=$('seat'+a.seat)
  // A response cannot change again until the host advances the round.
  if(node&&s.seat===old.seat&&old.hostSeat===s.hostSeat&&prev.seq===a.seq&&prev.status===a.status&&prev.name===a.name&&prev.lv===a.lv)continue
  const arrived=!initial&&!document.hidden&&a.seq>0&&(changed||prev?.seq!==a.seq)&&['uploaded','missing'].includes(a.status)
  if(!grand&&arrived&&a.seat===s.seat)ownArrival=a
  node?.remove()
  const next=place(a,lobby,arrived&&(grand||a.seat!==s.seat))
  if(!relayout){
   next.style.gridColumn=node.style.gridColumn
   next.style.gridRow=node.style.gridRow
  }
  board.insertBefore(next,board.children[j]||null)
 }
 if(relayout)boardLayout()
 if($('modal').open&&modalKind==='members')showMember()
 if($('modal').open&&modalKind==='pick')chooseSeat()
 if(grand&&s.complete&&!initial&&(changed||!old.complete)&&!document.hidden){
  if(modalKind==='members'&&$('modal').open)$('modal').close()
  if(scrollY>$('stage').offsetTop)window.scrollTo(0,$('stage').offsetTop)
  Reveal.celebrate(classLabel())
 }
 if(ownArrival){
  // In a long room the local reveal must still land in a visible seat.
  const target=$('seat'+s.seat),rect=target.getBoundingClientRect()
  if(rect.bottom>document.querySelector('.actions').getBoundingClientRect().top||
     rect.top<document.querySelector('.stageHead').getBoundingClientRect().bottom){
   target.scrollIntoView({block:'center',behavior:'instant'})
  }
  Reveal.show(ownArrival,card.icon,s.round,s.seat)
 }
 controls();autoSend()
}
async function boot(){
 let hash=location.hash.slice(1).toUpperCase()
 $('practice').checked=!hash&&new URLSearchParams(location.search).get('practice')==='25'
 if(/^[A-Z2-9]{8}$/.test(hash))$('invite').value=hash
 mode(!$('practice').checked,!$('practice').checked)
 let r=await fetch('catalog.json',{cache:'no-store'})
 if(!r.ok)throw Error()
 DB=await r.json()
 if(window.RollReplay)RollReplay.init()
 else toast('回放组件加载失败，请在开房前刷新页面。')
 mode(joining,watching)
 let watched
 try{watched=sessionStorage.getItem('grey.roll.watch')}catch{}
 if(hash&&watched===hash&&invite()===hash)return spectate()
 let key=storage()
 if(key?.token&&!$('practice').checked&&(!hash||key.code===hash))return enter(key)
 txt('connection','准备就绪')
}
boot().catch(()=>txt('message','图鉴加载失败，请刷新页面重试。'))
