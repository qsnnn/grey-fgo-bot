// Self-hosted adapter for the existing binding protocol; SQLite replaces R2.
import { DatabaseSync } from 'node:sqlite';
import { randomUUID } from 'node:crypto';
import { createServer } from 'node:http';
import { lookup } from 'node:dns/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import worker from './sites/qsnnn-connect/worker/server.js';

export class SqliteBucket {
  constructor(path) {
    this.db = new DatabaseSync(path);
    this.db.exec('PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000; CREATE TABLE IF NOT EXISTS objects (key TEXT PRIMARY KEY,body TEXT NOT NULL,etag TEXT NOT NULL)');
  }
  async get(key) {
    const row=this.db.prepare('SELECT body,etag FROM objects WHERE key=?').get(key);
    return row?{etag:row.etag,json:async()=>JSON.parse(row.body)}:null;
  }
  async put(key,body,options={}) {
    const etag=randomUUID();
    if(options.onlyIf) {
      const result=this.db.prepare('UPDATE objects SET body=?,etag=? WHERE key=? AND etag=?').run(body,etag,key,options.onlyIf.etagMatches);
      return result.changes?{etag}:null;
    }
    this.db.prepare('INSERT INTO objects VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET body=excluded.body,etag=excluded.etag').run(key,body,etag);
    return {etag};
  }
  async list({prefix,limit=50}) {
    return {objects:this.db.prepare('SELECT key FROM objects WHERE substr(key,1,?)=? ORDER BY key LIMIT ?').all(prefix.length,prefix,Math.min(50,limit))};
  }
  async delete(key) {this.db.prepare('DELETE FROM objects WHERE key=?').run(key);}
  close(){this.db.close();}
}

export function makeServer({bucket,token,publicKey,origin,roomAddress=async()=> (await lookup('greyroll',{family:4})).address}) {
  if(!/^https:\/\//.test(origin) && !/^http:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?$/.test(origin)) throw Error('Configure the public HTTPS origin');
  const env={BUCKET:bucket,AGENT_TOKEN:token,PUBLIC_KEY_JWK:JSON.stringify(publicKey)};
  return createServer(async(req,res)=>{
    try {
      let raw=Buffer.alloc(0);
      for await(const chunk of req){raw=Buffer.concat([raw,chunk]);if(raw.length>(req.url==='/internal/finish'?500000:10000)){res.writeHead(413);res.end();return;}}
      // Ignore forwarded-IP headers: only the explicitly configured TLS proxy is public.
      const headers=new Headers();
      for(const [key,value] of Object.entries(req.headers)) if(typeof value==='string'&&!['cf-connecting-ip','x-forwarded-for'].includes(key))headers.set(key,value);
      const url=new URL(req.url,origin);
      if(url.origin!==new URL(origin).origin){res.writeHead(400);res.end();return;}
      // Let existing in-memory rooms finish without restarting their process.
      // Only the original room server used this internal address. The worker
      // still requires a roll-only ticket, exact account and completed result.
      if(req.method==='POST' && req.headers.host==='binding-web:6192' &&
         url.pathname==='/api/strength/result' && req.socket.remoteAddress===await roomAddress() &&
         JSON.parse(raw).preset==='greyRoll')url.pathname='/api/roll/result';
      const request=new Request(url,{method:req.method,headers,...(!['GET','HEAD'].includes(req.method)?{body:raw}:{})});
      const response=await worker.fetch(request,env);
      res.writeHead(response.status,Object.fromEntries(response.headers));
      res.end(Buffer.from(await response.arrayBuffer()));
    } catch {res.writeHead(500,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end('{"error":"绑定服务暂时不可用"}');}
  });
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  let raw='';for await(const chunk of process.stdin){raw+=chunk;if(raw.length>32000)throw Error('Configuration too large');}
  const settings=JSON.parse(raw);
  if(typeof settings.token!=='string'||settings.token.length<24)throw Error('Missing agent configuration');
  const bucket=new SqliteBucket(process.env.CONNECT_SQLITE||'/app/data/astrbot/connect/relay.sqlite');
  makeServer({bucket,token:settings.token,publicKey:settings.publicKey,origin:settings.origin})
    .listen(Number(process.env.CONNECT_PORT||6192),process.env.CONNECT_BIND||'127.0.0.1',()=>console.log('Self-hosted binding service started.'));
}
