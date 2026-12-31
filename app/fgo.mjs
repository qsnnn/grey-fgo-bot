
const base = 'https://api.atlasacademy.io';
const aliases = new Map(Object.entries({
  呆毛王: 2, 蓝呆: 2, 棉被王: 2, 黑呆: 3, 黑无毛: 3, 闪闪: 12, 金闪闪: 12,
  孔明: 37, 小莫: 76, 杀式: 92, 剑式: 91, 梅林: 150, 学妹: 1, 盾娘: 1,
  c呆: 284, 术呆: 284, 奥伯龙: 316, 斯卡蒂: 215,
}));
const summaries = {
  2: '她以亚瑟王的身份守护不列颠。拔剑与统治经历塑造了她对王的职责的理解，王国的结局又使她想借圣杯重新审视当年的选择。',
  1: '玛修是迦勒底的一员。她在最初的事故后作为亚从者持盾，与御主一同踏上修复人理的旅程。',
};
const normalize = value => value.normalize('NFKC').toLowerCase().replace(/[·・\s]/g, '');
const source = (region, id) => 'https://apps.atlasacademy.io/db/' + region + '/servant/' + id;
const classes = { saber: '剑阶', archer: '弓阶', lancer: '枪阶', rider: '骑阶', caster: '术阶',
  assassin: '杀阶', berserker: '狂阶', shielder: '盾阶', ruler: '裁定者', avenger: '复仇者',
  alterEgo: '他人格', moonCancer: '月之癌', foreigner: '降临者', pretender: '身披角色者', beast: '兽阶' };
const className = row => classes[row.className] ?? row.className;
const sectionInfo = {
  技能: ['skillMaterials', 1, 10],
  追加: ['appendSkillMaterials', 1, 10],
  再临: ['ascensionMaterials', 0, 4],
  等级: ['ascensionMaterials', 1, 90],
};

export function atlas(fetcher = fetch) {
  const cache = new Map();
  function get(path) {
    const cached = cache.get(path);
    if (cached?.until > Date.now()) return cached.promise;
    if (cache.size >= 256) cache.delete(cache.keys().next().value);
    const promise = fetcher(base + path, { signal: AbortSignal.timeout(6000) })
      .then(response => {
        if (!response.ok) throw new Error('Atlas HTTP ' + response.status);
        return response.json();
      }).catch(error => {
        cache.delete(path);
        throw error;
      });
    cache.set(path, { promise, until: Date.now() + 3600000 });
    return promise;
  }
  return {
    list: region => get('/export/' + region + '/basic_servant.json'),
    detail: (region, id) => get('/nice/' + region + '/servant/' + id + '?lore=true'),
  };
}

async function resolve(api, region, query) {
  const q = normalize(query);
  if (!q) return '请输入从者名、别名或图鉴编号。';
  const id = aliases.get(q) ?? (/^\d{1,5}$/.test(q) ? Number(q) : null);
  const entries = (await api.list(region)).filter(row => row.collectionNo > 0);
  let matches = id === null
    ? entries.filter(row => normalize(row.name) === q)
    : entries.filter(row => row.collectionNo === id);
  if (!matches.length && id === null && region === 'JP') {
    const cnIds = new Set((await api.list('CN')).filter(row => normalize(row.name) === q).map(row => row.collectionNo));
    matches = entries.filter(row => cnIds.has(row.collectionNo));
  }
  const candidates = matches.length || id !== null ? matches : entries.filter(row => normalize(row.name).includes(q));
  if (!candidates.length) return '该区服未找到从者。可试图鉴编号，如 2。';
  if (candidates.length > 1) {
    return '找到多个从者，请用图鉴编号。\n' + candidates.slice(0, 8).map(row =>
      row.collectionNo + ' ' + row.name + '（' + className(row) + '）').join('\n');
  }
  return candidates[0];
}

export function materials(s, mode, start, end, stock) {
  if (!Object.hasOwn(sectionInfo, mode)) return '强化类型可用：技能、追加、再临、等级。';
  const [table, min, defaultMax] = sectionInfo[mode];
  const max = mode === '等级' ? s.lvMax : defaultMax;
  if (!Number.isInteger(max) || start < min || start >= end || end > max) {
    return '请输入递增范围，' + mode + '支持 ' + min + '–' + (max ?? defaultMax) + '。';
  }
  const stages = new Map();
  if (mode === '等级') {
    for (const limit of s.limits ?? []) {
      if (limit.lvMax >= start && limit.lvMax < end && limit.limitCount < 4) {
        stages.set(limit.limitCount, s[table]?.[limit.limitCount]);
      }
    }
    if (!Number.isFinite(s.expGrowth?.[end - 1]) || !Number.isFinite(s.expGrowth?.[start - 1])) {
      return '公开数据缺少这段经验曲线。';
    }
  } else {
    for (let level = start; level < end; level++) stages.set(level, s[table]?.[level]);
  }
  if ([...stages.values()].some(stage => !stage)) return '公开数据缺少这段强化费用，或该从者的再临方式特殊。';
  const totals = new Map();
  let qp = 0;
  for (const stage of stages.values()) {
    qp += stage.qp;
    for (const { item, amount } of stage.items) {
      const row = totals.get(item.id) ?? { name: item.name, count: 0 };
      row.count += amount;
      totals.set(item.id, row);
    }
  }
  if (qp) totals.set('qp', { name: 'QP' , count: qp });
  const lines = [s.name + ' ' + mode + ' ' + start + ' → ' + end +
    (mode === '技能' || mode === '追加' ? '（单项）' : '')];
  if (mode === '等级') {
    lines.push('从起始等级门槛算起需 ' + (s.expGrowth[end - 1] - s.expGrowth[start - 1]).toLocaleString('zh-CN') +
      ' 经验。以下列出跨等级上限时的再临素材及 QP。喂卡消耗和费用取决于卡片组合，未估算。');
  }
  if (!totals.size) lines.push('此范围无需再临素材。');
  for (const [id, { name, count }] of totals) {
    let line = name + (id === 'qp' ? '' : ' #' + id) + ' × ' + count.toLocaleString('zh-CN');
    const owned = stock?.get(id);
    if (stock) line += owned === undefined ? '（库存未知）' :
      '（有 ' + owned.toLocaleString('zh-CN') + '，缺 ' + Math.max(0, count - owned).toLocaleString('zh-CN') + '）';
    lines.push(line);
  }
  if (!stock && totals.size) lines.push('库存未知，以上为总需求。');
  return lines.join('\n');
}

export async function fgo(input, api, inventory) {
  const match = input.match(/^FGO\s+(?:(CN|JP)\s+)?(从者|羁绊|故事|素材)\s+(.+)$/i);
  if (!match) return '发「帮助」查看 FGO 指令。示例：FGO 从者 呆毛王';
  const [, selected, command, argument] = match;
  const region = selected?.toUpperCase() ?? inventory?.region ?? 'CN';
  const stock = !inventory?.region || inventory.region === region ? inventory?.map : null;
  const target = command === '羁绊' ? argument.match(/^(.+?)\s+(\d{1,3})$/) : null;
  const request = command === '素材'
    ? argument.match(/^(.+?)\s+(技能|追加|再临|等级)\s+(\d{1,3})\s*(?:->|[-－–~～到])\s*(\d{1,3})$/)
    : null;
  if (command === '素材' && !request) return '格式：FGO 素材 从者名 技能 1-6。也可用追加、再临或等级。';
  try {
    const row = await resolve(api, region, request?.[1] ?? target?.[1] ?? argument);
    if (typeof row === 'string') return row;
    const link = '\n资料：' + source(region, row.collectionNo);
    if (command === '从者') return '#' + row.collectionNo + ' ' + row.name + ' · ' + className(row) + ' · ' + row.rarity + ' 星' + link;
    const s = await api.detail(region, row.collectionNo);
    if (command === '素材') {
      const [, , mode, start, end] = request;
      const mismatch = inventory && !stock ? '\n本机库存的区服与查询区服不同。' : '';
      return materials(s, mode, Number(start), Number(end), stock) + mismatch + link;
    }
    if (command === '羁绊') {
      if (target) {
        const level = Number(target[2]);
        const points = s.bondGrowth?.[level - 1];
        if (!(points > 0)) return '公开数据没有该从者的 ' + level + ' 级羁绊门槛。' + link;
        const previous = s.bondGrowth[level - 2] ?? 0;
        return s.name + ' 羁绊 ' + level + ' 级\n累计 ' + points.toLocaleString('zh-CN') +
          ' 点，距上一级 ' + (points - previous).toLocaleString('zh-CN') + ' 点。' + link;
      }
      const growth = s.bondGrowth?.map((points, i) => points > 0 ? (i + 1) + '级 ' + points.toLocaleString('zh-CN') : null).filter(Boolean);
      return s.name + ' 羁绊累计点数\n' + (growth?.join(' · ') || '公开数据暂无点数') + link;
    }
    const comments = s.profile?.comments ?? [];
    const levels = [...new Set(comments.filter(c => c.condType === 'svtFriendship').flatMap(c => c.condValues ?? []))];
    const quests = [...new Set([...comments.filter(c => c.condType === 'questClear')
      .flatMap(c => c.condValues ?? []), ...(s.relateQuestIds ?? [])])].filter(id => id > 0);
    const info = [
      summaries[row.collectionNo],
      comments.length ? '个人资料共 ' + comments.length + ' 条。' : '公开数据暂无个人资料。',
      levels.length ? '资料解锁羁绊等级：' + levels.join('、') : '',
      quests.length ? '相关任务可在资料页查看（' + quests.length + ' 项）。' : '',
    ].filter(Boolean);
    return s.name + ' 故事与个人资料\n' + info.join('\n') + link;
  } catch {
    return '暂时无法读取该区服的 Atlas Academy 资料，请稍后再试。';
  }
}
