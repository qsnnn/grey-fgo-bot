import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath} from 'node:url';
import {qqApi} from './qq.mjs';

try {
  let raw=''; for await(const part of process.stdin){raw+=part;if(raw.length>1024)throw Error('input');}
  const {group}=JSON.parse(raw);
  if(typeof group!=='string'||!/^[a-zA-Z0-9_-]{16,128}$/.test(group))throw Error('group');
  const db=new DatabaseSync(fileURLToPath(new URL('./data/astrbot/group-policy.sqlite',import.meta.url)),{readOnly:true});
  let allowed;
  try {db.exec('PRAGMA busy_timeout=5000');allowed=db.prepare('SELECT g.enabled AND r.enabled AS allowed FROM groups g JOIN checkin_reminders r ON g.id=r.group_id WHERE g.id=?').get(group)?.allowed;}
  finally {db.close();}
  if(!allowed)throw Error('disabled');
  const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit'}).formatToParts(new Date());
  const month=parts.find(p=>p.type==='year').value+'-'+parts.find(p=>p.type==='month').value;
  const directory=new URL('./data/checkin-assets/',import.meta.url);
  const card=JSON.parse(await readFile(new URL('current.json',directory),'utf8'));
  if(card.month!==month || !/^\d{4}-\d{2}-[a-f0-9]{16}\.png$/.test(card.file) || !card.file.startsWith(month+'-'))throw Error('current monthly card unavailable');
  const image=new URL(card.file,directory);
  if(createHash('sha256').update(await readFile(image)).digest('hex')!==card.sha256)throw Error('card integrity');
  const settings=JSON.parse((await readFile(new URL('./data/astrbot/runtime/data/cmd_config.json',import.meta.url),'utf8')).replace(/^\uFEFF/,''));
  const platforms=settings.platform.filter(p=>p.type==='qq_official'&&p.enable&&p.id==='food_fgo_qq');
  if(platforms.length!==1)throw Error('platform');
  const [{appid,secret}]=platforms;
  const sender=qqApi(appid,secret,(url,options)=>fetch(url.endsWith('/app/getAppAccessToken')?'https://bots.qq.com/app/getAppAccessToken':url,options));
  await sender({d:{group_openid:group}}, {image,text:''},{proactive:true});
  console.log('sent');
} catch(error) {
  console.error(error.message.match(/(?:图片上传失败：|图片发送失败：)?QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?/)?.[0]||'提醒图片发送失败');
  process.exitCode=1;
}
