
import { DatabaseSync } from 'node:sqlite';
import { dishes, recommendation, recipe, estimate, total, range, nextMeal, describe } from './food.mjs';
import { atlas, fgo } from './fgo.mjs';

const timeZone = 'Asia/Shanghai';
const calendar = new Intl.DateTimeFormat('sv-SE', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' });
export const commandHelp = [
  '✦ Test1 指令',
  '群里先 @Test1，再复制下面的指令。',
  '',
  '🍳 美食',
  '1. 吃什么',
  '2. 怎么做',
  '3. 今天吃什么',
  '4. 番茄炒蛋怎么做',
  '5. 做法 蛋炒饭',
  '6. 我今天吃了一碗米饭、两个鸡蛋',
  '7. 今天吃了多少',
  '8. 我想吃150克烤肉',
  '',
  '🎮 FGO',
  '9. FGO 从者 呆毛王',
  '10. FGO 羁绊 呆毛王',
  '11. FGO 羁绊 呆毛王 10',
  '12. FGO 故事 呆毛王',
  '13. FGO 素材 呆毛王 技能 1-6',
  '14. FGO 素材 呆毛王 追加 1-6',
  '15. FGO 素材 呆毛王 再临 0-4',
  '16. FGO 素材 呆毛王 等级 1-90',
  '17. FGO JP 从者 2',
  '',
  '📖 帮助',
  '18. help',
  '19. 帮助',
].join('\n');
const nutrition = '估算来源：USDA FoodData Central https://fdc.nal.usda.gov/';
const asReply = text => ({ text });

export function createBot({ path = ':memory:', reference = null, random = Math.random, now = Date.now,
  fgoApi = atlas(), localInventory = null, localMode = false, helpText = commandHelp } = {}) {
  if (reference !== null && (!Number.isInteger(reference) || reference <= 0)) {
    throw new Error('FOOD_REFERENCE_KCAL 须为正整数。');
  }
  const db = new DatabaseSync(path);
  db.exec('PRAGMA busy_timeout = 5000');
  db.exec('CREATE TABLE IF NOT EXISTS meals (group_id TEXT, member_id TEXT, day TEXT, message_id TEXT, items TEXT, PRIMARY KEY (group_id, member_id, message_id))');
  db.exec('CREATE INDEX IF NOT EXISTS meals_day ON meals (group_id, member_id, day)');
  db.exec('CREATE TABLE IF NOT EXISTS recommendations (group_id TEXT, member_id TEXT, name TEXT, time INTEGER, PRIMARY KEY (group_id, member_id))');
  const remember = db.prepare('INSERT INTO recommendations VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE SET name=excluded.name, time=excluded.time');
  const recall = db.prepare('SELECT name FROM recommendations WHERE group_id=? AND member_id=? AND time>=?');
  const add = db.prepare('INSERT OR IGNORE INTO meals VALUES (?, ?, ?, ?, ?)');
  const daily = db.prepare('SELECT items FROM meals WHERE group_id=? AND member_id=? AND day=?');

  function handle(event) {
    if (event?.op !== 0 || event?.t !== 'GROUP_AT_MESSAGE_CREATE') return null;
    const message = event.d;
    const group = message?.group_openid;
    const member = message?.author?.member_openid;
    if (![group, member, message?.id, message?.content].every(value => typeof value === 'string' && value.length)) return null;
    const input = message.content.normalize('NFKC').replace(/^(?:\s*<@!?[a-z0-9_-]+>)+/i, '').trim().replace(/[？?。！!]+$/, '');
    if (!input || input.length > 250 || /^(?:help|帮助)$/i.test(input)) return asReply(helpText);
    if (/^FGO(?:\s|$)/i.test(input)) {
      const inventory = localMode && group === 'local-group' && member === 'local-user' ? localInventory : null;
      return fgo(input, fgoApi, inventory).then(asReply);
    }
    const current = now();
    const day = calendar.format(current);
    if (input === '今天吃什么' || input === '吃什么') {
      const dish = dishes[Math.floor(random() * dishes.length)];
      remember.run(group, member, dish.name, current);
      return recommendation(dish);
    }
    const recipeQuery = input.match(/^(?:(.*?)\s*怎么做|做法\s+(.+))$/);
    if (recipeQuery) {
      const name = (recipeQuery[1] ?? recipeQuery[2]).trim() || recall.get(group, member, current - 3600000)?.name;
      const dish = dishes.find(item => [item.name, ...item.aliases].includes(name));
      return asReply(dish ? recipe(dish) : '可以先问“今天吃什么”，或直接问“番茄炒蛋怎么做”“蛋炒饭怎么做”。');
    }
    const eaten = input.match(/^我今天吃了[：:\s]*(.+)$/);
    const planned = input.match(/^我想吃[：:\s]*(.+)$/);
    if (!eaten && !planned && input !== '今天吃了多少') return asReply('发「帮助」查看美食和 FGO 指令。');
    const when = typeof message.timestamp === 'string' ? Date.parse(message.timestamp) : NaN;
    const recordDay = eaten && Number.isFinite(when) ? calendar.format(when) : day;
    let update = '';
    let parts = [];
    let mealAssumption = '';
    if (eaten || planned) {
      const food = (eaten ?? planned)[1].trim();
      const defaultBarbecue = Boolean(planned && food === '烤肉');
      parts = estimate(defaultBarbecue ? '一份烤肉' : food);
      if (defaultBarbecue) mealAssumption = '你还没给份量，先按一份估算。可以改用克数。\n';
      if (!parts.length || parts.length > 10) return asReply('请每次用顿号分隔 1–10 项，例如“一碗米饭、两个鸡蛋”。');
    }
    if (eaten) {
      const result = add.run(group, member, recordDay, message.id, JSON.stringify(parts));
      update = result.changes ? '已记录\n' + describe(parts) + '\n' : '这条消息已记录过。\n';
    }
    const previous = daily.all(group, member, recordDay).flatMap(row => JSON.parse(row.items));
    const today = total(previous);
    const dailyText = recordDay + ' 已记录：' + range(today) + (today.unknown ? '，另有 ' + today.unknown + ' 项未知' : '');
    if (!planned) return asReply(update + dailyText + '\n' + nextMeal + '\n' + nutrition);
    const meal = total(parts);
    const projected = total([...previous, ...parts]);
    const referenceText = reference === null ? '' :
      '\n与设置的 ' + reference + ' 千卡参考值比较：' +
      (!meal.known || projected.unknown ? '有项目待确认，暂无法比较完整范围。' :
        projected.high > reference ? (projected.low > reference ? '估算范围高于参考值。' : '估算范围跨过参考值，可能高于它。') :
          '已记录及计划部分的估算范围在参考值内。') + '参考值仅用于比较。';
    return asReply(dailyText + '\n计划这一餐：' + range(meal) + '\n' + mealAssumption + describe(parts) +
      '\n加上这餐后，已知部分合计：' + range(projected) + referenceText + '\n' + nextMeal + '\n' + nutrition);
  }
  return { handle, close: () => db.close() };
}
