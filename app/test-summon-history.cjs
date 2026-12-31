const assert=require('node:assert/strict');
require('./sites/qsnnn-connect/strength/catalog');
require('./sites/qsnnn-connect/strength/engine');
const t=1798543178,up=5004541,bag=5004531,sid=106500;
const base={userGacha:[{gachaId:up,num:22,createdAt:t},{gachaId:bag,num:11,createdAt:t+50}],
 userSvtCollection:[{svtId:sid,status:2,totalGetNum:2},{svtId:106100,status:2,totalGetNum:2}],
 userSvtCoin:[{svtId:sid,updatedAt:t+50}],
 userGachaPickupCollateral:[{type:1,rarity:5,gachaPickupCollateralGroupId:1,getNum:1,stackLoseNum:0,createdAt:t,updatedAt:t+1}]};
function pulls(n,start,ids,unit){
 return Array.from({length:n},(_,i)=>[ids.includes(i+1)?unit:9403880,i===13?1:0,start+Math.floor(i/11)]);
}
const packs=[[up,22,pulls(22,t,[3,14],sid)],[bag,11,pulls(11,t+50,[2,9],106100)]];
const analyze=()=>Luck.analyze({cache:{replaced:base,summonHistory:packs}},'CN');
const d=analyze();
assert.deepEqual(d.rows[0].list[0].marks.map(x=>[x.pos,x.cost,x.pity]),[[3,3,false],[14,11,true]]);
assert.equal(d.account.paidHits,2);
assert.equal(d.account.paidPulls,11);
assert.equal(d.account.regularHits,2);
assert.equal(d.account.regularPulls,22);
assert.equal(d.account.unresolved,0);
assert.equal(d.special.byUnit[sid],undefined);
assert.deepEqual(d.special.byUnit[106100].map(x=>x.pos),[2,9]);
assert.equal(Luck.rank(d,1,{},false,false,true)[0].qty,2);
base.userGachaDrawHistory=[2,1].flatMap(batch=>[
 {gachaId:up,userGachaHistoryId:batch,idx:(2-batch)*12+1,objectId:3,giftType:2,num:50},
 ...packs[0][2].slice((batch-1)*11,batch*11).map(([objectId,flag,createdAt],i)=>({
   gachaId:up,idx:(2-batch)*12+2+i,objectId,createdAt,userGachaHistoryId:batch,giftType:1,num:1,isHitPickupCollateral:!!flag}))]);
const raw=Luck.analyze(base,'CN');
assert.deepEqual(raw.history.get(up).hits.map(h=>h.pos),[3,14]);
base.userGachaDrawHistory.pop();
assert.equal(Luck.analyze(base,'CN').history.size,0);
packs[0][1]=11;packs[0][2].length=11;
assert.equal(analyze().rows[0].list[0].marks[0].pos,3);
const destiny=Object.keys(LUCK_CATALOG.pools.CN).find(k=>LUCK_CATALOG.pools.CN[k][0]==='destiny');
assert.ok(destiny);
packs[1][0]=+destiny;base.userGacha[1].gachaId=+destiny;
assert.equal(analyze().account.paidHits,2);
console.log('History, bonus, shared batch ordering, pity, two guaranteed SSRs, partial and raw imports OK');

// A truncated history proves the drops, not their absolute positions.
const observed=pulls(506,t,[66,247,490,501,504],sid);
const snapshot={replaced:{userGacha:[{gachaId:up,num:603,createdAt:t-100}]},
 summonPartial:[[up,506,observed]]};
const details=()=>Luck.fiveStarRecords(Luck.analyze({cache:snapshot},'CN'));
assert.equal(details().length,5);
assert.ok(details().every(x=>x.pos===null&&x.ord===null&&
 x.coverage==='已存 506/603 抽'&&x.pity===false&&x.name==='领主洛格雷斯'));
assert.deepEqual(details().map(x=>x.cost),[11,3,243,181,null]);
assert.ok(details().every(x=>x.estimatedPos&&x.costText===(x.cost==null?'耗 66～163 抽':'耗 '+x.cost+' 抽')));
assert.equal(Luck.analyze({cache:snapshot},'CN').history.size,0);
assert.equal(details()[0].historyNote,'本池实录 5 张 · 本池缺 97 抽记录');
assert.deepEqual(details().filter(x=>x.multiText==='同秒 2 张').map(x=>x.estimatedPos),[598,601]);
const six=structuredClone(snapshot);
six.replaced.userSvtCollection=[{svtId:sid,status:2,totalGetNum:6}];
const compare=()=>Luck.fiveStarRecords(Luck.analyze({cache:six},'CN'));
assert.equal(compare()[0].historyNote,'本池实录 5 张 · 全账号图鉴累计 6 张 · 本池缺 97 抽记录');
six.replaced.userGachaPickupCollateral=[{type:1,rarity:5,gachaPickupCollateralGroupId:9,createdAt:t-100,updatedAt:t+45,getNum:6,stackLoseNum:2}];
assert.equal(compare().length,5);
assert.equal(compare().filter(x=>x.historyNote).length,1);
assert.match(compare()[0].historyNote,/UP 计数 6 张/);
six.replaced.userGacha.push({gachaId:bag,num:11,createdAt:t-100});
assert.doesNotMatch(compare()[0].historyNote,/UP 计数/);
snapshot.summonHistory=[[up,66,observed.slice(0,66)]];
assert.equal(details().length,5);
assert.deepEqual(details().filter(x=>x.pos).map(x=>x.pos),[66]);
snapshot.summonHistory=[[up,603,[...observed,...pulls(97,t+50,[],sid)]]];
assert.deepEqual(details().map(x=>x.pos),[501,504,490,247,66]);
assert.deepEqual(Luck.fiveStarRecords(Luck.analyze(base,'CN')).map(x=>x.pos),[null,null]);
console.log('Partial, prefix overlap, complete recovery and raw history OK');
snapshot.replaced.userSvtCollection=[{svtId:sid,status:2,totalGetNum:5}];
const stats=()=>Luck.analyze({cache:snapshot},'CN');
delete snapshot.summonHistory;
assert.equal(Luck.rank(stats(),5)[0].avg,101.2);
assert.equal(stats().rows[0].sample,true);
snapshot.summonHistory=[[up,603,pulls(603,t,[66,247,490,501,506],sid)]];
assert.equal(stats().rows[0].sample,undefined);
assert.equal(stats().rows[0].total,506);
assert.equal(stats().rows[0].rawTotal,603);
assert.equal(stats().account.regularPulls,603);
assert.equal(Luck.rank(stats(),5,{},false,false,true)[0].avg,101.2);
console.log('Last-copy cutoff, sample denominators and unchanged account totals OK');

// A different SSR consumes the gap since the preceding SSR, even when
// both were pulled in the same multi. Copies are still per servant.
for(const region of ['CN','JP']){
 const poolId=region==='CN'?up:50001241;
 const kashin=604900,altria=100100;
 const seq=pulls(22,t,[3,14,20],sid);
 seq[4][0]=kashin;seq[8][0]=altria;seq[11][0]=kashin;
 seq[20][0]=altria;
 const data=Luck.analyze({cache:{
   replaced:{userGacha:[{gachaId:poolId,num:22,createdAt:t},{gachaId:bag,num:11,createdAt:t+50}],
    userSvtCollection:[{svtId:sid,totalGetNum:3,status:2},{svtId:kashin,totalGetNum:2,status:2},{svtId:altria,totalGetNum:2,status:2}]},
   summonHistory:[[poolId,22,seq],[bag,11,pulls(11,t+50,[2,9],106100)]]}},region);
 const all=Luck.fiveStarRecords(data);
 const sorted=all.filter(x=>x.poolId===poolId).sort((a,b)=>a.pos-b.pos);
 assert.deepEqual(sorted.map(x=>[x.pos,x.ord,x.cost]),[
   [3,1,3],[5,1,2],[9,1,4],[12,2,3],[14,2,2],[20,3,6],[21,2,1]]);
 assert.equal(sorted[1].name,'果心居士');
 assert.equal(sorted[4].pity,true);
 assert.deepEqual(all.filter(x=>x.poolId===bag).map(x=>x.cost),[2,7]);
 if(region==='CN'){
   const target=Luck.rank(data,1).find(x=>+x.id===sid);
   assert.deepEqual(target.list[0].marks.map(x=>x.cost),[3,2,6]);
   assert.equal(target.total,11);
   assert.equal(target.rawTotal,22);
   assert.equal(data.account.regularPulls,22);
   assert.equal(target.avg,11/3);
 }
}
console.log('All SSRs reset draw intervals, with independent pool and copy counters OK');

// An older 46-multi snapshot can support estimates, not a fabricated prefix.
const tail=pulls(506,t,[248,273,319,503],sid);
tail[247][0]=604900;
const missing={replaced:{userGacha:[{gachaId:up,num:563}]},summonPartial:[[up,506,tail]]};
const intervals=()=>Luck.fiveStarRecords(Luck.analyze({cache:missing},'CN')).reverse();
assert.deepEqual(intervals().map(h=>[h.estimatedPos,h.cost]),[[305,null],[330,25],[376,46],[560,184]]);
assert.ok(intervals().every(h=>h.pos===null&&h.ord===null&&h.positionText.includes('推算')));
assert.deepEqual(intervals().map(h=>h.costText),['耗 248～305 抽','耗 25 抽','耗 46 抽','耗 184 抽']);
missing.summonRuns=[[up,506,[0]]];
assert.deepEqual(intervals().map(h=>h.cost),[null,25,46,184]);
assert.equal(intervals()[1].costText,'耗 25 抽');
missing.summonRuns=[[up,506,[0,286]]];
assert.deepEqual(intervals().map(h=>h.cost),[null,25,null,184]);
assert.deepEqual(intervals().map(h=>h.costText),['耗 248～305 抽','耗 25 抽','耗 33～103 抽','耗 184 抽']);
assert.ok(intervals().every(h=>h.estimatedPos===null));
missing.summonRuns=[[up,506,[0,600]]];
assert.ok(intervals().every(h=>h.cost===null));
console.log('Truncated window, spook, distinct runs and invalid metadata OK');


// A game marker and a measured UP threshold are separate facts.
const series=pulls(507,t,[65,80,100,430,502],sid);
const window607={replaced:{userGacha:[{gachaId:up,num:607}]},summonPartial:[[up,507,series]]};
const check607=()=>Luck.fiveStarRecords(Luck.analyze({cache:window607},'CN'));
assert.deepEqual([check607().at(-1).cost,check607().at(-1).costText],[null,'耗 65～165 抽']);
const target607=()=>check607().find(r=>r.estimatedPos===530);
assert.deepEqual([target607().cost,target607().pity,target607().pityLabel],[330,false,'达保底线']);
assert.equal(Luck.pitySummary(check607()),'标记 0 次 · 另达线 1 次');
series[299][0]=604900;
assert.equal(target607().cost,130);
assert.ok(target607().atLimit);
series[429][1]=1;
assert.equal(target607().pityLabel,'触发保底');
assert.equal(Luck.pitySummary(check607()),'1 次');
series[429][1]=0;
window607.summonRuns=[[up,507,[0,200]]];
assert.ok(check607().every(r=>!r.atLimit));
delete window607.summonRuns;
series[299][0]=sid;
assert.ok(check607().every(r=>!r.atLimit));
series[299][0]=9403880;
series[429][0]=604900;
assert.equal(target607().cost,330);
assert.ok(!target607().atLimit);
const full330=pulls(330,t,[330],sid);
const check330=gid=>Luck.fiveStarRecords(Luck.analyze({cache:{replaced:{userGacha:[{gachaId:gid,num:330}]},summonHistory:[[gid,330,full330]]}},'CN'))[0];
assert.ok(check330(up).atLimit);
assert.ok(!check330(bag).atLimit);
console.log('Separate UP threshold, spook reset, missing batches and explicit pity marker OK');
