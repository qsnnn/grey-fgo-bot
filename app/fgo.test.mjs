
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createBot } from './bot.mjs';
import { readJson, parseInventory } from './inventory.mjs';

const row = { name: '阿尔托莉雅·潘德拉贡', collectionNo: 2, rarity: 5, className: 'saber' };
const cost = { qp: 200000, items: [{ item: { id: 6001, name: '剑之辉石' }, amount: 5 }] };
const detail = {
  ...row, lvMax: 90, expGrowth: Array.from({ length: 90 }, (_, n) => n * 100),
  limits: [{ lvMax: 50, limitCount: 0 }], bondGrowth: Array.from({ length: 15 }, (_, n) => 3000 * (n + 1)),
  skillMaterials: Object.fromEntries([1, 2, 3, 4, 5].map(level => [level, cost])),
  appendSkillMaterials: Object.fromEntries([1, 2, 3, 4, 5].map(level => [level, cost])),
  ascensionMaterials: Object.fromEntries([0, 1, 2, 3].map(level => [level, cost])),
  profile: { comments: [{ condType: 'svtFriendship', condValues: [1], comment: '此内容不得出现在机器人回复中' }] },
};
const api = { list: async () => [row], detail: async () => detail };
let messageId = 0;
const event = (content, group = 'group', member = 'member') => ({
  op: 0, t: 'GROUP_AT_MESSAGE_CREATE', d: {
    group_openid: group, author: { member_openid: member }, id: String(++messageId), content: '<@abc123> ' + content,
  },
});

test('群帮助覆盖 FGO 路由，故事只提供摘要与来源', async t => {
  const bot = createBot({ fgoApi: api });
  t.after(bot.close);
  const say = async content => (await bot.handle(event(content))).text;
  const help = await say('help');
  assert.equal(help, await say('帮助'));
  assert.match(help, /🍳 美食[\s\S]+🎮 FGO/);
  assert.doesNotMatch(help, /https?:/);
  assert.match(await say('FGO 从者 呆毛王'), /阿尔托莉雅.*剑阶.*5 星/);
  assert.match(await say('FGO JP 从者 2'), /\/JP\/servant\/2/);
  assert.match(await say('FGO 羁绊 呆毛王 10'), /累计 30,000 点，距上一级 3,000/);
  assert.match(await say('FGO 羁绊 呆毛王'), /15级 45,000/);
  const story = await say('FGO 故事 呆毛王');
  assert.match(story, /不列颠[\s\S]+atlasacademy/);
  assert.doesNotMatch(story, /不得出现在/);
  for (const args of ['技能 1-6', '追加 1-6', '再临 0-4', '等级 1-90']) {
    assert.match(help, new RegExp('FGO 素材 呆毛王 ' + args));
    assert.match(await say('FGO 素材 呆毛王 ' + args), /剑之辉石.*库存未知/s);
  }
  assert.match(await say('FGO 素材 2 技能 6-1'), /递增范围/);
});

test('统计 JSON 和手填库存只用于本机，缺失与零库存有区别', async t => {
  const sample = readJson(new URL('./fgo-sample.statistics.json', import.meta.url));
  const stock = parseInventory(sample);
  assert.equal(stock.region, 'CN');
  assert.equal(stock.map.get(7001), 0);
  assert.equal(stock.map.get(7002), undefined);
  assert.equal(stock.map.get('qp'), 150000);
  const noItems = structuredClone(sample);
  delete noItems.cache.replaced.userItem;
  assert.equal(parseInventory(noItems).hasItemTable, false);
  assert.equal(parseInventory({ region: 'CN', items: { 6001: 0 } }).map.get(6001), 0);
  const invalid = structuredClone(sample);
  invalid.response[0].success = { raw: true };
  assert.throws(() => parseInventory(invalid), /导出/);
  const bot = createBot({ fgoApi: api, localMode: true, localInventory: stock });
  t.after(bot.close);
  const cmd = 'FGO 素材 呆毛王 技能 1-2';
  const group = (await bot.handle(event(cmd))).text;
  assert.match(group, /库存未知/);
  assert.doesNotMatch(group, /缺 3|150,000|100000000/);
  const local = (await bot.handle(event(cmd, 'local-group', 'local-user'))).text;
  assert.match(local, /有 2，缺 3/);
  assert.match(local, /有 150,000，缺 50,000/);
  const different = (await bot.handle(event('FGO JP 素材 2 技能 1-2', 'local-group', 'local-user'))).text;
  assert.match(different, /区服与查询区服不同/);
});
