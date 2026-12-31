import { readFile, readdir, rename, unlink, writeFile } from 'node:fs/promises';
import { qqApi } from './qq.mjs';
import { DatabaseSync } from 'node:sqlite';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { prepareBiliReply, sendBiliParts } from './bili-card.mjs';
import { deliverBiliPost } from './bili-delivery.mjs';

const root = new URL('./data/bili-preview/', import.meta.url);
const config = JSON.parse(await readFile(new URL('qq-send.json', root), 'utf8'));
const policyPath = fileURLToPath(new URL('./data/astrbot/group-policy.sqlite', import.meta.url));
const subscriptions=(config.groups||[{group:config.group,since:config.since||0}]).map(g=>typeof g==='string'?{group:g,since:config.since||0}:g);
if(!subscriptions.length||subscriptions.some(g=>!/^[a-zA-Z0-9_-]{16,128}$/.test(g.group)||!Number.isFinite(g.since)))throw Error('Invalid Bili subscriptions');
function allowed(id){
  if(!existsSync(policyPath))return false;
  const policy=new DatabaseSync(policyPath,{readOnly:true});
  try{
    policy.exec('PRAGMA busy_timeout=5000');
    const group=policy.prepare('SELECT enabled,features,commands FROM groups WHERE id=?').get(id);
    return !!(group?.enabled&&JSON.parse(group.features).bili!==false&&JSON.parse(group.commands).bili_push!==false);
  }finally{policy.close();}
}
const settings = JSON.parse((await readFile(new URL(
  './data/astrbot/runtime/data/cmd_config.json', import.meta.url,
), 'utf8')).replace(/^\uFEFF/, ''));
const platforms = settings.platform.filter(p => p.type === 'qq_official' && p.enable && p.id === config.platform);
if (platforms.length !== 1 || !/^[a-zA-Z0-9_-]{16,128}$/.test(config.group)) {
  throw new Error('Expected one verified QQ robot and group.');
}
const [{ appid, secret }] = platforms;
const sender = qqApi(appid, secret, (url, options) => fetch(
  url.endsWith('/app/getAppAccessToken') ? 'https://bots.qq.com/app/getAppAccessToken' : url, options,
));
const directory = new URL('qq-queue/', root);
const ledger = new URL('qq-sent.json', root);
const delivered = new Set(JSON.parse(await readFile(ledger, 'utf8').catch(error => {
  if (error.code === 'ENOENT') return '[]';
  throw error;
})));
async function record(key) {
  delivered.add(key);
  const temporary = new URL('qq-sent.tmp.json', root);
  await writeFile(temporary, JSON.stringify([...delivered]));
  await rename(temporary, ledger);
}
const stateFile=new URL('qq-delivery-by-group.json',root);
const states=JSON.parse(await readFile(stateFile,'utf8').catch(e=>{if(e.code==='ENOENT')return '{}';throw e;}));
async function saveStates(value){const tmp=new URL('qq-delivery-by-group.tmp.json',root);await writeFile(tmp,JSON.stringify(value));await rename(tmp,stateFile);}
for (const name of (await readdir(directory)).filter(name => /^\d+\.(?:png|json)$/.test(name)).sort()) {
  const image = new URL(name, directory);
  // Also clean up a delivered card after a crash between ledger commit and unlink.
  const attachments = name.endsWith('.json') ? [
    new URL(name.replace('.json', '.card.png'), directory),
    new URL(name.replace('.json', '.media.png'), directory),
  ] : [];
  if(name.endsWith('.json')) for(const file of await readdir(directory)) {
    if(file.startsWith(name.replace('.json','.card.long-')) && /^\d+\.card\.long-\d+\.jpg$/.test(file)) attachments.push(new URL(file,directory));
  }
  const post=name.endsWith('.json')?JSON.parse(await readFile(image,'utf8')):null;
  const manifestUrl=new URL(name.replace(/\.(?:json|png)$/,'.delivery.json'),directory);
  const manifest=JSON.parse(await readFile(manifestUrl,'utf8').catch(e=>{if(e.code==='ENOENT')return '{}';throw e;}));
  const published=post?.published_epoch??(post?.published?Date.parse(post.published.replace('B 站官号动态 · ','').replace(' ','T')+':00+08:00')/1000:0);
  const targets=subscriptions.filter(g=>manifest.targets?manifest.targets.includes(g.group):published>=g.since).map(g=>g.group);
  // Queued legacy PNGs retain their original destination only.
  if(!post&&!manifest.targets&&targets.length===0)targets.push(config.group);
  const now=Date.now()/1000;
  const pending=targets.filter(g=>!(states[g+':'+name]?.status==='sent'||(g===config.group&&delivered.has(name))));
  let replyPromise;
  const complete=await deliverBiliPost({name,targets,originalGroup:config.group,legacyDelivered:delivered,states,now,allowed,
    save:saveStates,send:async (group,startPart,checkpoint)=>{
      replyPromise??=post?prepareBiliReply(post,name,directory):Promise.resolve({image,text:''});
      const reply=await replyPromise;
      await sendBiliParts(reply,startPart,async part=>{
        if(!allowed(group))throw Error('群已关闭，取消发送');
        await sender({d:{group_openid:group}},part,{proactive:true});
      },checkpoint);
    }});
  if(!complete){
    // Keep incomplete posts for a bounded seven days. Explicit QQ rejections
    // retry hourly; uncertain sends are never retried automatically.
    const {stat}=await import('node:fs/promises');
    if(now-(await stat(image)).mtimeMs/1000<7*86400)continue;
    for(const group of pending)if(states[group+':'+name]?.status!=='sent')states[group+':'+name]={...states[group+':'+name],status:'expired'};
    await saveStates(states);
  }
  await record(name);
  if(replyPromise) for(const part of (await replyPromise).parts||[]) {
    if(part.image.href!==image.href && !attachments.some(a=>a.href===part.image.href)) attachments.push(part.image);
  }
  await unlink(manifestUrl).catch(e=>{if(e.code!=='ENOENT')throw e;});
  for (const attachment of attachments) await unlink(attachment).catch(error => {
      if (error.code !== 'ENOENT') throw error;
    });
  await unlink(image);
}
