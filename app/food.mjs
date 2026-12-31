
export const dishes = [
  {
    name: '番茄炒蛋', aliases: ['西红柿炒鸡蛋', '番茄炒鸡蛋', '番茄鸡蛋'],
    image: new URL('./images/tomato-egg.jpg', import.meta.url),
    steps: ['准备 2 个番茄、2 个鸡蛋和少量食用油。番茄切块，鸡蛋打散。',
      '热锅下油，炒至蛋液凝固后盛出。', '番茄炒软出汁，再倒入鸡蛋拌匀，调味后出锅。'],
  },
  {
    name: '蛋炒饭', aliases: ['鸡蛋炒饭'],
    image: new URL('./images/egg-fried-rice.jpg', import.meta.url),
    steps: ['准备 200 克熟米饭、1 个鸡蛋、葱花和少量食用油。把饭拨散。',
      '热锅下油，把鸡蛋炒至凝固。', '加米饭翻炒至热透，最后撒葱花和少量盐。'],
  },
];

export function recommendation(dish) {
  return {
    text: dish.name,
    image: dish.image,
  };
}

export function recipe(dish) {
  return dish.name + '\n' + dish.steps.map((step, index) => (index + 1) + '. ' + step).join('\n');
}

const foods = [
  { names: ['米饭', '白米饭', '饭'], density: [120, 150], units: { 碗: [130, 200], 份: [130, 200] } },
  { names: ['鸡蛋', '煮鸡蛋', '水煮蛋'], density: [140, 165], units: { 个: [45, 60] } },
  { names: ['番茄', '西红柿'], density: [15, 25], units: { 个: [100, 180] } },
  { names: ['番茄炒蛋', ...dishes[0].aliases], density: [80, 140], units: { 份: [180, 250] } },
  { names: ['蛋炒饭', ...dishes[1].aliases], density: [145, 205], units: { 碗: [160, 250], 份: [200, 300] } },
  { names: ['烤肉'], density: [170, 380], units: { 份: [150, 250] }, note: '按熟肉重量，肥瘦差异较大，另算主食、饮料和蘸料' },
];
const foodIndex = new Map(foods.flatMap(food => food.names.map(name => [name, food])));
const qty = '(\\d{1,4}(?:\\.\\d{1,2})?|[一二两三四五六七八九十半])\\s*(克|g|碗|份|个)';
const prefix = new RegExp('^' + qty + '\\s*(.+)$', 'i');
const suffix = new RegExp('^(.+?)\\s*' + qty + '$', 'i');
const chinese = { 一: 1, 二: 2, 两: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10, 半: 0.5 };

export function estimate(input) {
  return input.normalize('NFKC').split(/[、,，;；]|还有|和/).map(part => part.trim()).filter(Boolean).map(part => {
    const first = part.match(prefix);
    const last = part.match(suffix);
    const [name, amount, unit] = first ? [first[3], first[1], first[2]] :
      last ? [last[1], last[2], last[3]] : [part];
    const food = foodIndex.get(name.trim());
    if (!food) return { unknown: part + '（未收录）' };
    if (!amount) return { unknown: part + '（请补重量或份量）' };
    const count = chinese[amount] ?? Number(amount);
    const weight = /^(克|g)$/i.test(unit) ? [1, 1] : food.units[unit];
    if (!weight || !(count > 0) || weight[1] * count > 3000) {
      return { unknown: part + '（请用合理的克数）' };
    }
    const grams = weight.map(value => Math.round(value * count * 10) / 10);
    return {
      low: Math.floor(grams[0] * food.density[0] / 100),
      high: Math.ceil(grams[1] * food.density[1] / 100),
      detail: name.trim() + '按' + (grams[0] === grams[1] ? grams[0] : grams.join('–')) + '克计' +
        (food.note ? '（' + food.note + '）' : ''),
    };
  });
}

export function total(items) {
  return items.reduce((sum, item) => {
    if (item.unknown) sum.unknown++;
    else {
      sum.low += item.low;
      sum.high += item.high;
      sum.known++;
    }
    return sum;
  }, { low: 0, high: 0, known: 0, unknown: 0 });
}

export const range = sum => sum.known ? sum.low + '–' + sum.high + ' 千卡' : '暂无可估算项';
export const nextMeal = '下一餐可以按饥饱正常吃，搭配主食、蔬菜和蛋白质。';
export function describe(items) {
  return items.map(item => item.unknown ?? item.detail + '，' + item.low + '–' + item.high + ' 千卡').join('\n');
}
