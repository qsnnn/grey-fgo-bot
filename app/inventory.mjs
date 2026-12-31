
import { readFileSync, statSync } from 'node:fs';

export function readJson(path) {
  const info = statSync(path);
  if (!info.isFile() || info.size > 32 * 1024 * 1024) throw new Error('请选择不超过 32 MB 的本地 JSON 文件。');
  try {
    return JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''));
  } catch {
    throw new Error('无法读取本地 JSON，请检查文件格式。');
  }
}

function quantity(value) {
  if (!['number', 'string'].includes(typeof value) || !/^\d+$/.test(String(value))) {
    throw new Error('库存数量须为非负整数。');
  }
  const count = Number(value);
  if (!Number.isSafeInteger(count)) throw new Error('库存数值超出支持范围。');
  return count;
}

export function parseInventory(doc) {
  const map = new Map();
  if (doc?.items && typeof doc.items === 'object' && !Array.isArray(doc.items)) {
    const region = doc.region ?? null;
    if (region !== null && !['CN', 'JP'].includes(region)) throw new Error('手填库存区服应为 CN 或 JP。');
    for (const [key, value] of Object.entries(doc.items)) {
      if (!/^[1-9]\d{0,9}$/.test(key)) throw new Error('手填素材键须为物品 ID。');
      map.set(Number(key), quantity(value));
    }
    if (doc.qp != null) map.set('qp', quantity(doc.qp));
    return { map, region, hasItemTable: true, format: '手填库存' };
  }
  const tables = doc?.cache?.replaced;
  const markers = doc?.response;
  if (!Array.isArray(markers) || markers.length !== 1 || markers[0]?.nid !== 'login' ||
      String(markers[0]?.resCode) !== '00' || typeof markers[0]?.success !== 'object' ||
      !markers[0].success || Array.isArray(markers[0].success) || Object.keys(markers[0].success).length !== 0 ||
      !Array.isArray(tables?.userGame) || tables.userGame.length !== 1 || !Array.isArray(tables.userSvt) ||
      !Array.isArray(tables.userSvtCollection) || (Object.hasOwn(tables, 'userItem') && !Array.isArray(tables.userItem))) {
    throw new Error('请选择已导出的统计 JSON，或包含 items 的手填库存 JSON。');
  }
  for (const row of tables.userItem ?? []) {
    const id = quantity(row?.itemId);
    if (!id || map.has(id)) throw new Error('统计 JSON 含无效或重复的物品 ID。');
    map.set(id, quantity(row.num));
  }
  if (tables.userGame[0]?.qp != null) map.set('qp', quantity(tables.userGame[0].qp));
  const region = typeof tables.userGame[0]?.friendCode === 'string' ?
    (tables.userGame[0].friendCode.length === 9 ? 'JP' : 'CN') : null;
  return { map, region, hasItemTable: Object.hasOwn(tables, 'userItem'), format: '导出统计' };
}
