export function setupFriendReminders({api,toast}){
  const $=id=>document.getElementById(id);
  let data=null,groups=[],selected='',currentQQ='';
  const option=(value,text)=>{const o=document.createElement('option');o.value=value;o.textContent=text;return o;};
  function render(){
    const a=data?.accounts.find(a=>a.id===selected),r=data?.rules.find(r=>r.id===selected);
    $('fr-editor').hidden=!a;
    if(!a){$('fr-status').textContent=data?.message||'请先输入QQ号查询，再选择该QQ的绑定账号。';return;}
    $('fr-enabled').checked=!!r?.enabled;
    $('fr-time1').value=r?.times[0]||'12:00';$('fr-time2').value=r?.times[1]||'';
    $('fr-threshold').value=r?.threshold||13;
    $('fr-group').replaceChildren(option('','选择目标群'));
    for(const g of groups)$('fr-group').append(option(g.id,g.label+(g.enabled?'':'（群已关闭）')));
    $('fr-group').value=r?.group_id||'';
    $('fr-members').value=(r?.members||[]).map(m=>m.uid+' '+m.qq).join('\n');
    $('fr-status').textContent=r?`状态：${r.status||'已保存'} · 最近检查：${r.last_checked?new Date(r.last_checked*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'}):'暂无'}`:'尚未配置，默认关闭。';
    const body=$('fr-links');body.replaceChildren();
    for(const m of r?.members||[]){
      const tr=document.createElement('tr');
      for(const text of [m.uid,m.qq,m.confirmed?'管理员已关联':(m.expires*1000<Date.now()?'已过期，保存可重新生成':'待管理员关联'),m.confirmed?'—':'关联提醒 '+m.confirmation+' @目标成员']){
        const td=document.createElement('td');td.textContent=text;tr.append(td);
      }
      body.append(tr);
    }
    $('fr-preview-result').textContent='';
  }
  function displayLookup(result){
    data=result;
    if(!data.accounts.some(a=>a.id===selected))selected=data.accounts[0]?.id||'';
    $('fr-account').replaceChildren();
    for(const a of data.accounts)$('fr-account').append(option(a.id,`${a.label} · ${a.server==='ios'?'国服 iOS':'国服安卓'} · UID ${a.uid}`));
    $('fr-account').value=selected;$('fr-account-wrapper').hidden=!data.accounts.length;
    $('fr-qq-registration').hidden=!data.registration;
    $('fr-qq-registration').textContent=data.registration?data.message+'\n\n'+data.registration.command:'';
    render();
  }
  async function lookup(){
    const qq=$('fr-qq').value.trim();
    if(!/^[1-9]\d{4,11}$/.test(qq))throw Error('请输入有效QQ号');
    const result=await api('/api/friend-reminders/lookup',{qq});
    if($('fr-qq').value.trim()!==qq)return;
    currentQQ=qq;displayLookup(result);
  }
  async function load(newGroups){
    if(newGroups)groups=newGroups;
    if(currentQQ&&$('fr-qq').value.trim()===currentQQ)return lookup();
    displayLookup(await api('/api/friend-reminders'));
  }
  $('fr-qq').oninput=()=>{currentQQ='';selected='';displayLookup({accounts:[],rules:[]});};
  $('fr-lookup').onclick=async()=>{const b=$('fr-lookup');b.disabled=true;try{await lookup();}catch(e){toast(e.message);}finally{b.disabled=false;}};
  $('fr-qq').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('fr-lookup').click();}};
  $('fr-account').onchange=()=>{selected=$('fr-account').value;render();};
  $('fr-reload').onclick=()=>load().catch(e=>toast(e.message));
  $('fr-save').onclick=async()=>{
    const b=$('fr-save');b.disabled=true;
    try{
      if(!$('fr-time1').reportValidity()||!$('fr-threshold').reportValidity()||!$('fr-group').reportValidity())return;
      const members=$('fr-members').value.split('\n').map(s=>s.trim()).filter(Boolean).map(s=>{
        const v=s.split(/[\s,，]+/);if(v.length!==2)throw Error('每行只填写“好友UID QQ号”，用空格分隔');return {uid:v[0],qq:v[1]};
      });
      const rule=data.rules.find(r=>r.id===selected);
      data=await api('/api/friend-reminders',{qq:currentQQ,id:selected,group_id:$('fr-group').value,enabled:$('fr-enabled').checked,
        times:[$('fr-time1').value,$('fr-time2').value].filter(Boolean),threshold:Number($('fr-threshold').value),revision:rule?.revision??-1,members});
      render();toast('账号提醒设置已保存；由管理员关联目标成员，无需本人确认');
    }catch(e){toast(e.message);}finally{b.disabled=false;}
  };
  $('fr-preview').onclick=async()=>{
    const b=$('fr-preview');b.disabled=true;$('fr-preview-result').textContent='正在读取已保存账号的好友快照，仅预览…';
    try{
      const r=await api('/api/friend-reminders/preview',{qq:currentQQ,id:selected});
      $('fr-preview-result').textContent=[r.message,r.capture_time?'取数时间：'+r.capture_time:'',...r.matches.map(m=>`QQ ${m.qq} · UID ${m.uid} · ${m.last_login}（${m.ago}）`),r.matches.length?'': '符合提醒条件：0人'].filter(Boolean).join('\n');
    }catch(e){$('fr-preview-result').textContent=e.message;}finally{b.disabled=false;}
  };
  return load;
}
