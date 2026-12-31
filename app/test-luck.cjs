const assert=require('node:assert/strict');
require('./sites/qsnnn-connect/strength/catalog');
require('./sites/qsnnn-connect/strength/engine');
const pools=LUCK_CATALOG.pools.CN;
const [a,b]=pools[5001864][3];
assert.deepEqual([a,b].map(k=>LUCK_CATALOG.units[k][2]),[51,114]);
const bag=Object.keys(pools).find(k=>pools[k][0]==='bag');
assert(bag);
const base={userGacha:[{gachaId:5001864,num:88},{gachaId:bag,num:11},{gachaId:5001865,num:5}],
  userSvtCollection:[{svtId:a,totalGetNum:6},{svtId:b,totalGetNum:5}],userSvt:[]};
const parse=()=>Luck.analyze({cache:{replaced:base,updated:{userGacha:[{gachaId:5001864,num:25}]}}});
const d=parse();
assert.equal(d.drawTotal,30);assert.equal(d.rows.length,2);
assert.deepEqual(Luck.rank(d,5).map(x=>[x.total,x.qty,x.rank,x.tie]),[[30,6,1,true],[25,5,1,true]]);
assert.equal(Luck.rank(d,5,{[a]:2}).length,1);
assert.equal(Luck.rank(d,5,{},true).length,1);
assert.equal(Luck.rank(d,1)[0].avg,5);
base.userSvt.push({svtId:a,createdAt:pools[5001864][2]-1});
assert.equal(parse().excluded.length,1);
assert.throws(()=>Luck.analyze({cache:{updated:base}}));
base.userSvtCollection=[{svtId:a,treasureDeviceLv1:5}];
assert.ok(parse().warning);
console.log('Luck rules passed');
// Tie ranks must be recomputed in descending order, with the same filters.
const worstData={rows:[
 {id:1,no:1,qty:5,total:500,known:5},
 {id:2,no:2,qty:6,total:600,known:6},
 {id:3,no:3,qty:5,total:90,known:5},
 {id:4,no:4,qty:1,total:560,known:0}
]};
const worstRows=Luck.rank(worstData,5,{},false,false,true);
assert.deepEqual(worstRows.map(x=>[x.id,x.rank,x.tie]),[[1,1,true],[2,1,true],[3,3,false]]);
assert.equal(Luck.rank(worstData,1,{},false,false,true)[0].id,4);
assert.equal(Luck.rank(worstData,1,{},false,true,true)[0].id,1);
assert.equal(Luck.rank(worstData,5)[0].id,3);
assert.deepEqual(Luck.rank(worstData,5,{2:1},true,false,true).map(x=>x.id),[2,1,3]);
