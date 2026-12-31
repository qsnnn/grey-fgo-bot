
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { sign, verify } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { mkdtempSync, unlinkSync, rmdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createBot } from './bot.mjs';
import { qqApi, qqKeys, qqServer } from './qq.mjs';

let seq = 0;
function at(content, group = 'g1', member = 'a') {
  return { op: 0, t: 'GROUP_AT_MESSAGE_CREATE', d: {
    id: String(++seq), group_openid: group, author: { member_openid: member }, content,
  } };
}

test('30 个 QQ 的热量记录在同群、重复消息号及多个工作进程之间分别累计', t => {
  const directory = mkdtempSync(join(tmpdir(), 'qq-calories-'));
  const path = join(directory, 'food.sqlite');
  const options = { path, now: () => Date.parse('2026-11-23T04:00:00Z') };
  const writer = createBot(options);
  const reader = createBot(options);
  t.after(() => { reader.close(); writer.close(); unlinkSync(path); rmdirSync(directory); });
  for (let i = 0; i < 30; i++) {
    const event = at(`我今天吃了${100 + i}克米饭`, 'shared-group', 'qq-' + i);
    event.d.id = 'same-message-id';
    writer.handle(event);
    writer.handle(event);
  }
  for (let i = 0; i < 30; i++) {
    const grams = 100 + i;
    const reply = reader.handle(at('今天吃了多少', 'shared-group', 'qq-' + i));
    assert.ok(reply.text.includes(`${Math.floor(grams * 120 / 100)}–${Math.ceil(grams * 150 / 100)} 千卡`));
  }
  assert.match(reader.handle(at('今天吃了多少', 'shared-group', 'new-qq')).text, /暂无可估算项/);
  assert.match(reader.handle(at('今天吃了多少', 'other-group', 'qq-0')).text, /暂无可估算项/);
});

test('推荐图片、追问、群及成员隔离、过期及菜名直接查询', async t => {
  let clock = Date.parse('2026-11-12T12:00:00Z');
  let pick = 0;
  const bot = createBot({ now: () => clock, random: () => pick });
  t.after(bot.close);
  for (const [fraction, name, file] of [[0, '番茄炒蛋', 'tomato-egg.jpg'], [0.99, '蛋炒饭', 'egg-fried-rice.jpg']]) {
    pick = fraction;
    const result = bot.handle(at('<@123> 今天吃什么？'));
    assert.equal(result.text, name);
    assert.equal(result.image.protocol, 'file:');
    assert.match(bot.handle(at('怎么做')).text, new RegExp('^' + name + '\\n1\\.'));
    const bytes = await readFile(new URL('./images/' + file, import.meta.url));
    assert.equal(bytes.subarray(0, 3).toString('hex'), 'ffd8ff');
  }
  assert.match(bot.handle(at('怎么做', 'g2')).text, /先问/);
  assert.match(bot.handle(at('怎么做', 'g1', 'b')).text, /先问/);
  clock += 3600001;
  assert.match(bot.handle(at('怎么做')).text, /先问/);
  assert.match(bot.handle(at('西红柿炒鸡蛋怎么做')).text, /番茄炒蛋/);
  assert.ok(bot.handle(at('吃什么')).image);
});

test('北京时间换日、去重、缺份量、未知食物与计划餐', t => {
  let clock = Date.parse('2026-11-12T15:59:00Z');
  const bot = createBot({ now: () => clock, reference: 1200 });
  t.after(bot.close);
  const event = at('我今天吃了一碗米饭、两个鸡蛋');
  assert.match(bot.handle(event).text, /2026-11-12 已记录：282–498/);
  assert.match(bot.handle(event).text, /已记录过/);
  assert.match(bot.handle(at('我今天吃了200克蛋炒饭')).text, /572–908/);
  assert.match(bot.handle(at('我想吃一份烤肉')).text, /827–1858.*[\s\S]+可能高于它/);
  assert.match(bot.handle(at('今天吃了多少', 'g1', 'b')).text, /暂无可估算项/);
  assert.match(bot.handle(at('今天吃了多少', 'g2')).text, /暂无可估算项/);
  assert.match(bot.handle(at('我想吃烤肉')).text, /先按一份估算[\s\S]+可能高于它/);
  assert.match(bot.handle(at('我想吃蛋炒饭')).text, /请补重量或份量[\s\S]+暂无法比较/);
  assert.match(bot.handle(at('我今天吃了奶茶')).text, /未收录[\s\S]+另有 1 项未知/);
  assert.match(bot.handle(at('我想吃一份烤肉')).text, /暂无法比较/);
  clock += 120000;
  assert.match(bot.handle(at('今天吃了多少')).text, /2026-11-13 已记录：暂无可估算项/);
  assert.equal(bot.handle({ ...event, t: 'C2C_MESSAGE_CREATE' }), null);
});

test('签名 HTTP 回调、重复事件和 QQ 图文请求', async t => {
  const appId = 'local-test';
  const secret = 'local-qq-test-only';
  const { key, publicKey } = qqKeys(secret);
  const bot = createBot({ random: () => 0 });
  const requests = [];
  let done;
  const sent = new Promise(resolve => { done = resolve; });
  let helpDone;
  const helpSent = new Promise(resolve => { helpDone = resolve; });
  const send = qqApi(appId, secret, async (url, options) => {
    const body = JSON.parse(options.body);
    requests.push({ path: new URL(url).pathname, body, headers: options.headers });
    if (body.msg_type === 0) helpDone(body.content);
    if (url.endsWith('/getAppAccessToken')) return Response.json({ access_token: 'mock', expires_in: 7200 });
    if (url.endsWith('/files')) return Response.json({ file_info: 'mock-image' });
    return Response.json({});
  });
  const server = qqServer({ appId, secret, allowedGroup: 'g1', handle: bot.handle, send: async (...args) => {
    await send(...args);
    done();
  } });
  t.after(() => { server.close(); bot.close(); });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const url = 'http://127.0.0.1:' + server.address().port + '/qq';
  const stamp = String(Math.floor(Date.now() / 1000));
  const headers = { 'x-bot-appid': appId };
  const plain_token = 'test_token';
  const hello = await fetch(url, { method: 'POST', headers, body: JSON.stringify({ op: 13, d: { event_ts: stamp, plain_token } }) });
  assert.equal(hello.status, 200);
  const challenge = await hello.json();
  assert.equal(challenge.plain_token, plain_token);
  assert.equal(verify(null, Buffer.from(stamp + plain_token), publicKey, Buffer.from(challenge.signature, 'hex')), true);
  const body = JSON.stringify(at('今天吃什么'));
  const unsigned = await fetch(url, { method: 'POST', headers, body });
  assert.equal(unsigned.status, 403);
  const other = JSON.stringify(at('今天吃什么', 'g2'));
  const otherHeaders = { ...headers, 'x-signature-timestamp': stamp,
    'x-signature-ed25519': sign(null, Buffer.from(stamp + other), key).toString('hex') };
  assert.equal((await fetch(url, { method: 'POST', headers: otherHeaders, body: other })).status, 200);
  assert.equal(requests.length, 0);
  const signed = { ...headers, 'x-signature-timestamp': stamp,
    'x-signature-ed25519': sign(null, Buffer.from(stamp + body), key).toString('hex') };
  for (let i = 0; i < 2; i++) assert.equal((await fetch(url, { method: 'POST', headers: signed, body })).status, 200);
  await Promise.race([sent, new Promise((_, reject) => setTimeout(() => reject(new Error('mock reply timeout')), 2000).unref())]);
  assert.deepEqual(requests.map(r => r.path), [
    '/app/getAppAccessToken', '/v2/groups/g1/files', '/v2/groups/g1/messages',
  ]);
  assert.equal(requests[1].headers.Authorization, 'QQBot mock');
  assert.equal(requests[1].body.srv_send_msg, false);
  assert.equal(requests[1].body.url, undefined);
  assert.match(requests[1].body.file_data, /^\/9j\//);
  assert.deepEqual(requests[2].body, {
    msg_type: 7, msg_id: JSON.parse(body).d.id, msg_seq: 1,
    content: '番茄炒蛋', media: { file_info: 'mock-image' },
  });
  const helpBody = JSON.stringify(at('帮助'));
  const helpHeaders = { ...headers, 'x-signature-timestamp': stamp,
    'x-signature-ed25519': sign(null, Buffer.from(stamp + helpBody), key).toString('hex') };
  assert.equal((await fetch(url, { method: 'POST', headers: helpHeaders, body: helpBody })).status, 200);
  const help = await Promise.race([helpSent, new Promise((_, reject) => setTimeout(() => reject(new Error('mock help timeout')), 2000).unref())]);
  assert.match(help, /🍳 美食\n1\. 吃什么\n2\. 怎么做\n/);
  assert.match(help, /\n\n🎮 FGO\n9\. FGO 从者 呆毛王/);
  assert.deepEqual([...help.matchAll(/^(\d+)\. /gm)].map(match => Number(match[1])),
    Array.from({ length: 19 }, (_, i) => i + 1));
  assert.doesNotMatch(help, /\\n/);
});
