
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createBot } from './bot.mjs';

const root = new URL('./', import.meta.url);
const id = value => (typeof value === 'string' || Number.isSafeInteger(value)) && /^[1-9]\d{0,19}$/.test(value)
  ? String(value) : null;

export function oneBotHandler({ bot, group, probe, onGroup = () => {}, now = Date.now }) {
  const recent = new Map();
  let confirmed = false;
  return event => {
    const groupId = id(event?.group_id);
    const self = id(event?.self_id);
    const sender = id(event?.user_id);
    const message = event?.message;
    if (event?.post_type !== 'message' || event.message_type !== 'group' ||
        !self || !sender || sender === self || !groupId || !Array.isArray(message) ||
        !message.some(segment => segment?.type === 'at' && id(segment.data?.qq) === self)) return null;
    const content = message.filter(segment => segment?.type === 'text' && typeof segment.data?.text === 'string')
      .map(segment => segment.data.text).join('').trim();
    if (!content) return null;
    if (probe) {
      if (!confirmed && content === probe) {
        confirmed = true;
        onGroup(groupId);
      }
      return null;
    }
    const messageId = event.message_id;
    if (groupId !== group || !Number.isSafeInteger(messageId) || messageId === 0) return null;
    const stamp = now();
    for (const [key, time] of recent) {
      if (time > stamp - 600000) break;
      recent.delete(key);
    }
    const key = sender + ':' + messageId;
    if (recent.has(key)) return null;
    const timestamp = Number.isSafeInteger(event.time) && Math.abs(event.time * 1000 - stamp) < 600000
      ? new Date(event.time * 1000).toISOString() : undefined;
    const reply = bot.handle({ op: 0, t: 'GROUP_AT_MESSAGE_CREATE', d: {
      group_openid: groupId, author: { member_openid: sender }, id: key, content, timestamp,
    } });
    recent.set(key, stamp);
    function toRequest(response) {
      if (!response) return null;
      const segments = [{ type: 'text', data: { text: response.text } }];
      if (response.image) segments.push({ type: 'image', data: { file: 'base64://' + readFileSync(response.image).toString('base64') } });
      return { action: 'send_group_msg', params: { group_id: event.group_id, message: segments }, echo: key };
    }
    return reply instanceof Promise ? reply.then(toRequest) : toRequest(reply);
  };
}

export function loopbackUrl(endpoint, token) {
  const url = new URL(endpoint);
  if (url.protocol !== 'ws:' || !['127.0.0.1', '[::1]'].includes(url.hostname) || !url.port ||
      url.username || url.password || url.search || url.hash || url.pathname !== '/') {
    throw new Error('ONEBOT_URL 须为本机回环的 ws://127.0.0.1:端口/ 或 ws://[::1]:端口/。');
  }
  if (!/^[a-f0-9]{64}$/i.test(token ?? '')) throw new Error('请使用 init 生成 OneBot 本机 token。');
  return url;
}

async function run() {
  const mode = process.argv[2];
  if (mode === 'init') {
    const token = randomBytes(32).toString('hex');
    try {
      writeFileSync(new URL('.onebot.env', root), 'ONEBOT_URL=ws://127.0.0.1:3001/\nONEBOT_TOKEN=' + token +
        '\nONEBOT_TEST_GROUP=\n', { flag: 'wx' });
      console.log('已生成本机 .onebot.env。');
    } catch (error) {
      if (error.code !== 'EEXIST') throw error;
      console.log('本机 .onebot.env 已存在。');
    }
    return;
  }
  if (!['probe', 'run'].includes(mode)) throw new Error('用法：node onebot.mjs init | probe | run');
  const { ONEBOT_URL, ONEBOT_TOKEN, ONEBOT_TEST_GROUP, FOOD_REFERENCE_KCAL } = process.env;
  const group = id(ONEBOT_TEST_GROUP);
  if (mode === 'run' && !group) throw new Error('请先配置确认过的 ONEBOT_TEST_GROUP。');
  const url = loopbackUrl(ONEBOT_URL ?? 'ws://127.0.0.1:3001/', ONEBOT_TOKEN);
  const probe = mode === 'probe' ? '联调确认 ' + randomBytes(8).toString('hex') : null;
  if (probe) console.log('请在专用测试群 @ 登录的 QQ 账号并发送：' + probe);
  mkdirSync(new URL('data/', root), { recursive: true });
  const bot = probe ? null : createBot({
    path: fileURLToPath(new URL('data/onebot.sqlite', root)),
    reference: FOOD_REFERENCE_KCAL ? Number(FOOD_REFERENCE_KCAL) : null,
  });
  const handle = oneBotHandler({ bot, group, probe, onGroup: value => console.log('已识别测试群。ONEBOT_TEST_GROUP=' + value) });
  let stopped = false;
  let waiting = false;
  let timer;
  let socket;
  function connect() {
    socket = new WebSocket(url, { headers: { Authorization: 'Bearer ' + ONEBOT_TOKEN } });
    socket.addEventListener('open', () => {
      waiting = false;
      console.log('已连接本机 OneBot。');
    });
    const active = socket;
    active.addEventListener('message', async ({ data }) => {
      if (typeof data !== 'string' || data.length > 256000) return;
      try {
        const event = JSON.parse(data);
        if (event.echo && event.status === 'failed') {
          console.error('OneBot 群回复失败，返回码 ' + (Number(event.retcode) || '未知') + '。');
          return;
        }
        const request = await handle(event);
        if (request && active.readyState === WebSocket.OPEN) active.send(JSON.stringify(request));
      } catch {
        console.error('OneBot 消息处理失败。');
      }
    });
    socket.addEventListener('close', () => {
      if (stopped) return;
      if (!waiting) console.log('等待本机 OneBot 服务，程序会自动重连。');
      waiting = true;
      timer = setTimeout(connect, 4000);
    });
    socket.addEventListener('error', () => {});
  }
  process.once('SIGINT', () => {
    stopped = true;
    clearTimeout(timer);
    socket?.close();
    bot?.close();
  });
  connect();
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  run().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
