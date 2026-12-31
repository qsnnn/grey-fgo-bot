import assert from 'node:assert/strict';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { prepareBiliReply } from './bili-card.mjs';
import { qqApi } from './qq.mjs';

const folder = await mkdtemp(join(tmpdir(), 'bili-card-'));
try {
  const directory = pathToFileURL(folder + '/');
  const post = { author: '命运-冠位指定', text: 'A long original body', images: [], links: ['https://t.bilibili.com/123'] };
  const reply = await prepareBiliReply(post, '123.json', directory, async (value, output) => {
    assert.equal(value, post); await writeFile(output, Buffer.from('synthetic-image'));
  });
  const calls = [];
  const sender = qqApi('app', 'secret', async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) });
    return Response.json(url.endsWith('getAppAccessToken') ? { access_token: 'mock', expires_in: 3600 }
      : url.endsWith('/files') ? { file_info: 'uploaded-card' } : {});
  });
  await sender({ d: { group_openid: 'test-group' } }, reply, { proactive: true });
  const messages = calls.filter(c => c.url.endsWith('/messages'));
  assert.equal(messages.length, 1);
  assert.equal(messages[0].body.msg_type, 7);
  assert.equal(messages[0].body.content, '');
  assert.equal(messages[0].body.media.file_info, 'uploaded-card');
  assert.ok(!JSON.stringify(calls).includes(post.text));
  await assert.rejects(prepareBiliReply(post, '../bad.json', directory), /Invalid/);
  console.log('PASS: dynamic posts send exactly one image message with no duplicate text; unsafe filenames rejected');
} finally { await rm(folder, { recursive: true, force: true }); }
