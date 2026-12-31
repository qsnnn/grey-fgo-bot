import {setupDaily} from './daily-ui.mjs';
import {setupFriendReminders} from './friend-reminders-ui.mjs';
import {mergeSnapshot,StateEventDecoder} from './admin-sync.mjs';
let key=sessionStorage.getItem('qs-admin-key')||'',state=null,selected=sessionStorage.getItem('qs-admin-group'),dirty=false;
const $=id=>document.getElementById(id);
if(location.hash.startsWith('#key=')){key=decodeURIComponent(location.hash.slice(5));history.replaceState(null,'',location.pathname);sessionStorage.setItem('qs-admin-key',key);}
function toast(message){$('toast').textContent=message;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),4500);}
async function api(path,body){const base=location.pathname.startsWith('/admin/')?'/admin':'';const r=await fetch(base+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+key,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});const v=await r.json();if(!r.ok)throw Error(v.error||'请求失败');return v;}

const bindingInput=$('binding-uid'),bindingRows=$('binding-rows');
bindingInput.oninput=()=>bindingRows.replaceChildren();
$('binding-find').onclick=async()=>{
  const uid=bindingInput.value.trim();
  bindingRows.textContent='查询中…';
  try {
    const {rows}=await api('/api/bindings/find',{uid});
    if(bindingInput.value.trim()!==uid)return;
    bindingRows.textContent=rows.length?'匹配 '+rows.length+' 条，请核对身份和验证时间（北京时间）。':'未找到该 UID 的绑定。';
    for(const row of rows){
      const line=document.createElement('p'),button=document.createElement('button');
      const label=[row.label,row.server,row.default?'默认':'非默认','QQ '+row.qq,'最近验证 '+row.verified,'记录 '+row.token.slice(0,8)].join(' · ');
      line.textContent=label+'  ';
      button.textContent='解绑此条';
      button.onclick=async()=>{
        if(bindingInput.value.trim()!==uid)return;
        const confirm=prompt(label+'\n仅删除这条云端绑定及保存的登录信息，无法撤销。默认账号删除后将顺延。\n请再次输入游戏 UID '+uid+' 确认。');
        if(confirm===null)return;
        if(confirm!==uid)return toast('UID 不匹配，已取消');
        button.disabled=true;
        try{
          await api('/api/bindings/remove',{uid,token:row.token,confirm});
          toast('该条绑定已解除');
          if(bindingInput.value.trim()===uid)$('binding-find').click();
        }catch(e){toast(e.message);button.disabled=false}
      };
      line.append(button);bindingRows.append(line);
    }
  }catch(e){bindingRows.textContent=e.message}
};

function markDirty(){dirty=true;$('dirty').textContent='有修改，保存后生效';}
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function renderGroups(){const list=$('groups');list.replaceChildren();for(const group of state.groups){const b=el('button',undefined,'group'+(selected===group.id?' active':''));b.append(el('div',group.label),el('span',group.enabled?'已开启':'未开启'));b.onclick=()=>{if(dirty&&!confirm('当前修改尚未保存，是否放弃？'))return;selected=group.id;sessionStorage.setItem('qs-admin-group',selected);dirty=false;renderGroups();renderGroup();};list.append(b);}$('group-count').textContent=state.groups.length+' 个群';}
function renderGroup(){const group=state.groups.find(g=>g.id===selected);$('group-settings').hidden=!group;$('group-enabled').disabled=!group;if(!group)return;loadDaily(group.id).catch(e=>toast(e.message));$('group-title').textContent=group.label;$('group-label').value=group.label;$('group-id').textContent='QQ 群标识：'+group.id;$('group-enabled').checked=group.enabled;$('dirty').textContent='无待保存修改';const reminder=group.reminder||{enabled:false,interval_days:3};$('reminder-enabled').checked=reminder.enabled;$('reminder-days').value=reminder.interval_days;const fmt=t=>t?new Date(t*1000).toLocaleString():'暂无';$('reminder-state').textContent=`下次发送：${fmt(reminder.next_at)} · 上次成功：${fmt(reminder.last_sent)}${reminder.status?' · '+reminder.status:''}`;const container=$('permissions');container.replaceChildren();for(const [category,title] of Object.entries(state.categories)){const section=el('section',undefined,'permission'),top=el('div',undefined,'permission-title'),label=el('label',undefined,'toggle'),toggle=el('input');toggle.type='checkbox';toggle.checked=group.features[category]!==false;toggle.dataset.feature=category;label.append(toggle,el('span',title));top.append(label);const commands=el('div',undefined,'commands');for(const [id,command]of Object.entries(state.commands).filter(([,c])=>c.category===category)){const l=el('label'),input=el('input');input.type='checkbox';input.dataset.command=id;input.checked=group.commands[id]!==false;input.onchange=markDirty;l.append(input,el('span',command.label));commands.append(l);}function update(){commands.classList.toggle('disabled',!toggle.checked);for(const input of commands.querySelectorAll('input'))input.disabled=!toggle.checked;}toggle.onchange=()=>{update();markDirty();};update();section.append(top,commands);container.append(section);}}
const names={capacity:'接单上限（执行中和排队中）',api:'国服接口请求',render:'统计长图生成',bridge:'美食 / FGO 查询',qr:'临时扫码会话'};
function renderLimits(){const container=$('limits');container.replaceChildren();for(const [id,name]of Object.entries(names)){const card=el('div',undefined,'limit'),label=el('label',name),input=el('input');if(id==='capacity')card.style.gridColumn='1 / -1';input.type='number';input.min=1;input.max=state.max_limits[id];input.value=state.limits[id];input.dataset.limit=id;input.setAttribute('aria-label',id==='capacity'?name:name+'并发数');label.append(input);const load=el('div','状态载入中','load');load.id='load-'+id;card.append(label,load);container.append(card);}renderMetrics(state.metrics);}
function renderMetrics(metrics){for(const kind of Object.keys(names)){const m=metrics.find(m=>m.kind===kind),node=$('load-'+kind);if(kind==='capacity'){if(node)node.textContent='全群共享 · 1～2000 个任务';continue;}if(node)node.textContent=!m||Date.now()/1000-m.updated>120?'当前无活动任务':`运行 ${m.running} · 排队 ${m.waiting}`;}}
const loadDaily=setupDaily({api,toast});
const loadFriendReminders=setupFriendReminders({api,toast});
async function refresh(){try{state=await api('/api/state');$('login').hidden=true;$('console').hidden=false;if(!state.groups.some(g=>g.id===selected))selected=state.groups[0]?.id;renderGroups();renderGroup();renderLimits();dirty=false;startEvents();await loadFriendReminders(state.groups);}catch(e){stopEvents();$('login').hidden=false;$('console').hidden=true;toast(e.message);}}
$('login-button').onclick=()=>{key=$('key').value.trim();sessionStorage.setItem('qs-admin-key',key);refresh();};$('refresh').onclick=()=>{if(!dirty||confirm('放弃未保存修改并刷新？'))refresh();};$('reminder-enabled').onchange=markDirty;$('reminder-days').oninput=markDirty;$('group-label').oninput=markDirty;$('group-enabled').onchange=markDirty;$('reset').onclick=()=>{dirty=false;renderGroup();};
$('save').onclick=async()=>{if(!selected||!$('reminder-days').reportValidity())return;const b=$('save');b.disabled=true;try{const g=state.groups.find(g=>g.id===selected),features={},commands={};for(const input of document.querySelectorAll('[data-feature]'))features[input.dataset.feature]=input.checked;for(const input of document.querySelectorAll('[data-command]'))commands[input.dataset.command]=input.checked;await api('/api/groups/'+encodeURIComponent(selected),{label:$('group-label').value,enabled:$('group-enabled').checked,features,commands,revision:g.revision,reminder:{enabled:$('reminder-enabled').checked,interval_days:Number($('reminder-days').value)}});await refresh();toast('本群设置已保存，即时生效');}catch(e){toast(e.message);}finally{b.disabled=false;}};
$('save-limits').onclick=async()=>{const b=$('save-limits');b.disabled=true;try{const value={};for(const input of document.querySelectorAll('[data-limit]')){if(!input.reportValidity())return;value[input.dataset.limit]=Number(input.value);}await api('/api/limits',value);state.limits=value;toast('并发设置已保存，后续任务按新上限调度');}catch(e){toast(e.message);}finally{b.disabled=false;}};
function applySnapshot(v){const before=state.groups.find(g=>g.id===selected),previousGroups=JSON.stringify(state.groups);state=mergeSnapshot(state,v,selected,dirty);if(!state.groups.some(g=>g.id===selected)){selected=state.groups[0]?.id;dirty=false;}if(previousGroups!==JSON.stringify(state.groups))renderGroups();if(!dirty&&JSON.stringify(before)!==JSON.stringify(state.groups.find(g=>g.id===selected)))renderGroup();renderMetrics(v.metrics);}
let liveController=null,liveKey='',retryTimer=null,retryDelay=1000;
function stopEvents(){liveController?.abort();liveController=null;clearTimeout(retryTimer);retryTimer=null;}
function startEvents(){
  if(liveController&&liveKey===key)return;
  stopEvents();liveKey=key;
  const controller=new AbortController();liveController=controller;
  (async()=>{
    try{
      const base=location.pathname.startsWith('/admin/')?'/admin':'';
      const response=await fetch(base+'/api/events',{headers:{Authorization:'Bearer '+key},signal:controller.signal,cache:'no-store'});
      if(response.status===401||response.status===403){stopEvents();$('login').hidden=false;$('console').hidden=true;toast('请输入有效的管理员密钥');return;}
      if(!response.ok||!response.body)throw Error('状态连接暂时不可用');
      $('metrics-note').textContent='实时连接 · 有变化时更新';retryDelay=1000;
      const reader=response.body.getReader(),decoder=new StateEventDecoder();
      while(true){const part=await reader.read();if(part.done)break;for(const value of decoder.push(part.value))applySnapshot(value);}
    }catch(error){if(controller.signal.aborted)return;}
    if(liveController===controller){liveController=null;$('metrics-note').textContent='连接中断，正在重连';retryTimer=setTimeout(startEvents,retryDelay);retryDelay=Math.min(30000,retryDelay*2);}
  })();
}
window.addEventListener('beforeunload',stopEvents);
refresh();
