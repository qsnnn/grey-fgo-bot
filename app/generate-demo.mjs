import { createBot } from './bot.mjs';
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
const bot = createBot({ now: () => Date.parse('2026-11-12T12:00:00Z'), random: () => 0.9, reference: 1200 });
const inputs = ['今天吃什么','怎么做','我今天吃了一碗米饭、两个鸡蛋','我今天吃了200克蛋炒饭','我想吃烤肉','我今天吃了奶茶','我想吃一份烤肉'];
const output = ['QQ 群 @ 本地模拟对话','演示日期 2026-11-12（北京时间），参考值 1200 千卡仅用于触发演示分支。'];
for (const [index, content] of inputs.entries()) {
  const reply = bot.handle({ op: 0, t: 'GROUP_AT_MESSAGE_CREATE', d: {
    id: String(index), group_openid: 'demo-group', author: { member_openid: 'demo-member' }, content: '<@123> ' + content,
  } });
  output.push('', '群成员 @机器人：' + content, '机器人：' + reply.text);
  if (reply.image) output.push('本地图片：' + fileURLToPath(reply.image));
}
bot.close();
writeFileSync('demo.txt', output.join('\n') + '\n', 'utf8');
