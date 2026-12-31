import {readFile} from 'node:fs/promises';
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
import {qqApi} from './qq.mjs';

export function reminderMessages(matches,threshold,sourceUid){
  if(!Number.isInteger(threshold)||threshold<1||threshold>168||!Array.isArray(matches)||matches.length>200)throw Error('payload');
  if(sourceUid!==undefined&&!/^\d{9,12}$/.test(sourceUid))throw Error('source');
  const source=sourceUid?'查询账号 UID '+sourceUid+'\n':'';
  const lines=matches.map(m=>{
    if(!/^\d{9,12}$/.test(m.uid)||!/^[A-Za-z0-9_-]{16,128}$/.test(m.openid)||
       !/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(m.last_login)||typeof m.ago!=='string'||!/^(?:\d+天(?:\d+小时)?|\d+小时(?:\d+分钟)?|\d+分钟)前$|^刚刚（不足1分钟）$/.test(m.ago))throw Error('member');
    return `<qqbot-at-user id="${m.openid}" />\n好友 UID ${m.uid}：${m.last_login}（${m.ago}）`;
  });
  const messages=[];
  for(let i=0;i<lines.length;i+=6)messages.push(`断签提醒：超过 ${threshold} 小时未登录\n${source}\n`+lines.slice(i,i+6).join('\n\n')+'\n\n按好友最后登录时间提醒，不代表已确认断签。');
  return messages;
}

export function mentionTestMessage(qq,openid,requestId){
  if(!/^[1-9]\d{4,11}$/.test(qq)||!/^[A-Za-z0-9_-]{16,128}$/.test(openid)||!/^[a-f0-9]{32}$/.test(requestId))throw Error('test identity');
  return `提醒接口链路测试\n<qqbot-at-user id="${openid}" />\n目标 QQ：${qq}\n测试编号：${requestId.slice(0,8)}\n本条仅测试后台提醒接口的 @ 发送链路，不是断签判断。`;
}

async function configuredSender(){
  const settings=JSON.parse((await readFile(new URL('./data/astrbot/runtime/data/cmd_config.json',import.meta.url),'utf8')).replace(/^\uFEFF/,''));
  const platforms=settings.platform.filter(p=>p.type==='qq_official'&&p.enable&&p.id==='food_fgo_qq');
  if(platforms.length!==1)throw Error('QQ平台不可用');
  const [{appid,secret}]=platforms;
  return qqApi(appid,secret,(url,options)=>fetch(url.endsWith('/app/getAppAccessToken')?'https://bots.qq.com/app/getAppAccessToken':url,options));
}

async function sendTest(input){
  const {qq,group,request_id}=input;
  if(!/^[A-Za-z0-9_-]{16,128}$/.test(group))throw Error('group');
  const reminders=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/admin/friend-reminders.sqlite',import.meta.url)),{readOnly:true});
  const policy=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/group-policy.sqlite',import.meta.url)),{readOnly:true});
  try{
    const target=reminders.prepare('SELECT owner FROM qq_identities WHERE qq=?').get(qq);
    if(!target||!policy.prepare('SELECT enabled FROM groups WHERE id=?').get(group)?.enabled)throw Error('配置已关闭或变更，取消推送');
    const text=mentionTestMessage(qq,target.owner,request_id),sender=await configuredSender();
    const result=await sender({d:{group_openid:group}},{text,markdown:true},{proactive:true});
    console.log(JSON.stringify({accepted:true,message_id:result?.id||'',request_id}));
  }finally{reminders.close();policy.close();}
}

async function main(){
  let raw='';for await(const chunk of process.stdin){raw+=chunk;if(raw.length>100000)throw Error('input');}
  const input=JSON.parse(raw);
  if(input.operation==='test_mention')return sendTest(input);
  const {id,revision,group,threshold,source_uid,matches}=input;
  if(!/^[a-f0-9]{64}$/.test(id)||!Number.isInteger(revision)||!/^[A-Za-z0-9_-]{16,128}$/.test(group))throw Error('rule');
  const messages=reminderMessages(matches,threshold,source_uid);
  const reminders=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/admin/friend-reminders.sqlite',import.meta.url)),{readOnly:true});
  const policy=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/group-policy.sqlite',import.meta.url)),{readOnly:true});
  reminders.exec('PRAGMA busy_timeout=5000');policy.exec('PRAGMA busy_timeout=5000');
  function allowed(){
    const r=reminders.prepare('SELECT * FROM rules WHERE id=? AND revision=? AND group_id=? AND enabled=1 AND threshold=?').get(id,revision,group,threshold);
    if(!r||r.uid!==source_uid||!policy.prepare('SELECT enabled FROM groups WHERE id=?').get(group)?.enabled)return false;
    return matches.every(m=>reminders.prepare('SELECT 1 FROM members WHERE rule_id=? AND uid=? AND openid=? AND qq=?').get(id,m.uid,m.openid,m.qq));
  }
  try{
    if(!allowed())throw Error('配置已关闭或变更，取消推送');
    const sender=await configuredSender();
    for(const text of messages){
      if(!allowed())throw Error('配置已关闭或变更，取消后续推送');
      await sender({d:{group_openid:group}},{text,markdown:true},{proactive:true});
    }
    console.log('sent');
  }finally{reminders.close();policy.close();}
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main().catch(error=>{
  console.error(error.message.match(/QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?|配置已关闭或变更，取消(?:后续)?推送|QQ平台不可用/)?.[0]||'提醒推送未确认成功；本时间点不自动重发');process.exitCode=1;
});
