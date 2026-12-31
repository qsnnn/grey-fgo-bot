
import { mkdirSync } from 'node:fs';
import { createInterface } from 'node:readline/promises';
import { randomUUID, randomBytes } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { createBot } from './bot.mjs';
import { qqApi, qqServer } from './qq.mjs';
import { parseInventory, readJson } from './inventory.mjs';

const mode = process.argv[2] ?? 'local';
if (!['local', 'qq', 'qq-probe'].includes(mode)) {
  console.error('用法：node main.mjs local | qq-probe | qq');
  process.exit(1);
}
const live = mode === 'qq';
const probe = mode === 'qq-probe';
const args = process.argv.slice(3);
let localInventory = null;
try {
  if (args.length && mode !== 'local') throw new Error('库存导入仅用于 local 本机模式。');
  const imports = new Map();
  for (let i = 0; i < args.length; i += 2) {
    const flag = args[i];
    if (!['--inventory', '--stock'].includes(flag) || !args[i + 1] || imports.has(flag)) {
      throw new Error('用法：node main.mjs local [--inventory 统计.json] [--stock 手填.json]');
    }
    imports.set(flag, parseInventory(readJson(args[i + 1])));
  }
  const exported = imports.get('--inventory');
  const manual = imports.get('--stock');
  if (exported && exported.format !== '导出统计') throw new Error('--inventory 需要已导出的统计 JSON。');
  if (manual && manual.format !== '手填库存') throw new Error('--stock 需要手填库存 JSON。');
  if (exported?.region && manual?.region && exported.region !== manual.region) throw new Error('统计 JSON 和手填库存的区服须一致。');
  if (exported || manual) {
    localInventory = { region: exported?.region ?? manual?.region ?? 'CN', map: new Map([...exported?.map ?? [], ...manual?.map ?? []]) };
    console.log('已载入本机库存。' + (exported && !exported.hasItemTable ? '统计 JSON 缺少物品表，未手填的库存显示未知。' : ''));
  }
} catch (error) {
  console.error(error.code ? '无法打开本地库存文件。' : error.message);
  process.exit(1);
}
const { QQ_APP_ID: appId, QQ_APP_SECRET: secret, QQ_TEST_GROUP_OPENID: allowedGroup,
  QQ_PORT = '3000', FOOD_REFERENCE_KCAL } = process.env;
const port = Number(QQ_PORT);
if ((live || probe) && (!appId || !secret || !Number.isInteger(port) || port < 1 || port > 65535)) {
  console.error('请在本机配置 QQ_APP_ID、QQ_APP_SECRET 和有效的 QQ_PORT。');
  process.exit(1);
}
if (live && !allowedGroup?.trim()) {
  console.error('请先用 qq-probe 确认测试群，再配置 QQ_TEST_GROUP_OPENID。');
  process.exit(1);
}
if (probe) {
  const command = '联调确认 ' + randomBytes(8).toString('hex');
  let confirmed = false;
  const server = qqServer({ appId, secret, handle(event) {
    const content = event.d?.content?.replace(/^(?:\s*<@!?\d+>)+/, '').trim();
    const group = event.d?.group_openid;
    if (!confirmed && content === command && typeof group === 'string' && /^[a-z\d_-]+$/i.test(group)) {
      confirmed = true;
      console.log('已识别测试群。QQ_TEST_GROUP_OPENID=' + group);
    }
    return null;
  } });
  server.listen(port, '127.0.0.1', () => {
    console.log('QQ 回调监听 127.0.0.1:' + port + '/qq。请在专用测试群 @ 机器人并发送：' + command);
  });
} else {
  const data = new URL('./data/', import.meta.url);
  mkdirSync(data, { recursive: true });
  const bot = createBot({
    path: fileURLToPath(new URL(mode + '.sqlite', data)),
    reference: FOOD_REFERENCE_KCAL ? Number(FOOD_REFERENCE_KCAL) : null,
    localMode: mode === 'local', localInventory,
  });

  if (live) {
    const server = qqServer({ appId, secret, allowedGroup, handle: bot.handle, send: qqApi(appId, secret) });
    server.listen(port, '127.0.0.1', () => console.log('QQ 回调监听 127.0.0.1:' + port + '/qq'));
    process.once('SIGINT', () => server.close(() => bot.close()));
  } else {
    const terminal = createInterface({ input: process.stdin, output: process.stdout, terminal: !!process.stdin.isTTY });
    console.log('本地模拟 QQ 群 @ 消息。输入“退出”结束。');
    if (process.stdin.isTTY) terminal.prompt();
    for await (const content of terminal) {
      if (content.trim() === '退出') break;
      const reply = await bot.handle({
        op: 0, t: 'GROUP_AT_MESSAGE_CREATE',
        d: { id: randomUUID(), group_openid: 'local-group', author: { member_openid: 'local-user' }, content },
      });
      if (reply) {
        console.log(reply.text);
        if (reply.image) console.log('图片：' + fileURLToPath(reply.image));
      }
      if (process.stdin.isTTY) terminal.prompt();
    }
    terminal.close();
    bot.close();
  }
}
