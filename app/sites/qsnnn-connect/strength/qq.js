'use strict';
(()=>{
 if(location.protocol==='file:')return;
 const originError='浏览器未能验证网页来源，无需重新绑定。请用系统浏览器打开强度分析页再试。';
 let session=null,epoch=0,timer,expiry,accounts=[],selected,loading=false,expires=0,polling=false;
 const status=(message,error=false)=>{
   $('qqStatus').textContent=message;
   $('qqStatus').dataset.error=String(error);
   if(message===originError){
     const link=document.createElement('a');
     link.href=official;link.rel='noopener noreferrer';link.target='_blank';
     link.textContent=official;link.className='link';
     $('qqStatus').append(document.createElement('br'),link);
   }
 };
 async function api(path,body={},token=session){
   const timeout=body.resume&&!body.qq?6000:20000;
   const r=await fetch('/api/strength/'+path,{method:'POST',cache:'no-store',credentials:'same-origin',
     mode:'same-origin',referrerPolicy:'strict-origin',redirect:'error',
     headers:{'Content-Type':'application/json'},body:JSON.stringify({...token,...body}),
     keepalive:path==='close',signal:AbortSignal.timeout?.(timeout)});
   if(r.status===429)throw Error('请求频繁，请稍后再试。');
   if(!r.headers.get('content-type')?.includes('application/json'))throw Error('服务暂不可用，请稍后再试。');
   const value=await r.json();
   // Use the server clock even when a phone's date or time is inaccurate.
   if(value.expires)value.ttl=Math.min(900000,value.expires*1000-(Date.parse(r.headers.get('date'))||Date.now()));
   if(r.status===403&&value.error==='请求来源无效')throw Error(originError);
   if(r.status===410||r.status===400&&value.error?.includes('绑定链接已过期'))throw Object.assign(Error('验证已过期'),{expired:true});
   if(!r.ok)throw Error(value.error||'操作未完成，请重试。');
   return value;
 }
 function mode(qq){
   $('qqEntry').hidden=!qq;$('fileEntry').hidden=qq;
   $('useQQ').setAttribute('aria-pressed',qq);$('useFile').setAttribute('aria-pressed',!qq);
 }
 function show(step){
   for(const id of ['qqBegin','qqWait','qqReady'])$(id).hidden=step!==id;
   $('qqBack').hidden=step==='qqBegin';
   $('qqRetry').hidden=true;
 }
 function expire(){
   forget(false);status('本次验证已过期，请重新生成指令。无需重新绑定游戏账号。');
 }
 function remember(token,ttl){
   session=token;expires=Date.now()+ttl;
   clearTimeout(expiry);
   expiry=setTimeout(expire,Math.max(0,expires-Date.now()));
 }
 function forget(close=true){
   epoch++;clearTimeout(timer);clearTimeout(expiry);
   if(close&&session)api('close',{},session).catch(()=>{});
   session=null;polling=false;expires=0;accounts=[];selected=null;loading=false;
   $('qqNumber').value=$('qqCommand').textContent='';$('qqAccount').replaceChildren();
   $('qqSwitch').hidden=true;$('qqLogin').disabled=false;
   $('qqCopy').textContent='复制指令';show('qqBegin');status('');
 }
 function accountName(a){
   return a.label+' · '+({ios:'iOS',android:'安卓',jp:'日服'}[a.server])+(a.default?'（默认）':'');
 }
 function choose(d){
   show('qqReady');loading=false;$('qqCommand').textContent='';
   accounts=d.accounts||[];
   const select=$('qqAccount');
   select.replaceChildren(...accounts.map(a=>new Option(accountName(a),a.id)));
   select.value=selected?.id||accounts.find(a=>a.default)?.id||accounts[0]?.id||'';
   $('qqStart').disabled=select.disabled=!accounts.length;
   if(!accounts.length){status('这个 QQ 暂无绑定账号。请在 QQ 发送「绑定账号」完成绑定后再验证。');return}
   status(d.status==='error'?d.message:d.numberMatched?'QQ 号已核对，请选择账号。':'暂无数字 QQ 号关联记录，已按发送指令的 QQ 识别。',d.status==='error');
 }
 function failure(err){
   if(err.expired){expire();return}
   loading=false;
   status(err.message||'连接中断，请重试。',true);
   $('qqRetry').hidden=!session;
 }
 async function poll(tag,initial){
   if(tag!==epoch||!session||polling)return;
   if(Date.now()>=expires){expire();return}
   clearTimeout(timer);polling=true;
   try{
     const d=initial||await api('session');if(tag!==epoch)return;
     $('qqRetry').hidden=true;
     if(d.status==='awaiting_qq'||['queued','authenticating'].includes(d.status)){
       if(d.status==='awaiting_qq'){
         $('qqCommand').textContent='强度分析 '+d.confirmation;show('qqWait');
       }else{
         choose(d);loading=true;
         $('qqStart').disabled=$('qqAccount').disabled=true;
       }
       status(d.status==='awaiting_qq'?'等待 QQ 确认…':d.message);
       timer=setTimeout(()=>poll(tag),2200);return;
     }
     if(d.status==='complete'&&selected&&selected.id===d.accountId){
       const account=selected;
       let result;
       try{result=await api('result',{accountId:account.id})}
       catch(e){
         if(tag!==epoch)return;
         if(e.message==='统计已过期，请重新读取'){
           choose(d);status('上次统计已过期，验证仍有效。请点「读取并分析」。');return;
         }
         throw e;
       }
       if(tag!==epoch)return;
       const bytes=Uint8Array.from(atob(result.stats),c=>c.charCodeAt(0));
       const content=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
       await ready();if(tag!==epoch)return;
       const report=Luck.analyze(content,account.server==='jp'?'JP':'CN');
       choose(d);start(report);
       $('stamp').textContent=accountName(account)+'  /  '+report.stamp;
       $('qqSwitch').hidden=accounts.length<2;
       return;
     }
     choose(d);
   }catch(e){if(tag===epoch)failure(e)}
   finally{if(tag===epoch)polling=false}
 }
 async function restore(){
   const tag=++epoch;
   $('qqLogin').disabled=true;
   try{
     const d=await api('session',{resume:true});
     if(tag!==epoch)return;
     if(d.status==='none'){status('');return}
     if(d.status==='expired'){expire();return}
     remember({resumeId:d.resumeId},d.ttl);
     selected=d.accounts?.find(a=>a.id===d.accountId);
     $('qqBack').hidden=false;
     await poll(tag,d);
   }catch(e){
     if(tag!==epoch)return;
     status(e.message===originError?originError:'暂时无法恢复验证，可刷新状态或重新生成指令。',true);
     $('qqRetry').hidden=false;
   }finally{if(tag===epoch)$('qqLogin').disabled=false}
 }
 $('qqLogin').onclick=async()=>{
   const qq=$('qqNumber').value.trim();
   if(!/^[1-9][0-9]{4,11}$/.test(qq)){status('请输入 5 至 12 位 QQ 号。',true);$('qqNumber').focus();return}
   const tag=++epoch;
   $('qqLogin').disabled=true;status('正在生成指令…');
   try{
     const d=await api('login',{qq,resume:true});
     if(tag!==epoch){api('close',{},{code:d.code}).catch(()=>{});return}
     remember({code:d.code},d.ttl);$('qqNumber').value='';
     poll(tag,d);
   }catch(e){if(tag===epoch)failure(e)}
   finally{if(tag===epoch)$('qqLogin').disabled=false}
 };
 $('qqNumber').onkeydown=e=>{if(e.key==='Enter')$('qqLogin').click()};
 $('qqCopy').onclick=async()=>{
   try{await navigator.clipboard.writeText($('qqCommand').textContent);$('qqCopy').textContent='已复制'}
   catch{status('请手动复制上方指令。')}
 };
 $('qqStart').onclick=async()=>{
   if(loading)return;
   selected=accounts.find(a=>a.id===$('qqAccount').value);if(!selected)return;
   loading=true;
   const tag=++epoch;
   $('qqStart').disabled=$('qqAccount').disabled=$('qqRetry').hidden=true;
   status('正在读取 '+selected.label+' 的数据…');
   try{await api('start',{accountId:selected.id});if(tag===epoch)poll(tag)}
   catch(e){if(tag===epoch){if(e.expired){expire();return}loading=false;$('qqStart').disabled=$('qqAccount').disabled=false;status(e.message,true)}}
 };
 $('qqRetry').onclick=()=>{$('qqRetry').hidden=true;if(session)poll(epoch);else restore()};
 $('qqSwitch').onclick=()=>{reset();mode(true);selected=null;window.scrollTo(0,0)};
 $('qqBack').onclick=()=>forget();
 $('useQQ').onclick=()=>mode(true);
 $('useFile').onclick=()=>{forget();mode(false)};
 $('clear').addEventListener('click',forget);
 $('file').addEventListener('change',forget,true);
 document.addEventListener('drop',forget,true);
 // Mobile QQ may close the webview when the user goes to send the command.
 // Leave the server ticket intact. Poll only, never restart a game read.
 function foreground(){
   if(document.hidden||!session)return;
   if(Date.now()>=expires){expire();return}
   if(!$('qqWait').hidden||loading||!$('qqRetry').hidden)poll(epoch);
 }
 window.addEventListener('pagehide',()=>clearTimeout(timer));
 window.addEventListener('pageshow',foreground);
 document.addEventListener('visibilitychange',foreground);
 $('sources').hidden=false;mode(true);restore();
})();
