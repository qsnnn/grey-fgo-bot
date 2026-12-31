const assert=require('node:assert/strict');
require('./sites/qsnnn-connect/strength/catalog.js');
require('./sites/qsnnn-connect/strength/engine.js');
for(const region of ['CN','JP']){
 const config=LUCK_CATALOG.report[region];
 const shared=region==='CN'?5000524:50001241;
 const [bag,destiny]=region==='CN'?[5004503,5003426]:[50003951,50024111];
 const sample={
  userGacha:[{gachaId:shared,num:340},{gachaId:1,num:400},
   {gachaId:config.friend.at(-1),num:50},{gachaId:bag,num:0},
   {gachaId:99999999,num:31}],
  userSvtCollection:[[101700,6],[700600,5],[800100,2],[2801200,5],[106500,3],[200200,4,1]]
   .map(([svtId,totalGetNum,status=2])=>({svtId,totalGetNum,status}))
 };
 const analyze=()=>Luck.analyze(sample,region);
 const hits=region==='CN'?11:14;
 const a=analyze();
 assert.equal(a.account.hits,hits);
 assert.equal(a.account.bags,0);
 assert.equal(a.account.pulls,371);
 assert.equal(a.account.unknown,1);
 assert.equal(a.account.skipped.length,region==='CN'?1:0);
 assert.equal(a.account.rate,hits*100/371);
 assert.equal(a.rows.filter(row=>row.total===340).length,2);
 for(const [i,gachaId] of [bag,destiny].entries()){
  sample.userGacha.push({gachaId,num:11});
  const x=analyze().account;
  assert.equal(x.bags,i+1);
  assert.equal(x.inclusiveRate,hits*100/(371+11*(i+1)));
  assert.equal(x.rate,(hits-i-1)*100/371);
  assert.equal(x.regularPulls,371);
  assert.equal(x.paidPulls,11*(i+1));
 }
 delete sample.userSvtCollection[0].totalGetNum;
 assert.equal(analyze().account.rate,null);
}
console.log('Chaldea summon report checks passed');
