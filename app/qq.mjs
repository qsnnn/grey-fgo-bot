
import { createServer } from 'node:http';
import { createPrivateKey, createPublicKey, sign, verify } from 'node:crypto';
import { readFile } from 'node:fs/promises';

const origin = 'https://api.bot.qq.com';
const json = { 'Content-Type': 'application/json' };

export function qqApi(appId, clientSecret, fetcher = fetch) {
  let credential;
  let pending;
  async function request(path, body, headers = {}) {
    const response = await fetcher(origin + path, {
      method: 'POST', headers: { ...json, ...headers }, body: JSON.stringify(body),
      signal: AbortSignal.timeout(path.endsWith('/files') ? 20000 : 8000),
    });
    const result = await response.json().catch(() => null);
    const code = String(result?.code ?? '');
    if (!response.ok || (/^\d{1,10}$/.test(code) && Number(code) !== 0)) {
      throw new Error('QQ OpenAPI HTTP ' + response.status + (/^\d{1,10}$/.test(code) ? '，QQ 错误码 ' + code : ''));
    }
    if (!result) throw new Error('QQ OpenAPI 返回无法解析。');
    return result;
  }
  async function token() {
    if (credential?.until > Date.now()) return credential.value;
    pending ??= request('/app/getAppAccessToken', { appId, clientSecret }).then(result => {
      if (!result.access_token) throw new Error('QQ OpenAPI 未返回 Access Token');
      credential = { value: result.access_token, until: Date.now() + (Number(result.expires_in) - 60) * 1000 };
      return credential.value;
    }).finally(() => { pending = undefined; });
    return pending;
  }
  return async (event, reply, { proactive = false, sequence = 1 } = {}) => {
    const { group_openid, id } = event.d;
    const headers = { Authorization: 'QQBot ' + await token(), 'X-Union-Appid': appId };
    const group = '/v2/groups/' + encodeURIComponent(group_openid);
    if (!reply.image) {
      return await request(group + '/messages', {
        ...(reply.markdown === true ? {msg_type: 2,markdown:{content:reply.text}} : {msg_type:0,content:reply.text}),
        ...(proactive ? {} : { msg_id: id, msg_seq: sequence }),
      }, headers);
      return;
    }
    if (reply.image) {
      let media;
      try {
        const file_data = (await readFile(reply.image)).toString('base64');
        media = await request(group + '/files', { file_type: 1, file_data, srv_send_msg: false }, headers);
        if (typeof media.file_info !== 'string' || !media.file_info) throw new Error('未返回 file_info');
      } catch (error) {
        throw new Error('图片上传失败：' + (error.message.match(/QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?|未返回 file_info/)?.[0] ?? error.name));
      }
      try {
        await request(group + '/messages', {
          msg_type: 7, ...(proactive ? {} : { msg_id: id, msg_seq: sequence }),
          content: reply.text, media: { file_info: media.file_info },
        }, headers);
      } catch (error) {
        throw new Error('图片发送失败：' + (error.message.match(/QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?/)?.[0] ?? error.name));
      }
    }
  };
}

export function qqKeys(secret) {
  const bytes = Buffer.from(secret);
  if (!bytes.length) throw new Error('请设置 QQ_APP_SECRET。');
  const seed = Buffer.alloc(32);
  seed.fill(bytes);
  const prefix = Buffer.from('302e020100300506032b657004220420', 'hex');
  const key = createPrivateKey({ key: Buffer.concat([prefix, seed]), format: 'der', type: 'pkcs8' });
  return { key, publicKey: createPublicKey(key) };
}

export function qqServer({ appId, secret, allowedGroup, handle, send, report = console.error }) {
  const { key, publicKey } = qqKeys(secret);
  const seen = new Map();
  return createServer(async (req, res) => {
    if (req.method !== 'POST' || req.url !== '/qq') return res.writeHead(404).end();
    if (req.headers['x-bot-appid'] !== appId) return res.writeHead(403).end();
    try {
      const parts = [];
      let size = 0;
      for await (const part of req) {
        size += part.length;
        if (size > 65536) return res.writeHead(413).end();
        parts.push(part);
      }
      const raw = Buffer.concat(parts);
      const event = JSON.parse(raw.toString('utf8'));
      if (event?.op === 13) {
        const { event_ts, plain_token } = event.d ?? {};
        if (!/^\d{10,13}$/.test(event_ts) || typeof plain_token !== 'string' ||
            !/^[A-Za-z0-9_-]{1,128}$/.test(plain_token)) return res.writeHead(400).end();
        const signature = sign(null, Buffer.from(event_ts + plain_token), key).toString('hex');
        return res.writeHead(200, json).end(JSON.stringify({ plain_token, signature }));
      }
      const signature = req.headers['x-signature-ed25519'];
      const stamp = req.headers['x-signature-timestamp'];
      if (!/^[\da-f]{128}$/i.test(signature) || !/^\d{10}$/.test(stamp) ||
          Math.abs(Date.now() - Number(stamp) * 1000) > 300000 ||
          !verify(null, Buffer.concat([Buffer.from(stamp), raw]), publicKey, Buffer.from(signature, 'hex'))) {
        return res.writeHead(403).end();
      }
      if (event?.op !== 0 || event.t !== 'GROUP_AT_MESSAGE_CREATE') return res.writeHead(200).end();
      if (allowedGroup && event.d?.group_openid !== allowedGroup) return res.writeHead(200).end();
      const id = JSON.stringify([event.d?.group_openid, event.d?.id]);
      const now = Date.now();
      for (const [key, time] of seen) {
        if (time > now - 600000) break;
        seen.delete(key);
      }
      if (seen.has(id)) return res.writeHead(200).end();
      seen.set(id, now);
      Promise.resolve().then(() => handle(event)).then(reply => {
        if (reply) return send(event, reply);
      }).catch(error => report(error.message));
      return res.writeHead(200).end();
    } catch {
      if (!res.headersSent) res.writeHead(400).end();
    }
  });
}
