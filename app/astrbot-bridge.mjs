
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { createBot, commandHelp } from './bot.mjs';

const help = commandHelp.replace('✦ Test1 指令', '✦ 青石小魔头指令')
  .replace('群里先 @Test1，再复制下面的指令。', '在 QQ 群里 @青石小魔头，再发下面的指令。')
  .replace('📖 帮助\n18. help\n19. 帮助', [
    '🔗 账号管理',
    '23. 绑定账号（管理最多3个账号）',
    '24. 我的账号 / 默认账号 国服1',
    '',
    '📸 抓包统计',
    '18. 抓包（使用绑定的默认区服）',
    '19. 抓包 安卓（不改兑换默认区服）',
    '20. 抓包 iOS（不改兑换默认区服）',
    '21. 抓包-扫码（临时查看 iOS）',
    '22. 抓包-扫码 安卓（临时扫码）',
    '25. 抓包 国服1 / 抓包 日服1',
    '说明：抓包和抓包-素材按编组展示普通、活动和冠位助战',
    '说明：冠位卡面显示三个礼装位，★ 表示满破',
    '',
    '📚 从者图鉴',
    '50. 抓包-图鉴（默认账号）',
    '51. 抓包-图鉴 国服1 / 抓包-图鉴 日服1',
    '说明：四星、五星按职阶分组，灰色表示未持有',
    '说明：左下为主动和追加技能等级，右下为宝具等级',
    '',
    '✦ 五星明细与卡池排行',
    '54. 抓包-5星细明（仅看五星从者实录）',
    '55. 抓包-5星明细 国服1（指定账号）',
    '54. 抓包-最欧卡池（全期限定五星，五宝起）',
    '55. 抓包-最非卡池（平均每宝抽数从高到低）',
    '说明：五星明细显示池内第几抽、单宝耗抽及 UP 保底。',
    '说明：两榜可选全部或指定宝数，如 抓包-最非卡池 3宝 国服2',
    '说明：'+(process.env.CONNECT_PUBLIC_ORIGIN||'https://example.invalid').replace(/\/$/,'')+'/strength/',
    '',
    '⚡ 从者强度',
    '54. 抓包-强度（全星级计分，仅展示五星）',
    '55. 抓包-强度5星（只统计并排行持有的五星）',
    '说明：两条指令都可加区服，如抓包-强度5星 国服1',
    '说明：图鉴一宝指低热度、低基础分的非核心一宝，正常计分',
    '说明：周回参考分、核心辅助首张价值与升宝收益，最高五宝',
    '',
    '📦 素材缺口',
    '30. 抓包-素材（统计＋全从者999缺口）',
    '31. 抓包-素材 国服1 / 日服1',
    '',
    '💎 羁绊圣晶石',
    '32. 羁绊圣晶石（当前账号剩余可挖石）',
    '33. 羁绊圣晶石 国服1 / 日服1',
    '',
    '👥 好友档案',
    '34. 好友导出（网页查询及导出Excel）',
    '',
    '📰 群日报',
    '35. 群日报1（查看最近1天日报）',
    '',
    '🍎 青苹果兑换',
    '26. 兑换（默认账号全部可换数量）',
    '27. 兑换 国服1 / 兑换 日服1',
    '28. 兑换一个 日服1（只兑换1个）',
    '',
    '⏰ 预约兑换',
    '36. 预约 18:00 国服1（单次预约）',
    '37. 预约 明天 18:00 国服1',
    '38. 预约 7天 08:00 国服1',
    '39. 预约 7天 08:00 18:00 国服1',
    '40. 预约列表（全部预约及近期结果）',
    '41. 取消预约1,2,3（按列表编号取消）',
    '42. 取消预约全部（全部待执行预约）',
    '说明：每QQ每天最多3次，最远预约7天',
    '说明：北京时间执行，原群@你发送结果',
    '',
    '📅 签到图片',
    '29. 小程序签到（查看签到图片）',
    '',
    '🐷 今日猪猪',
    '56. /今日猪猪（每天抽一只，当天可重看）',
    '57. /猪图鉴 1（查看收藏，可换页）',
    '58. /猪排行 / 群排行（总榜与本群榜）',
    '59. /猪猪改名 昵称',
    '60. /猪猪帮助（查看玩法）',
    '说明：简单么么熊 · GitHub 1023286457/astrbot_plugin_qq_pig',
    '说明：扩展图库 https://github.com/Felis2026/rollpig-resources',
    '',
    '📖 帮助',
    '55. help / 帮助',
  ].join('\n')).split('\n').map((()=>{let number=0;return line=>line.replace(/^\d+\. /,()=>`${++number}. `);})()).join('\n');
if (process.argv.includes('--help-text')) {
  console.log(help);
} else {
  const bot = createBot({
    path: fileURLToPath(new URL('data/astrbot-food.sqlite', import.meta.url)),
    reference: process.env.FOOD_REFERENCE_KCAL ? Number(process.env.FOOD_REFERENCE_KCAL) : null,
    helpText: help,
  });
  const terminal = createInterface({ input: process.stdin });
  for await (const line of terminal) {
    try {
      const { group, member, id, content } = JSON.parse(line);
      const reply = await bot.handle({ op: 0, t: 'GROUP_AT_MESSAGE_CREATE', d: {
        group_openid: group, author: { member_openid: member }, id, content,
      } });
      const image = reply?.image ? fileURLToPath(reply.image) : null;
      console.log(JSON.stringify(reply ? { text: reply.text, image, help: reply.text === help } : null));
    } catch {
      console.log(JSON.stringify({ text: '指令暂时无法处理，请稍后再试。' }));
    }
  }
  bot.close();
}
