
import { randomBytes } from 'node:crypto';
import { mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createBot } from './bot.mjs';
import { qqApi } from './qq.mjs';

const { QQ_APP_ID: appId, QQ_APP_SECRET: clientSecret, FOOD_REFERENCE_KCAL } = process.env;
if (!appId || !clientSecret) {
  console.error('请在本机配置 Test1 应用凭证。');
  process.exit(1);
}
let allowedGroup = process.env.QQ_TEST_GROUP_OPENID || null;
const code = /^[a-f0-9]{10}$/.test(process.env.QQ_TEST_CONFIRM_CODE ?? '')
  ? process.env.QQ_TEST_CONFIRM_CODE : randomBytes(5).toString('hex');
const nonce = '联调确认 ' + code;
const origin = 'https://api.bot.qq.com';
const data = new URL('data/', import.meta.url);
mkdirSync(data, { recursive: true });
const bot = createBot({
  path: fileURLToPath(new URL('qq.sqlite', data)),
  reference: FOOD_REFERENCE_KCAL ? Number(FOOD_REFERENCE_KCAL) : null,
});
const send = qqApi(appId, clientSecret);
const seen = new Map();

async function openGateway() {
  const auth = await fetch(origin + '/app/getAppAccessToken', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ appId, clientSecret }),
    signal: AbortSignal.timeout(8000),
  });
  const { access_token } = await auth.json();
  if (!auth.ok || !access_token) throw new Error('QQ 应用鉴权失败。');
  const token = 'QQBot ' + access_token;
  const response = await fetch(origin + '/gateway/bot', {
    headers: { Authorization: token, 'X-Union-Appid': appId },
    signal: AbortSignal.timeout(8000),
  });
  if (!response.ok) throw new Error('QQ 网关查询失败，HTTP ' + response.status + '。');
  const { url, shards } = await response.json();
  if (shards !== 1 || new URL(url).protocol !== 'wss:') throw new Error('QQ 网关返回了不支持的连接配置。');
  return { url, token };
}

async function handle(event) {
  const { group_openid: group, content, id } = event.d ?? {};
  if (typeof group !== 'string' || !group || typeof content !== 'string' || typeof id !== 'string' || !id) {
    console.log('收到群 @ 事件，但缺少必需字段。');
    return;
  }
  const command = content.normalize('NFKC').replace(/^(?:\s*<@!?[a-z0-9_-]+>)+/i, '').trim();
  if (!allowedGroup) {
    const submitted = command.match(/^联调确认\s*[:：]?\s*([a-f0-9\s]+)[。！!]?$/i)?.[1];
    if (submitted?.replace(/\s/g, '').toLowerCase() !== code) {
      console.log('收到群 @ 事件，测试群未绑定：确认指令或确认码未匹配。');
      return;
    }
    allowedGroup = group;
    console.log('专用测试群已确认，正在调用确认回复接口。');
    reportReply(event, { text: '测试群已确认。现在可以 @Test1 发“吃什么”或“今天吃什么”。' });
    return;
  }
  if (group !== allowedGroup) return;
  const now = Date.now();
  for (const [key, time] of seen) {
    if (time > now - 600000) break;
    seen.delete(key);
  }
  if (seen.has(id)) return;
  seen.set(id, now);
  const reply = await bot.handle({ ...event, d: { ...event.d, content: command } });
  if (reply) {
    console.log('收到已确认测试群的 @ 事件，正在调用回复接口。');
    reportReply(event, reply);
  } else {
    console.log('收到已确认测试群的 @ 事件，但未生成回复。');
  }
}

function reportReply(event, reply) {
  send(event, reply).then(() => console.log('专用测试群回复已获 QQ API 确认' + (reply.image ? '（文字和图片）' : '（文字）') + '。'))
    .catch(error => console.error('专用测试群回复失败。' +
      (error.message.match(/^(?:图片(?:上传|发送)失败：(?:QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?|未返回 file_info|[A-Za-z]+Error)|QQ OpenAPI HTTP \d{3}(?:，QQ 错误码 \d+)?)/)?.[0] ?? '')));
}

let socket;
let stopped = false;
let reconnect;
let failures = 0;
async function connect() {
  try {
    const { url, token } = await openGateway();
    if (stopped) return;
    socket = new WebSocket(url);
    const active = socket;
    let heartbeat;
    let seq = null;
    let ready = false;
    let acknowledged = true;
    const watchdog = setTimeout(() => active.close(), 18000);
    const write = payload => {
      if (active.readyState === WebSocket.OPEN) active.send(JSON.stringify(payload));
    };
    active.addEventListener('message', ({ data }) => {
      try {
        const event = JSON.parse(data);
        if (Number.isInteger(event.s)) seq = event.s;
        if (event.op === 10 && !heartbeat) {
          const interval = Number(event.d?.heartbeat_interval);
          if (!Number.isFinite(interval) || interval < 1000) return active.close();
          write({ op: 2, d: { token, intents: 1 << 25, shard: [0, 1] } });
          heartbeat = setInterval(() => {
            if (!acknowledged) return active.close();
            acknowledged = false;
            write({ op: 1, d: seq });
          }, interval);
        } else if (event.op === 11) {
          acknowledged = true;
        } else if (event.op === 7 || event.op === 9) {
          if (event.op === 9) console.error('QQ 网关拒绝会话，请检查群消息权限或其他在线实例。');
          active.close();
        } else if (event.op === 0 && event.t === 'READY') {
          clearTimeout(watchdog);
          ready = true;
          failures = 0;
          console.log('Test1 已连接 QQ 官方网关。');
          if (!allowedGroup) console.log('请只在专用测试群 @Test1 并发送：' + nonce);
        } else if (ready && event.op === 0 && event.t === 'GROUP_AT_MESSAGE_CREATE') {
          handle(event).catch(() => console.error('群 @ 事件处理失败。'));
        } else if (ready && event.op === 0 && event.t === 'GROUP_MESSAGE_CREATE' && !allowedGroup) {
          console.log('收到群全量消息事件，仍在等待群 @ 事件。');
        }
      } catch {
        console.error('QQ 网关消息处理失败。');
      }
    });
    active.addEventListener('error', () => {});
    active.addEventListener('close', ({ code }) => {
      clearTimeout(watchdog);
      clearInterval(heartbeat);
      if (!stopped) console.log('QQ 网关已断开，关闭码 ' + code + '。');
      schedule();
    });
  } catch (error) {
    console.error(error.message.startsWith('QQ ') ? error.message : '暂时无法连接 QQ 官方网关。');
    schedule();
  }
}

function schedule() {
  if (!stopped) reconnect = setTimeout(connect, Math.min(60000, 4000 * 2 ** Math.min(failures++, 4)));
}
process.once('SIGINT', () => {
  stopped = true;
  clearTimeout(reconnect);
  socket?.close();
  bot.close();
});
await connect();
