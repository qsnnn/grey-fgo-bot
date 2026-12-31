import {readFile} from 'node:fs/promises';
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath} from 'node:url';
import {qqApi} from './qq.mjs';
try{
  let raw='';for await(const c of process.stdin){raw+=c;if(raw.length>2000)throw Error('input');}
  const {job_id,group,reply_id}=JSON.parse(raw);
  if(!Number.isInteger(job_id)||job_id<1||!/^[A-Za-z0-9_-]{16,128}$/.test(group))throw Error('job');
  const db=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/admin/group-daily.sqlite',import.meta.url)),{readOnly:true});
  const policy=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/group-policy.sqlite',import.meta.url)),{readOnly:true});
  try{
    const groupPolicy=policy.prepare('SELECT enabled,features FROM groups WHERE id=?').get(group);
    if(!db.prepare("SELECT 1 FROM jobs j JOIN settings s ON s.group_id=j.group_id WHERE j.id=? AND j.group_id=? AND j.status='running' AND s.enabled=1").get(job_id,group)||!groupPolicy?.enabled||JSON.parse(groupPolicy.features).daily===false)throw Error('日报已关闭或任务无效');
  }finally{db.close();policy.close();}
  const cfg=JSON.parse((await readFile(new URL('./data/astrbot/runtime/data/cmd_config.json',import.meta.url),'utf8')).replace(/^\uFEFF/,''));
  const p=cfg.platform.find(x=>x.type==='qq_official'&&x.id==='food_fgo_qq'&&x.enable);if(!p)throw Error('QQ平台不可用');
  const sender=qqApi(p.appid,p.secret,(url,options)=>fetch(url.endsWith('/app/getAppAccessToken')?'https://bots.qq.com/app/getAppAccessToken':url,options));
  await sender({d:{group_openid:group,id:reply_id}},{image:new URL('./data/temp/group-daily/'+job_id+'.png',import.meta.url),text:''},{proactive:!reply_id,sequence:2});
  console.log('sent');
}catch(error){console.error(error.message.match(/QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?|日报已关闭或任务无效|QQ平台不可用/)?.[0]||'日报图片发送未确认成功');process.exitCode=1;}
