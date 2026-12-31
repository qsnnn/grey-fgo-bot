const assert=require('node:assert/strict');
require('./sites/qsnnn-connect/strength/catalog');
require('./sites/qsnnn-connect/strength/engine');
const musashi=101700,kintoki=700600;
const base={
 userSvtCollection:[{svtId:musashi,totalGetNum:6,status:2},{svtId:kintoki,totalGetNum:5,status:2}],
 userGacha:[[5000510,89],[5000512,1],[5000523,50],[5000524,340],[5000530,297],[5000560,11],[5002620,312]].map(([gachaId,num])=>({gachaId,num}))
};
const result=()=>Luck.analyze(base,'CN');
const get=id=>result().rows.find(x=>+x.id===id);
assert.equal(get(musashi).total,479);
assert.equal(get(kintoki).total,652);
assert.equal(get(musashi).qty,6);
assert.equal(get(kintoki).qty,5);
assert.equal(result().drawTotal,1100);
assert.equal(result().unknown.length,0);
assert.equal(get(musashi).list.at(-1).dual,true);
assert.equal(get(musashi).list.at(-1).upCount,8);
assert.equal(get(musashi).known,0);
base.userGacha.push({gachaId:5002481,num:63},{gachaId:5000915,num:10},{gachaId:5000914,num:12});
assert.equal(get(musashi).total,542);
assert.equal(get(kintoki).total,664);
base.userGacha.push({gachaId:5004503,num:0},{gachaId:5004504,num:0});
assert.equal(result().special.pools.length,0);
base.userSvt=[];
for(const i of [1,2]){
 const t=1798560000+i;
 base.userGacha.push({gachaId:5004502+i,num:11,createdAt:t});
 assert.equal(result().special.pools.length,i);
 assert.equal(get(musashi).qty,7-i);
 base.userSvt.push({id:i,svtId:musashi,createdAt:t});
 assert.equal(get(musashi).qty,6-i);
 assert.equal(get(kintoki).qty,5);
 assert.equal(get(musashi).total,542);
}
assert.equal(LUCK_CATALOG.pools.JP[50001241][3].length,8);
console.log('Mixed UP and account-specific bags passed');
// CN seasonal reruns use the campaign day, not a title or JP id offset.
{
 const numbers=id=>LUCK_CATALOG.pools.CN[id][3].map(s=>LUCK_CATALOG.units[s][2]);
 const fixtures=[[5001141,763,216],[5001283,315,136],[5001415,297,253],[5001267,286,106]];
 for(const [id,,no] of fixtures)assert.deepEqual(numbers(id),[no]);
 assert.deepEqual(numbers(5001266),[70]);
 assert.deepEqual(numbers(5001269),[12]);
 assert.deepEqual(numbers(5001150),[220]);
 assert.deepEqual(numbers(5001355),[209,161]);
 assert.deepEqual(numbers(5001104),[]);
 assert.equal(Luck.soloTarget('CN',5001290),0);
 assert.equal(Luck.soloTarget('CN',5000582),0);
 assert.equal(Luck.soloTarget('CN',5001416),0);
 assert.equal(LUCK_CATALOG.units[Luck.soloTarget('CN',5001434)][2],119);
 const input={userGacha:[...fixtures,[500099,80],[5001986,102],[5003762,123],[5001355,14],[5001194,13]]
    .map(([gachaId,num])=>({gachaId,num})),userSvtCollection:fixtures.map(([id])=>({svtId:Luck.soloTarget('CN',id),status:2,totalGetNum:5}))};
 const d=Luck.analyze(input,'CN');
 assert.equal(d.poolCount,5);
 assert.equal(d.drawTotal,1675);
 assert.equal(d.account.pulls,1993);
 assert.equal(d.account.paidPulls,0);
 assert.equal(d.unknown.length,0);
 assert.deepEqual(Luck.rank(d,5).map(r=>r.total),[286,297,315,763]);
 assert.deepEqual(Luck.rank(d,5,{},false,false,true).map(r=>r.total),[763,315,297,286]);
}
// Sweep both full regional catalogs. A named permanent SSR is never a
// limited ranking target, even when the campaign itself was time-limited.
{
 for(const region of ['CN','JP']){
  const {units,pools,sharedPickups,soloExtras}=LUCK_CATALOG;
  for(const [id,p] of Object.entries(pools[region])){
   const multi=sharedPickups[region][id],single=soloExtras[region][id];
   const ctx=region+' '+id;
   assert.notEqual(p[0],'unknown',ctx);
   if(p[0]!=='limited')continue;
   assert.ok(!p[5]&&(p[3].length||single||multi),ctx);
   assert.ok(p[3].every(s=>units[s][3]),ctx);
   if(single)assert.ok(!p[4]&&!p[3].length&&!units[single][3],ctx);
   if(multi){
    assert.ok(p[4]&&new Set(multi).size===multi.length&&multi.length>1,ctx);
    assert.deepEqual(multi.filter(s=>units[s][3]),p[3],ctx);
    assert.equal(Luck.soloTarget(region,id),0,ctx);
   }
  }
 }
 const roster=(r,id)=>(LUCK_CATALOG.sharedPickups[r][id]||LUCK_CATALOG.pools[r][id][3]).map(s=>LUCK_CATALOG.units[s][2]);
 assert.deepEqual(roster('CN',5000685),[142,60,144]);
 assert.deepEqual(roster('JP',50001951),[142,60,144]);
 assert.deepEqual(roster('JP',50001761),[161,77]);
 assert.deepEqual(roster('JP',50001751),[161]);
 assert.deepEqual(roster('JP',50010704),[139,189]);
 assert.deepEqual(roster('CN',5000723),[173,156]);
 assert.deepEqual(roster('JP',50006571),[216]);
 assert.deepEqual(roster('CN',5001024),[75,59]);
 assert.equal(LUCK_CATALOG.pools.CN[5002454][0],'selection');
 assert.equal(LUCK_CATALOG.pools.JP[50005071][0],'class');
 assert.equal(LUCK_CATALOG.pools.CN[500091][0],'story');
 const mixed=Luck.analyze({userGacha:[5000685,5001024,5002454,500091].map(gachaId=>({gachaId,num:11})),userSvtCollection:[]},'CN');
 assert.equal(mixed.account.pulls,44);
 assert.equal(mixed.drawTotal,11);
 assert.equal(mixed.account.ledger.find(p=>p.id===5000685).targets.length,3);
 assert.equal(mixed.account.ledger.find(p=>p.id===5001024).targets.length,2);
}
