const assert=require('node:assert/strict');
require('./sites/qsnnn-connect/strength/catalog');
require('./sites/qsnnn-connect/strength/engine');
const t=1780000000,sid=700600,up=5001865,bag=59000004;
function fixture(total=6){
 return {userGacha:[{gachaId:up,num:150,createdAt:t-100},{gachaId:bag,num:11,createdAt:t}],
 userSvtCollection:[{svtId:sid,totalGetNum:total}],
 userSvt:[{id:1,svtId:sid,createdAt:t,treasureDeviceLv1:5}],
 userSvtFirstGetTime:[{svtId:sid,getTime:t}],
 userGachaDrawLog:[{gachaId:bag,idx:1,drawAt:t}]};
}
const analyze=s=>Luck.analyze(s,'CN');
let s=fixture(),d=analyze(s);
assert.equal(d.owned[sid],5);
assert.equal(d.drawTotal,150);
assert.equal(d.special.removed,1);
assert.equal(Luck.rank(d,5)[0].avg,30);
assert.equal(Luck.rank(d,5,{[sid]:1}).length,0);
assert.equal(Luck.rank(d,1,{[sid]:1})[0].qty,4);
assert.equal(Luck.rank(analyze(fixture(5)),5).length,0);
assert.equal(analyze(fixture(1)).rows.length,0);
assert.equal(Luck.rank(d,1,{},false,true).length,0);
s.userSvtStorage=[s.userSvt[0],{id:2,svtId:sid,createdAt:t}];
assert.equal(analyze(s).special.removed,2);
s.userSvt=[];s.userSvtStorage=[];
assert.equal(analyze(s).special.removed,1);
delete s.userSvtFirstGetTime;
assert.equal(analyze(s).special.removed,0);
s=fixture();s.userGachaDrawLog.push({gachaId:up,drawAt:t,idx:2});
assert.equal(analyze(s).special.removed,0);
assert.equal(analyze(s).rows[0].located,0);
s=fixture();delete s.userGacha[1].createdAt;
assert.equal(analyze(s).special.removed,1);
delete s.userGachaDrawLog;
assert.equal(analyze(s).special.removed,0);
assert.ok(analyze(s).special.missing);
s=fixture();s.userGacha[1].gachaId=5003426;delete s.userGachaDrawLog;
assert.equal(analyze(s).rows[0].removed[0].kind,'destiny');
s=fixture();s.userGachaPickupCollateral=[{type:1,rarity:5,getNum:5,stackLoseNum:7,createdAt:t-100,updatedAt:t-30,gachaPickupCollateralGroupId:3}];
assert.equal(Luck.rank(analyze(s),5,{},false,true)[0].known,5);
s.userGachaPickupCollateral[0].getNum=4;
assert.equal(Luck.rank(analyze(s),5).length,0);
assert.equal(analyze(s).rows[0].unmatched,1);
assert.equal(analyze(s).rows[0].removed.length,1);
s=fixture();s.userGacha[1].createdAt=t-500;s.userSvt[0].createdAt=t-500;s.userSvtFirstGetTime[0].getTime=t-500;
delete s.userGachaDrawLog;
const dual=Object.entries(LUCK_CATALOG.pools.JP).find(([,p])=>p[0]==='limited'&&!p[5]&&p[3].includes(sid));
const jpBag=Object.entries(LUCK_CATALOG.pools.JP).find(([,p])=>p[0]==='bag');
s.userGacha[0].gachaId=dual[0];s.userGacha[1].gachaId=jpBag[0];
assert.equal(Luck.rank(Luck.analyze(s,'JP'),5)[0].qty,5);
// Equal counts are not evidence of a paid banner. The ledger preserves the actual counts.
for(const [region,normal,lucky,order] of [['CN',5000510,5004503,5003426],['JP',50001241,50003951,50024111]]){
 const snapshot={userGacha:[normal,lucky,order,99999999].map(gachaId=>({gachaId,num:11})),
   userSvtCollection:[{svtId:101700,totalGetNum:6,status:2}]};
 const run=()=>Luck.analyze(snapshot,region);
 const out=run();
 assert.deepEqual(out.account.ledger.map(x=>[x.note,x.n]),[['',11],['福袋',11],['命运召唤',11],['',11]]);
 assert.equal(out.account.pulls,44);
 assert.equal(out.account.bags,2);
 assert.equal(out.drawTotal,11);
 assert.equal(out.special.removed,0);
 snapshot.userGacha[1].num=10;
 assert.equal(run().special.pools.find(e=>e.id===lucky).note,'福袋');
 snapshot.userGacha[1].num=0;
 assert.equal(run().special.pools.some(e=>e.kind==='bag'),false);
}
s=fixture();
s.userSvt.push({id:2,svtId:sid,createdAt:t});
assert.deepEqual(Luck.specialNotes(analyze(s).special.byUnit[sid]),['福袋 #'+bag+' · 11 抽 · 扣 2 宝（推算）']);
s.userGacha.pop();
assert.deepEqual(Luck.specialNotes(analyze(s).special.byUnit[sid]),['福袋 #'+bag+' · 仅有日志 · 扣 2 宝（推算）']);
console.log('CN + JP special banner exclusions and labels passed');

for(const banner of [5004531,5003426]){
 const z={
  userSvtCollection:[{svtId:106100,totalGetNum:2,status:2},{svtId:700600,totalGetNum:1,status:2}],
  userGacha:[[5003536,7],[5003782,2],[5003966,3],[5004150,1],[banner,11]].map(([gachaId,num])=>({gachaId,num,createdAt:gachaId===banner?1798543178:1797100000})),
  userSvt:[{svtId:106100,id:1,createdAt:1797205632},{svtId:700600,id:2,createdAt:1798543178}],
  userSvtCoin:[{svtId:106100,updatedAt:1798543178},{svtId:700600,updatedAt:1798543178}]
 };
 const result=analyze(z);
 assert.equal(result.account.paidHits,2);
 assert.equal(result.account.regularRate,100/13);
 assert.equal(result.account.rate,100/13);
 assert.equal(result.account.inclusiveRate,300/24);
 assert.equal(Luck.rank(result)[0].avg,13);
 assert.equal(Luck.rank(result,2).length,0);
 assert.equal(result.rows[0].removed[0].source,'硬币推断');
 z.userSvt.push({id:3,svtId:106100,createdAt:1798543178});
 assert.equal(analyze(z).account.paidHits,2);
 z.userSvt.pop();
 z.userSvtCoin[0].updatedAt++;
 assert.equal(analyze(z).account.paidHits,1);
 z.userSvtCoin[0].updatedAt--;
 z.userGacha[0].createdAt=1798543178;
 assert.equal(analyze(z).account.unresolved,1);
}
