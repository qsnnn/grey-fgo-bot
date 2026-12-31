const assert = require('node:assert/strict');
const dir='./sites/qsnnn-connect/strength/';
require(dir+'catalog.js');
require(dir+'engine.js');
require(dir+'scores.js');
assert.deepEqual(LUCK_SCORES,require('./astrbot_plugin_food_fgo/strength-data.json'));
for (const region of ['CN','JP']) {
 const db=LUCK_CATALOG.pools[region];
 const find=t=>+Object.keys(db).find(id=>db[id][0]===t);
 const sid=100100;
 const ordinary=region==='CN'?5004541:50001241;
 const bag=find('bag'),destiny=find('destiny');
 assert.ok(bag&&destiny);
 const payload={cache:{replaced:{
   userGacha:[{gachaId:bag,num:10},{gachaId:destiny,num:11},{gachaId:ordinary,num:11}],
   userSvtCollection:[{svtId:sid,totalGetNum:4,status:2}]}}};
 for(const full of [false,true]){
   if(full)payload.cache.summonHistory=[[destiny,11,Array.from({length:11},(_,i)=>[i<2?sid:1,0,1750000000])]];
   const d=Luck.analyze(payload,region),a=d.account;
   assert.equal(a.inclusiveRate,12.5);
   assert.equal(a.regularRate,(full?1:2)*100/11);
   assert.equal(a.paidPulls,21);
   assert.equal(a.paidHits,full?3:2);
   assert.equal(a.unresolved,full?1:2);
   assert.equal(a.ledger.reduce((n,r)=>n+r.excludedPulls,0),a.paidPulls);
   assert.equal(a.ledger.reduce((n,r)=>n+r.excludedHits,0),a.paidHits);
   assert.equal(a.ledger.find(r=>r.id===ordinary).excludedPulls,0);
   assert.equal(Luck.fiveStarRecords(d).length,full?2:0);
 }
}
console.log('CN and JP report, CSV ledger, double SSR and normal eleven-pull checks passed');

// Public data updates keep curated rotations, update both region tables and add no made-up scores.
const report=structuredClone(LUCK_CATALOG.report);
const overlay={schema:1,units:{},scores:{CN:{},JP:{}},pools:{CN:{},JP:{}},report,faces:{}};
overlay.pools.CN['59999879']=['destiny','测试必得',1,[],false,false];
overlay.report.CN.paid.push(59999879);
Luck.installCatalog(overlay);
const capture={userGacha:[{gachaId:59999879,num:11},{gachaId:5004541,num:88}],userSvtCollection:[{svtId:100100,totalGetNum:2,status:2}]};
assert.equal(Luck.analyze(capture,'CN').account.regularPulls,88);
assert.equal(Luck.analyze(capture,'JP').account.regularPulls,99);
assert.throws(()=>Luck.installCatalog({schema:0}));

// Standalone modal uses the same counted draws, with no shared-pool leakage.
const solo=n=>({upCount:1,dual:false,n,counted:n});
const row=(id,qty,...list)=>({id,no:id,qty,list,total:list.reduce((sum,p)=>sum+p.counted,0)});
const shared={upCount:2,dual:true,n:800,counted:800};
const sample={rows:[row(1,1,solo(49)),row(2,2,solo(30),solo(20)),row(3,3,solo(125),{...shared,real:true,hits:2}),
 row(4,2,solo(70),shared),row(5,1,solo(50)),row(6,2,solo(100)),row(7,1,shared),row(8,0,solo(90))]};
const result=Luck.struggle(sample);
assert.deepEqual(result.map(r=>[r.id,r.rank,r.avg]),[[3,1,125],[5,2,50],[6,2,50],[2,4,25]]);
assert.ok(result.every(r=>r.total===r.list.reduce((sum,p)=>sum+p.counted,0)));
assert.equal(Luck.struggle(sample,{5:1}).some(r=>r.id===5),false);
assert.equal(sample.rows[2].total,925);
const reward=106500;
const fromBag=Luck.analyze({cache:{replaced:{userGacha:[{gachaId:5004541,num:90},{gachaId:59999879,num:11}],
 userSvtCollection:[{svtId:reward,status:2,totalGetNum:2}]},
 summonHistory:[[59999879,11,Array.from({length:11},(_,i)=>[i?9403880:reward,0,1798543178])]]}},'CN');
assert.deepEqual(Luck.struggle(fromBag).map(r=>[r.total,r.qty]),[[90,1]]);
console.log('Single-UP threshold, shared pools, paid hits, filters and ties OK');
