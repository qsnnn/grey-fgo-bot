const assert=require('node:assert/strict');
require('./sites/qsnnn-connect/strength/catalog');
require('./sites/qsnnn-connect/strength/engine');
const sid=700600, id=5001865, t=1750000000;
function fixture(){
 return {
  userGacha:[{gachaId:id,num:15,createdAt:t}],
  userSvtCollection:[{svtId:sid,totalGetNum:3}],
  userSvt:[2,9,12].map((n,i)=>({id:i+1,createdAt:t+n-1,svtId:sid})),
  userGachaPickupCollateral:[{type:1,rarity:5,getNum:3,stackLoseNum:3,createdAt:t,updatedAt:t+14,gachaPickupCollateralGroupId:5}],
  userGachaDrawLog:Array.from({length:15},(_,i)=>({gachaId:id,idx:3,drawAt:t+i}))
 };
}
const row=s=>Luck.analyze(s,'CN').rows[0];
const pool=s=>row(s).list.find(p=>p.id===id);
let s=fixture();
assert.deepEqual(pool(s).marks.map(m=>m.cost),[2,7,3]);
s.userGachaDrawLog.reverse();s.userGachaDrawLog.push(s.userGachaDrawLog[0]);
assert.equal(pool(s).marks[1].pos,9);
s.userSvt.splice(1,1);
assert.equal(pool(s).marks[2].cost,null);
assert.equal(pool(s).marks[2].pos,12);
s.userSvtFirstGetTime=[{svtId:sid,getTime:t+1}];
assert.equal(pool(s).marks[0].pos,2);
delete s.userGachaDrawLog;
assert.deepEqual(pool(s).marks.map(x=>x.pos),[null,null,12]);
assert.equal(pool(s).marks[2].cost,null);
s.userGachaPickupCollateral[0].stackLoseNum=13;
assert.equal(pool(s).marks.length,0);
s=fixture();s.userGachaPickupCollateral[0].stackLoseNum=0;
assert.equal(pool(s).marks.some(m=>m.pos===15),false);
s=fixture();delete s.userGachaDrawLog;s.userGacha.push({gachaId:5001868,num:5,createdAt:t+6});
assert.equal(pool(s).hits,null);
s=fixture();s.userGachaDrawLog=[{idx:1,gachaId:id,drawAt:t+1}];delete s.userGachaPickupCollateral;
assert.equal(pool(s).marks.length,0);assert.equal(pool(s).evidence[0].pos,null);
s=fixture();s.userGacha.push({gachaId:5001868,num:20,createdAt:t});delete s.userGachaDrawLog;
assert.equal(pool(s).hits,null);
console.log('draw trace ok');
