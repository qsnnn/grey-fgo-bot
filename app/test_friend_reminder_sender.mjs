import assert from 'node:assert/strict';
import {reminderMessages,mentionTestMessage} from './send-friend-reminder.mjs';
const member={uid:'100123456789',qq:'123456789',openid:'a'.repeat(32),last_login:'2026-11-26 21:00:00',ago:'15小时前'};
assert.deepEqual(reminderMessages([],13),[]);
for(const ago of ['13小时1分钟前','2天3小时前','1天前','59分钟前'])assert.equal(reminderMessages([{...member,ago}],13).length,1);
assert.ok(reminderMessages([member],13,'100000000005')[0].includes('查询账号 UID 100000000005'));
const text=reminderMessages([member],13)[0];
assert.ok(text.startsWith('断签提醒'));assert.ok(text.includes('<qqbot-at-user id="'+'a'.repeat(32)+'" />'));
assert.equal(reminderMessages(Array(13).fill(member),13).length,3);
assert.throws(()=>reminderMessages([{...member,openid:'" injection'}],13));
assert.throws(()=>reminderMessages([member],0));
console.log('PASS: real QQ mention format, empty suppression, bounded batches, payload validation');

assert.throws(()=>reminderMessages([{...member,openid:'1000000001'}],13));

assert.ok(mentionTestMessage('1000000001','a'.repeat(32),'f'.repeat(32)).includes('<qqbot-at-user id="'+'a'.repeat(32)+'" />'));
assert.throws(()=>mentionTestMessage('1000000001','1000000001','f'.repeat(32)));
