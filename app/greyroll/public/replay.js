'use strict';
// Public flips only. Seat credentials stay in the existing live session.
// A separate key per round makes saving a 50-seat room independent of its length.
window.RollReplay=(()=>{
 let connection,live=null,last=null,selected=null,frames=[],index=0,timer=0,busy=null,request=0
 const dialog=document.getElementById('replayDialog')
 const range=id=>IDBKeyRange.bound([id,0],[id,Number.MAX_SAFE_INTEGER])
 const memory=new Map()
 const localError='本机存储不可用或空间不足。请在关闭页面前导出，刷新后可能丢失。'
 function openDB(){
  if(!connection)connection=new Promise((resolve,reject)=>{
   const op=indexedDB.open('grey.roll.replays',1)
   op.onupgradeneeded=()=>{
    op.result.createObjectStore('games',{keyPath:'id'})
    op.result.createObjectStore('frames',{keyPath:['gameId','round']})
   }
   op.onsuccess=()=>{
    op.result.onversionchange=()=>{op.result.close();connection=null}
    resolve(op.result)
   }
   op.onerror=op.onblocked=()=>reject(Error(localError))
  })
  return connection
 }
 async function dbRun(mode,fn){
  const db=await openDB()
  return new Promise((resolve,reject)=>{
   const tx=db.transaction(['frames','games'],mode)
   tx.onabort=()=>reject(tx.error||Error(localError))
   const result=fn(tx.objectStore('frames'),tx.objectStore('games'))
   tx.oncomplete=()=>resolve(result?.result)
  })
 }
 function gameInfo(r){
  return {id:r.id,started:r.started,updated:r.updated,region:r.region,practice:r.practice,
   host:r.host,count:r.map.size,total:r.total,ended:r.ended}
 }
 function makeGame(s){
  const now=Date.now()
  return {id:s.replayId,host:s.seats.find(a=>a.seat===s.hostSeat)?.name||'房主',region:s.region,
   practice:s.practice,started:now,updated:now,map:new Map(),total:s.replayCount,ended:false,
   closed:0,queue:Promise.resolve(),pending:false,failed:false,issue:false}
 }
 function status(r){
  if(r===live){
   txt('roomReplay',r.failed?'回放未保存':r.issue?'回放待同步':'本场回放'+(r.map.size?' · '+r.map.size:''))
   $('roomReplay').classList.toggle('saveIssue',r.failed||r.issue)
  }
  if(selected===r&&dialog.open){
   show('replaySync',r.updated>selectedAt||r.issue)
   txt('replayNotice',r.failed?localError:r.issue?'部分轮次尚未同步，请检查连接后更新。':
    r===live?'回放不影响现场，自动上传设置仍生效。':'仅保存在当前浏览器。视频和数据中含参与者的游戏昵称。')
  }
 }
 // Never write state objects containing invitation codes, session tokens or private rosters.
 function projected(s){
  const frame={phase:s.phase,round:s.round,version:s.version,region:s.region,hostSeat:s.hostSeat,
   total:s.total,svtId:s.svtId,practice:s.practice,timedCount:s.timedCount,
   seats:s.seats.filter(a=>a.status!=='empty')}
  if(s.phase==='grand')Object.assign(frame,{complete:true,grandIndex:s.grandIndex,grandClasses:s.grandClasses})
  return frame
 }
 function merge(r,batch,authoritative=false){
  const changed=[]
  for(const f of batch){
   if(!(f.phase==='playing'||f.phase==='grand'&&f.complete)||f.seats.some(a=>a.status==='locked'))continue
   const prev=r.map.get(f.round)
   if(prev&&(prev.version>f.version||(!authoritative&&prev.version===f.version)))continue
   r.map.set(f.round,f);changed.push(f)
  }
  if(changed.length)r.updated=Date.now()
  status(r)
  if(!r.map.size)return Promise.resolve()
  // Serialize writes within a tab. Version checks also protect against an older
  // host tab still finishing an asynchronous write after a reconnection.
  r.queue=r.queue.then(async()=>{
   const info=gameInfo(r)
   await dbRun('readwrite',(items,games)=>{
    const old=games.get(r.id)
    old.onsuccess=()=>{
     const before=old.result
     if(before){
      info.started=Math.min(before.started,info.started)
      info.ended||=before.ended
      info.total=Math.max(info.total,before.total)
      info.count=Math.max(info.count,before.count)
      info.updated=Math.max(info.updated,before.updated)
     }
     games.put(info)
    }
    for(const f of changed){
     const check=items.get([r.id,f.round])
     check.onsuccess=()=>{
      if(!check.result||check.result.version<f.version||authoritative&&check.result.version===f.version)
       items.put({...f,gameId:r.id})
     }
    }
   })
   r.started=info.started
  }).catch(()=>{
   if(!r.failed)toast(localError)
   r.failed=true;memory.set(r.id,r);status(r)
  })
  return r.queue
 }
 // Live updates are written immediately. On reconnect or advance we also ask
 // the server for authoritative closed rounds in case polling missed a flip.
 function sync(r,key){
  r.pending=true
  if(r.job)return r.job
  const {code,token}=key
  r.job=(async()=>{
   try{
    while(r.pending){
     r.pending=false
     const before=r.round
     let after=r.closed,page
     do{
      page=await post('api/replay',{code,token,after})
      if(page.id!==r.id||!Array.isArray(page.frames)||page.more&&!page.frames.length)throw Error()
      await merge(r,page.frames,true)
      for(const f of page.frames){
       if(f.round<=after)throw Error()
       if(f.round<before)r.closed=f.round
       after=f.round
      }
     }while(page.more)
    }
    r.issue=r.map.size<r.total
   }catch{r.issue=true}
   finally{r.job=null;status(r)}
  })()
  return r.job
 }
 function observe(s,key){
  show('replays',false)
  show('roomReplay',!!s.host&&!!s.replayId)
  if(!s.host||!s.replayId)return
  if(live?.id!==s.replayId)live=makeGame(s)
  const r=live,transition=r.round!==s.round
  r.round=s.round;r.total=s.replayCount
  if(s.phase==='playing'||s.phase==='grand'&&s.complete)merge(r,[projected(s)])
  if(s.replayCount&&(transition||r.issue||s.phase==='grand'&&s.complete))sync(r,key)
  status(r)
 }
 function finish(s,key){
  if(!s.host||!s.replayId||!s.replayCount)return
  const r=live?.id===s.replayId?live:makeGame(s)
  last=r;r.round=s.round;r.total=s.replayCount;r.ended=true
  return (async()=>{
   await sync(r,key)
   if(r.issue){await pause(750);await sync(r,key)}
   await merge(r,[])
   if(r.failed)return localError
   if(r.issue)return '已保存 '+r.map.size+' / '+r.total+' 轮，部分轮次未能同步。'
   return '本场已结束，已保存 '+r.map.size+' 轮。点「本机回放」查看或导出视频。'
  })()
 }
 function leave(){
  live=null
  show('roomReplay',false);show('replays',true)
 }
 function stop(){
  clearTimeout(timer);timer=0;txt('replayPlay','播放')
 }
 function resetExport(){
  const a=$('replayDownload')
  if(a.hasAttribute('href'))URL.revokeObjectURL(a.href)
  a.removeAttribute('href');a.hidden=true
  txt('replayVideoStatus','')
 }
 function clear(){
  stop();resetExport();request++
  $('replayBoard').replaceChildren();$('replayGames').replaceChildren()
  $('replayRound').replaceChildren()
  txt('replayNotice','');selected=null;frames=[]
 }
 function openPanel(view){
  show('replayLibrary',!view);show('replayView',view);show('replayBack',view)
  dialog.classList.toggle('viewer',view)
  if(!dialog.open)dialog.showModal()
 }
 const when=t=>new Date(t).toLocaleString('zh-CN',{hour12:false})
 async function library(){
  if(busy)return
  clear();openPanel(false);txt('replayTitle','本机回放')
  const n=request,list=$('replayGames'),games=new Map()
  txt('replayGames','正在读取…')
  if(last){await last.job;await last.queue}
  try{
   for(const info of await dbRun('readonly',(_,g)=>g.getAll()))games.set(info.id,info)
  }catch{if(n===request)txt('replayNotice',localError)}
  if(n!==request)return
  for(const r of [live,last,...memory.values()])if(r?.map.size)games.set(r.id,gameInfo(r))
  list.replaceChildren()
  if(!games.size)list.append(el('p','这里还没有回放。创建房间后，第一轮报菜名开始时自动记录。'))
  for(const info of [...games.values()].sort((a,b)=>b.updated-a.updated)){
   const row=el('div',undefined,'replayRow')
   const item=el('button',undefined,'replayItem')
   const current=[live,last,memory.get(info.id)].find(r=>r?.id===info.id)
   const title=(info.practice?'测试房 · ':'')+(info.region==='JP'?'日服':'国服')+' · '+info.host
   const tag=info.id===live?.id?'进行中':current?.failed?'临时保留':info.count<info.total?'部分保存':info.ended?'已结束':'已录制'
   item.append(el('b',title),el('small',when(info.started)+'　·　'+tag),el('strong',info.count+' 轮　›'))
   item.onclick=async()=>{
    if(current)return view(current)
    try{
     const saved=await dbRun('readonly',items=>items.getAll(range(info.id)))
     if(n===request)view({...info,map:new Map(saved.map(f=>[f.round,f]))})
    }catch{if(n===request)txt('replayNotice','读取失败，请稍后重试。')}
   }
   row.append(item)
   if(info.id!==live?.id){
    const remove=el('button','删除','quiet')
    remove.onclick=async()=>{
     if(!confirm('永久删除 '+when(info.started)+' 的本机回放？已下载的文件不受影响。'))return
     try{
      if(current){await current.job;await current.queue}
      await dbRun('readwrite',(items,games)=>{items.delete(range(info.id));games.delete(info.id)})
      if(last?.id===info.id)last=null
      memory.delete(info.id)
      if(n===request)library()
     }catch{txt('replayNotice','删除失败，请检查浏览器存储。')}
    }
    row.append(remove)
   }
   list.append(row)
  }
 }

 let selectedAt=0,compact=false
 function title(f){
  if(f.phase==='grand')return '戴冠战　'+classes[f.grandIndex-1]+'　·　第 '+f.grandIndex+' 席'
  return '第 '+f.round+' 骑　'+(DB[f.svtId]?.name||'图鉴已更新')
 }
 function view(r){
  if(busy)return
  clear()
  if(!r.map.size){toast('本场暂无已公开的轮次。');return}
  selected=r;selectedAt=r.updated
  frames=[...r.map.values()].sort((a,b)=>a.round-b.round)
  compact=frames.some(f=>f.seats.length>(innerWidth<=760?4:9))
  openPanel(true)
  txt('replayTitle',r.practice?'测试房回放':(r.region==='JP'?'日服':'国服')+' · '+r.host)
  frames.forEach((f,i)=>$('replayRound').add(new Option(title(f),String(i))))
  $('replaySeek').max=frames.length
  $('replayScope').value='all'
  for(const op of $('replayScope').options)
   op.disabled=!['current','all'].includes(op.value)&&!frames.some(f=>f.phase===op.value)
  draw(0);status(r)
 }
 function layout(){
  const board=$('replayBoard'),n=board.childElementCount
  if(!n)return
  board.classList.toggle('overview',compact)
  txt('replayLayout',compact?'详细':'总览')
  const [,sizes]=limits.find(([width])=>innerWidth<=width)
  const rows=compact?(sizes.findIndex(max=>n<=max)+1||Math.ceil(n/10)):
   Math.ceil(n/Math.max(1,Math.floor((board.clientWidth-8)/138)))
  const cols=Math.ceil(n/rows)
  board.style.setProperty('--rows',rows)
  board.style.setProperty('--columns',cols)
 }
 function seconds(){return +$('replaySeconds').value}
 function subset(){
  const scope=$('replayScope').value
  return scope==='current'?[frames[index]]:scope==='all'?frames:frames.filter(f=>f.phase===scope)
 }
 function duration(){
  const n=subset().length,t=n*seconds()
  txt('replayDuration',n+' 轮 · '+Math.floor(t/60)+' 分 '+t%60+' 秒')
 }
 function draw(i,animate=false){
  if(!frames.length||busy)return
  index=Math.min(Math.max(i,0),frames.length-1)
  const f=frames[index],grand=f.phase==='grand',board=$('replayBoard')
  const seats=[...f.seats,...(f.replaced||[])]
  const count=seats.filter(a=>a.unit).length
  const order=Math.max(1,...seats.map(a=>a.seq))
  txt('replayStats',(grand?'展示 ':'持有 ')+count+' / '+seats.length+' 人'+(f.timedCount?'　自动 '+f.timedCount+' 人':''))
  $('replayRound').value=String(index)
  $('replaySeek').value=index+1
  $('replayPrev').disabled=!index
  $('replayNext').disabled=index===frames.length-1
  txt('replayIndex',(index+1)+' / '+frames.length)
  const group=document.createDocumentFragment()
  for(const a of seats){
   const sid=a.svtId||f.svtId
   const flip=animate&&a.seq>0
   let card
   if(a.unit&&!DB[sid]){
    card=el('div',undefined,'place')
    card.append(el('b',a.name),el('small','暂无该从者资料'))
   }else card=place(a,false,flip,f)
   if(card.classList.contains('flip')){
    card.style.animationDelay=(grand?0:(a.seq-1)/order*seconds()*.44)+'s'
    card.style.animationFillMode='backwards'
   }
   if(a.status==='waiting')card.querySelector('.state').textContent='未回应'
   const tag=a.left?'已离场':a.timed?'自动':!grand&&a.seq?'第 '+a.seq+' 位':''
   const label=card.querySelector('.seatNo')
   if(tag)label?.append(el('span',' · '+tag))
   if(label)label.dataset.seat=seatNo(a.seat)
   if(card.onclick){
    const inspect=card.onclick
    card.onclick=()=>{stop();inspect()}
   }
   group.append(card)
  }
  board.classList.toggle('replayGrand',grand)
  board.replaceChildren(group);layout();board.scrollTop=0
  if($('replayScope').value==='current')resetExport()
  duration()
 }
 function seek(i){stop();draw(i,true)}
 function play(i){
  draw(i,true)
  txt('replayPlay','暂停')
  timer=setTimeout(()=>index<frames.length-1?play(index+1):stop(),seconds()*1000)
 }
 function fileName(){
  const t=new Date(selected.started)
  return '青石_'+[t.getFullYear(),t.getMonth()+1,t.getDate(),t.getHours(),t.getMinutes(),t.getSeconds()].map(seatNo).join('-')
 }
 function backup(){
  const data={schema:'greyroll-1',started:selected.started,frames:frames.map(({gameId,...f})=>f)}
  const link=el('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}))
  link.download=fileName()+'_公开翻牌.json'
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),60000)
 }
 async function video(){
  if(busy){busy.abort();return}
  stop();resetExport()
  const chosen=subset(),bar=$('replayProgress')
  const controller=busy=new AbortController()
  const controls=[...dialog.querySelectorAll('button:not(#replayExport),input,select')].filter(b=>!b.disabled)
  for(const b of controls)b.disabled=true
  txt('replayExport','取消导出')
  bar.hidden=false;bar.value=0
  const onProgress=p=>{
   bar.value=p
   txt('replayVideoStatus','正在生成无声视频 '+Math.floor(p*100)+'%　·　请保持页面打开')
  }
  onProgress(0)
  try{
   if(!window.RollVideo)throw Error('未能载入视频组件，请稍后重新打开本机回放。')
   const blob=await RollVideo.export({frames:chosen,catalog:DB,seconds:seconds(),signal:controller.signal,onProgress})
   if(controller.signal.aborted)throw new DOMException('取消','AbortError')
   const a=$('replayDownload')
   const type={playing:'报菜名',grand:'戴冠战',all:'整场',current:'第'+(index+1)+'轮'}[$('replayScope').value]
   a.download=fileName()+'_'+type+'.webm'
   a.href=URL.createObjectURL(blob);a.hidden=false;a.click()
   txt('replayVideoStatus','已生成 '+chosen.length+' 轮 · '+(blob.size/1048576).toFixed(1)+' MB · WebM 无声视频。如未自动下载，请点「重新下载视频」。')
  }catch(e){
   txt('replayVideoStatus',e.name==='AbortError'?'已取消导出，回放仍保留。':'导出失败。'+e.message+' 可尝试只导出一个环节，或先保存数据。')
  }finally{
   busy=null;bar.hidden=true
   for(const b of controls)b.disabled=false
   txt('replayExport','导出视频')
  }
 }
 function init(){
  $('replays').disabled=false
  window.addEventListener('resize',()=>{if(dialog.open&&frames.length)layout()})
  $('replayLayout').onclick=()=>{compact=!compact;layout();$('replayBoard').scrollTop=0}
  $('replays').onclick=$('replayBack').onclick=library
  $('roomReplay').onclick=async()=>{
   const r=live
   if(!r?.total)return toast('从第一轮开始自动保存已公开的翻牌。')
   if(!r.map.size||r.issue)await sync(r,session)
   if(live===r)view(r)
  }
  $('replaySync').onclick=async()=>{
   const r=selected
   if(r===live)await sync(r,session)
   if(selected===r&&dialog.open)view(r)
  }
  $('replayClose').onclick=()=>dialog.close()
  dialog.oncancel=e=>{if(busy)e.preventDefault()}
  dialog.onclose=clear
  $('replaySeek').oninput=()=>seek(+$('replaySeek').value-1)
  $('replayRound').onchange=()=>seek(+$('replayRound').value)
  $('replayNext').onclick=()=>seek(index+1)
  $('replayPrev').onclick=()=>seek(index-1)
  $('replayPlay').onclick=()=>timer?stop():play(index===frames.length-1?0:index)
  $('replaySeconds').onchange=()=>{stop();duration();resetExport()}
  $('replayScope').onchange=()=>{duration();resetExport()}
  $('replayExport').onclick=video
  $('replayBackup').onclick=backup
 }
 return {init,observe,finish,leave}
})()
