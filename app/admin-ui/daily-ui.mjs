export function setupDaily({api,toast}){
  const $=id=>document.getElementById(id);let group='',value=null,version=0;
  async function load(id){
    group=id;const token=++version;
    const result=await api('/api/daily/'+encodeURIComponent(id));if(token!==version)return;
    value=result;$('daily-enabled').checked=result.enabled;$('daily-subscribed').checked=result.subscribed;$('daily-time').value=result.send_at;
    $('daily-state').textContent=`24小时已采集 ${result.messages_24h} 条，其中不@机器人的消息 ${result.ordinary_24h} 条。${result.status?' 最近任务：'+result.status:''}`;
  }
  $('daily-save').onclick=async()=>{
    if(!value||!$('daily-time').reportValidity())return;const b=$('daily-save');b.disabled=true;
    try{await api('/api/daily/'+encodeURIComponent(group),{enabled:$('daily-enabled').checked,subscribed:$('daily-subscribed').checked,send_at:$('daily-time').value,revision:value.revision});await load(group);toast('日报设置已保存');}catch(e){toast(e.message);}finally{b.disabled=false;}
  };
  return load;
}
