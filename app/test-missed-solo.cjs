'use strict';
const assert=require('node:assert/strict');
const dir='./sites/qsnnn-connect/strength/';
require(dir+'catalog.js');
require(dir+'engine.js');
for(const region of ['CN','JP']){
 const db=LUCK_CATALOG.pools[region];
 const all=Object.keys(db).map(Number);
 const pool=(sid)=>all.filter(i=>Luck.soloTarget(region,i)===sid);
 const [a,b]=pool(704000);
 const [c]=pool(501900);
 const bag=all.find(i=>db[i][0]==='bag');
 const dual=all.find(i=>db[i][4]&&db[i][3].length);
 const destiny=all.find(i=>db[i][0]==='destiny');
 assert.ok(a&&b&&c&&bag&&dual&&destiny);
 const userGacha=[[a,50],[b,11],[c,1],[bag,11],[dual,480],[destiny,11]].map(([gachaId,num])=>({gachaId,num}));
 const book=[{svtId:100100,status:2},{svtId:704000,status:1,totalGetNum:0}];
 const base={userGacha,userSvtCollection:book};
 const run=(extra={},fields={})=>Luck.analyze({cache:{replaced:{...base,...extra},...fields}},region).missed;
 assert.deepEqual(run().map(x=>[x.id,x.total,x.list.length]),[[704000,61,2],[501900,1,1]]);
 assert.equal(run({userSvtCollection:undefined}),null);
 assert.deepEqual(run({}, {updated:{userGacha:[{gachaId:b,num:20}]}}).map(x=>x.total),[70,1]);
 for(const evidence of [
   {userSvt:[{id:1,svtId:704000}]},{userSvtStorage:[{id:2,svtId:704000}]},
   {userSvtFirstGetTime:[{svtId:704000,getTime:1700000000}]},
   {userSvtCollection:[{svtId:704000,totalGetNum:1}]},
   {userSvtCollection:[{svtId:704000,status:2}]}]){
   assert.deepEqual(run(evidence).map(x=>x.id),[501900]);
 }
 const hit=[704000,0,1750000000];
 for(const key of ['summonHistory','summonPartial']){
   assert.deepEqual(run({}, {[key]:[[bag,1,[hit]]]}).map(x=>x.id),[501900]);
 }
 assert.equal(run({userGacha:[{gachaId:a,num:0}]}).length,0);
}
console.log('CN/JP missing solo SSRs, multi-pool totals, paid/dual exclusions and ownership OK');
