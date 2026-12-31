import {readFile} from 'node:fs/promises';
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath} from 'node:url';
import {qqApi} from './qq.mjs';
try{
 let raw='';for await(const chunk of process.stdin){raw+=chunk;if(raw.length>12000)throw Error('payload');}
 const {id,text,kind='tree'}=JSON.parse(raw);
 if(!['tree','online'].includes(kind))throw Error('payload');
 const online=kind==='online';
 if(!(online?/^[1-9][0-9]{0,14}$/:/^[a-f0-9]{8,12}$/).test(id)||typeof text!=='string'||!text||text.length>3000)throw Error('payload');
 const db=new DatabaseSync(fileURLToPath(new URL(online?'./data/astrbot/admin/online.sqlite':'./data/astrbot/admin/tree-tasks.sqlite',import.meta.url)),{readOnly:true});
 const job=db.prepare(online?"SELECT owner,grp AS group_id FROM plans WHERE id=? AND state IN ('done','paused') AND alert=-1 AND total>0 AND EXISTS(SELECT 1 FROM switches WHERE id=1 AND enabled=1)":"SELECT owner,group_id FROM tasks WHERE id=? AND status IN ('running','done','error','missed')").get(id);db.close();
 if(!job||!/^[A-Za-z0-9_-]{16,128}$/.test(job.owner)||!/^[A-Za-z0-9_-]{16,128}$/.test(job.group_id))throw Error('task');
 const policy=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/group-policy.sqlite',import.meta.url)),{readOnly:true});
 const group=policy.prepare('SELECT enabled,features,commands FROM groups WHERE id=?').get(job.group_id);policy.close();
 if(!group?.enabled||JSON.parse(group.features)[online?'binding':'exchange']===false||JSON.parse(group.commands)[online?'accounts_list':'exchange_all']===false)throw Error('disabled');
 const cfg=JSON.parse((await readFile(new URL('./data/astrbot/runtime/data/cmd_config.json',import.meta.url),'utf8')).replace(/^\uFEFF/,''));
 const p=cfg.platform.find(p=>p.type==='qq_official'&&p.id==='food_fgo_qq'&&p.enable);if(!p)throw Error('platform');
 const send=qqApi(p.appid,p.secret,(url,options)=>fetch(url.endsWith('/app/getAppAccessToken')?'https://bots.qq.com/app/getAppAccessToken':url,options));
 const safe=text.replace(/[<&>]/g,c=>({'<':'＜','>':'＞','&':'＆'}[c]));
 await send({d:{group_openid:job.group_id}},{text:`<qqbot-at-user id="${job.owner}" />\n${safe}`,markdown:true},{proactive:true});
}catch(error){console.error(error.message.match(/QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?/)?.[0]||'定时结果推送未确认');process.exitCode=1;}
