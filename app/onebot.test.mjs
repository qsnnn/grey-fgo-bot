
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createBot } from './bot.mjs';
import { loopbackUrl, oneBotHandler } from './onebot.mjs';

const msg = (text, overrides = {}, target = '123456') => ({
  post_type: 'message', message_type: 'group', self_id: 123456,
  group_id: 234567, user_id: 345678, message_id: 1,
  message: [{ type: 'at', data: { qq: target } }, { type: 'text', data: { text } }],
  ...overrides,
});

test('OneBot 只接受指定群里对本账号的真实 @，回复文字和本地菜图', t => {
  const bot = createBot({ random: () => 0 });
  t.after(bot.close);
  const handle = oneBotHandler({ bot, group: '234567' });
  assert.equal(handle(msg('今天吃什么', { group_id: 999999 })), null);
  assert.equal(handle(msg('今天吃什么', {}, '999999')), null);
  assert.equal(handle(msg('今天吃什么', {}, 'all')), null);
  assert.equal(handle(msg('今天吃什么', { user_id: 123456 })), null);
  assert.equal(handle(msg('今天吃什么', { message_type: 'private' })), null);
  const reply = handle(msg('今天吃什么'));
  assert.equal(reply.action, 'send_group_msg');
  assert.equal(reply.params.group_id, 234567);
  assert.match(reply.params.message[0].data.text, /番茄炒蛋/);
  const image = reply.params.message[1];
  assert.equal(image.type, 'image');
  assert.match(image.data.file, /^base64:\/\/\/9j\//);
  assert.equal(handle(msg('今天吃什么')), null);
  assert.match(handle(msg('怎么做', { message_id: 2 })).params.message[0].data.text, /番茄炒蛋[\s\S]+炒软/);
});

test('探测只绑定确认指令中的群，本地连接拒绝公网地址', () => {
  const groups = [];
  const handle = oneBotHandler({ probe: '联调确认 abc', onGroup: group => groups.push(group) });
  assert.equal(handle(msg('联调确认 wrong')), null);
  assert.equal(handle(msg('联调确认 abc', {}, '999999')), null);
  assert.equal(handle(msg('联调确认 abc')), null);
  assert.equal(handle(msg('联调确认 abc', { group_id: 999999 })), null);
  assert.deepEqual(groups, ['234567']);
  assert.throws(() => loopbackUrl('ws://192.0.2.10:3001/', 'a'.repeat(64)));
  assert.throws(() => loopbackUrl('ws://127.0.0.1:3001/', 'short'));
  assert.equal(loopbackUrl('ws://127.0.0.1:3001/', 'a'.repeat(64)).host, '127.0.0.1:3001');
});
