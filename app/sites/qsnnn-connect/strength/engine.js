'use strict';
globalThis.Luck = (() => {
 const {units,pools}=LUCK_CATALOG;
 const int=x=>Number.isSafeInteger(+x)&&+x>0?+x:0;
 function extract(input,depth=0){
   if(depth>5||!input)return;
   if(typeof input==='string'){try{return extract(JSON.parse(input.replace(/^\uFEFF/,'').trim()),depth+1)}catch{return}}
   const cache=input.cache||input;
   const base=cache.replaced||cache;
   if(['userGacha','userSvt','userSvtCollection'].some(k=>Array.isArray(base[k])))return {cache,base,updates:cache.updated||{},time:cache.serverTime};
   for(const k of ['body','data','response','result','content','text']){const part=extract(input[k],depth+1);if(part)return part}
 }
 function date(t,region){
   return new Date((t+(region==='JP'?9:8)*3600)*1000).toISOString().slice(0,10).replaceAll('-','.');
 }
 // All positions are one-based within one banner, never inferred from idx.
 const natural=x=>/^\d+$/.test(String(x))&&Number.isSafeInteger(+x)?+x:null;
 const ts=x=>int(x)<4102444800?int(x):0;
 function index(items,key){
   const map=new Map();
   for(const item of items){
     const k=key(item);if(!k)continue;
     if(!map.has(k))map.set(k,[]);
     map.get(k).push(item);
   }
   return k=>map.get(k)||[];
 }
 // Stored rows are validated chronological prefixes. Raw history is newest
 // batch first, but each multi keeps its original order.
 function readHistory(cache,raw,draws,region){
   const totals=new Map(draws.map(x=>[int(x.gachaId),int(x.num)]));
   const meta=LUCK_CATALOG.report[region];
   const out=new Map(),ssr=new Set([...meta.eligible,...meta.pending]);
   // Unknown starting positions do not prevent measuring the distance
   // between SSRs within the same continuous run.
   const partial=new Map(),prefixes=new Map();
   const runs=new Map();
   if(Array.isArray(cache.summonRuns))for(const item of cache.summonRuns){
     if(!Array.isArray(item))continue;
     const [id,n,offsets]=item;
     const valid=Array.isArray(offsets)&&offsets[0]===0&&offsets.every((v,i)=>
       Number.isSafeInteger(v)&&v>=0&&v<n&&(!i||v>offsets[i-1]));
     runs.set(id+'/'+n,valid?offsets:[]);
   }
   // A 500-draw display window can include the rest of the oldest multi.
   // This shape is evidence for a suffix, not proof of the absolute offset.
   function looksLikeTail(seq){
     if(seq.length<500||seq.length>510)return false;
     let i=0;
     while(i<seq.length){
       let end=i+1;
       while(end<seq.length&&seq[end]?.[2]===seq[i]?.[2])end++;
       if(![1,2,11].includes(end-i)||(!i&&seq.length-end>=500))return false;
       i=end;
     }
     return true;
   }
   function add(id,n,seq,unanchored=false,offsets){
     if(!n||n>totals.get(id)||!totals.has(id)||!Array.isArray(seq)||seq.length!==n||
        n<=(out.get(id)?.n||0))return;
     const prefix=prefixes.get(id)||[];
     if(unanchored&&(n<=(partial.get(id)?.n||0)||prefix.some((r,i)=>
       !Array.isArray(seq[i])||+seq[i][0]!==+r[0]||seq[i][1]!==r[1]||+seq[i][2]!==+r[2])))return;
     const hits=[],copies=new Map();
     const tail=unanchored&&!prefix.length&&n<totals.get(id)&&
       (offsets===undefined||offsets.length===1)&&looksLikeTail(seq);
     const breaks=new Set(offsets||[]);
     const canMeasure=breaks.has(0)||tail;
     // Count in banner order, before filtering by servant or sorting by time.
     // Every SSR servant ends one interval, including spooks and shared UPs.
     // After the ninth anniversary a single-UP banner restarts its
     // 330 counter only on the featured SSR. Preserve the game flag separately.
     const pool=pools[region][id],anniversary=pools[region][region==='CN'?5002906:50024121];
     const target=pool?.[0]==='limited'&&!specialKind(pool)&&!pool[4]&&!pool[5]&&
       pool[2]>=anniversary?.[2]&&pool[3]?.length===1?int(pool[3][0]):0;
     let previous=unanchored?null:0,previousUP=previous;
     // Minimum within a known run, maximum since the last observed SSR
     // with all unobserved rolls assigned to that gap.
     let runStart=prefix.length,lastSeen=out.get(id)?.hits.at(-1)?.pos||0;
     const missing=totals.get(id)-n;
     for(let i=0;i<n;i++){
       const r=seq[i];
       if(!Array.isArray(r)||!int(r[0])||!ts(r[2])||i&&+r[2]<+seq[i-1][2])return;
       if(unanchored&&i<prefix.length)continue;
       if(unanchored&&breaks.has(i)){previous=previousUP=null;runStart=i}
       const sid=int(r[0]);
       if(ssr.has(sid)){
         const flag=r[1]===1?true:r[1]===0?false:null;
         copies.set(sid,1+(copies.get(sid)||0));
         const cost=previous==null||(unanchored&&!canMeasure)?null:i+1-previous;
         const atLimit=flag!==true&&sid===target&&previousUP!=null&&
           (!unanchored||canMeasure)&&i+1-previousUP===330;
         if(sid===target)previousUP=i+1;
         let costRange=null;
         if(cost==null&&unanchored&&missing>0&&offsets?.length!==0){
           const lo=canMeasure?i+1-runStart:1,hi=i+1-lastSeen+missing;
           costRange=lo+'～'+hi;
         }
         lastSeen=i+1;
         hits.push({atLimit,costRange,ord:unanchored?null:copies.get(sid),id:sid,name:units[sid]?.[0]||String(sid),cls:units[sid]?.[1]||'',
           pos:unanchored?null:i+1,cost,estimatedPos:tail?totals.get(id)-n+i+1:null,
           t:ts(r[2]),pity:flag,real:true,source:'实录'});
         previous=i+1;
       }
     }
     if(unanchored){partial.set(id,{n,hits,total:totals.get(id)});return}
     prefixes.set(id,seq);
     out.set(id,{n,hits,full:n===totals.get(id),end:ts(seq.at(-1)[2])});
   }
   if(Array.isArray(cache.summonHistory))for(const row of cache.summonHistory){
     if(Array.isArray(row))add(int(row[0]),int(row[1]),row[2]);
   }
   const groups=new Map();
   for(const r of raw.sort((a,b)=>a.idx-b.idx)){
     if(+r.giftType!==1||+r.gachaExtraGiftBonusType>0||!int(r.idx)||!r.userGachaHistoryId||+r.num!==1)continue;
     const id=int(r.gachaId);
     if(!groups.has(id))groups.set(id,new Map());
     const pool=groups.get(id),key=r.createdAt+'/'+r.userGachaHistoryId;
     if(!pool.has(key))pool.set(key,[]);
     const flag=r.isHitPickupCollateral;
     pool.get(key).push([r.objectId,flag===true||flag===1||flag==='1'?1:flag===false||flag===0||flag==='0'?0:-1,r.createdAt]);
   }
   const continuous=raw.every((r,i)=>int(r.idx)&&(!i||+r.idx===+raw[i-1].idx+1));
   for(const [id,batches] of groups){
     const seq=[...batches.values()].reverse().flat();
     add(id,seq.length,seq,seq.length!==totals.get(id),continuous?[0]:[]);
   }
   if(Array.isArray(cache.summonPartial))for(const row of cache.summonPartial){
     if(Array.isArray(row))add(int(row[0]),int(row[1]),row[2],true,runs.get(row[0]+'/'+row[1]));
   }
   return {history:out,partial};
 }
 function fiveStarRecords(data){
   const result=[];
   for(const [poolId,h] of [...data.history,...(data.partial||[])]){
     const pool=pools[data.region][poolId],kind=specialKind(pool);
     const conflict=pool?.[0]==='story'&&pool[5]&&data.unknown.some(x=>x.id===poolId);
     for(const hit of h.hits){
       const coverage=hit.pos!=null?'':h.n<h.total?'已存 '+h.n+'/'+h.total+' 抽':'起点待核';
       const positionText=hit.pos!=null?'第 '+hit.pos+' 抽':hit.estimatedPos?'推算第 '+hit.estimatedPos+' 抽':'抽位未知';
       const value=hit.cost??hit.costRange;
       const costText=value==null?'耗抽未知':'耗 '+value+' 抽';
       const stamp=new Date((hit.t+(data.region==='JP'?9:8)*3600)*1000).toISOString();
       const type=kind==='destiny'?'命定召唤':labels[kind]||(pool?(pool[0]==='story'?'剧情池':'普通池'):'未分类');
       result.push({...hit,poolId,poolTitle:conflict?'卡池待核':pool?.[1]||'未收录卡池',type:conflict?'未分类':type,coverage,positionText,costText,
         stamp:stamp.slice(0,10)+' '+stamp.slice(11,19),aliases:units[hit.id]?.[4]||[],
         rarity:5,label:type,pityLabel:pityText(hit)});
     }
   }
   result.sort((a,b)=>b.t-a.t||a.poolId-b.poolId||a.pos-b.pos);
   // Compare the unfiltered ledger with independent totals. A discrepancy
   // never creates a draw, a timestamp, a pity flag or an extra ordinal.
   const key=r=>r.poolId+'/'+r.id;
   const byUnit=index(result,key),bySecond=index(result,r=>key(r)+'/'+r.t);
   const ranked=new Map((data.rows||[]).map(x=>[+x.id,x]));
   for(const r of result){
     const same=bySecond(key(r)+'/'+r.t).length;
     if(same>1)r.multiText='同秒 '+same+' 张';
     const sample=data.partial?.get(r.poolId),hits=byUnit(key(r));
     if(!sample||hits[0]!==r)continue;
     const targets=pools[data.region][r.poolId]?.[3];
     const up=Array.isArray(targets)&&targets.some(id=>+id===r.id);
     if(!up&&hits.length<2)continue;
     const gap=sample.total-sample.n;
     const parts=['本池实录 '+hits.length+' 张'];
     const p=ranked.get(r.id)?.list.find(x=>x.id===r.poolId);
     if(up&&targets.length===1&&p?.group&&!p.shared&&!p.dual&&!p.issue&&
        p.groupHits===p.hits&&p.hits>hits.length&&p.hits<=hits.length+gap){
       parts.push('UP 计数 '+p.hits+' 张');
     }
     if(data.copies?.[r.id])parts.push('全账号图鉴累计 '+data.copies[r.id]+' 张');
     if(gap>0)parts.push('本池缺 '+gap+' 抽记录');
     r.historyNote=parts.join(' · ');
   }
   return result;
 }
 function pityText(m){
   return m.pity===true?'触发保底':m.atLimit?'达保底线':m.pity===false?'未触发保底':'保底未知';
 }
 function pitySummary(records){
   const flagged=records.filter(r=>r.pity===true).length,limit=records.filter(r=>r.atLimit).length;
   return limit?'标记 '+flagged+' 次 · 另达线 '+limit+' 次':flagged+' 次';
 }
 function basis(m){
   return m.real?'实录 · '+pityText(m)+(m.atLimit?'（UP 间隔 330 抽，履历未标记）':''):
     '推算 · '+(m.method||m.source||'时间匹配')+' · 保底未知';
 }
 function realMarks(h,id){
   const hits=h.hits.filter(x=>x.id===+id);
   return hits.map(x=>({...x,low:x.pos,high:x.pos,method:basis(x)}));
 }
 function tracing(draws,logs,counters,cards,first,history){
   const logsAt=index(logs,x=>ts(x.drawAt)),poolLogs=index(logs,x=>int(x.gachaId));
   const starts=index(draws,x=>ts(x.createdAt));
   const limits=index(counters,x=>ts(x.createdAt));
   const times=index(cards,x=>int(x.svtId));
   const safeTime=t=>t&&logsAt(t).length===1;
   function inspect(row){
     const acquired=new Set(times(+row.id).map(c=>ts(c.createdAt)).filter(Boolean));
     if(first[row.id])acquired.add(first[row.id]);
     for(const p of row.list){
       const records=poolLogs(p.id).slice().sort((a,b)=>a.drawAt-b.drawAt);
       p.logCount=records.length;
       p.evidence=[];p.hits=null;p.marks=[];
       const h=history.get(p.id);
       if(h?.full){
         p.real=true;p.marks=realMarks(h,row.id);p.hits=p.marks.length;p.end=h.end;
         p.last=p.marks.at(-1)?.pos;delete p.shared;
         continue;
       }
       const ticks=records.map(x=>ts(x.drawAt));
       const full=p.n===ticks.length&&ticks.every(safeTime)&&(!p.begin||ticks[0]===p.begin);
       const deduced=ticks.flatMap((t,i)=>safeTime(t)&&acquired.has(t)?[{pos:full?i+1:null,t}]:[]);
       const candidates=limits(p.begin);
       const group=candidates.length===1&&starts(p.begin).length===1?candidates[0]:null;
       if(group){
         p.group=int(group.gachaPickupCollateralGroupId);
         p.end=ts(group.updatedAt);
         const hits=natural(group.getNum),tail=natural(group.stackLoseNum);
         p.groupHits=hits;p.tail=tail;
         // Several rotating banners can share a guarantee, even under different IDs.
         const others=row.list.filter(q=>q.id!==p.id&&(
            (q.begin>=p.begin&&q.begin<=p.end&&!limits(q.begin).length)||
            poolLogs(q.id).some(l=>ts(l.drawAt)===p.end&&p.end)));
         const outside=logsAt(p.end).some(l=>+l.gachaId!==p.id);
         if(others.length||outside){
           p.issue='可能共用保底，不能拆到单池';
           for(const q of others)q.shared=p.group;
         }else if(p.dual||!p.end||p.end<p.begin||ticks.some(t=>t>p.end)||
                    hits===null||hits>p.n||hits>row.qty||hits<deduced.length||
                    (tail!=null&&(hits+tail>p.n||(!hits&&tail!==p.n)))){
           p.issue='计数与单池记录无法核对';
         }else{
           p.hits=hits;
           if(hits>0&&tail!==null)p.last=p.n-tail;
         }
       }
       if(p.hits!=null&&p.hits>0&&deduced.length===p.hits&&full&&p.last&&p.last!==deduced.at(-1).pos){
         p.issue='时间与保底推算不一致';p.last=null;p.hits=null;
       }
       if(p.last&&deduced.some(d=>d.pos>p.last)){
         p.issue='时间与保底推算不一致';p.last=null;p.hits=null;
       }
       if(p.hits===null&&deduced.length>0&&deduced.length===row.qty&&full)p.hits=deduced.length;
       if(p.hits&&p.hits<=100){
         const slots=new Map();
         if(p.last)slots.set(p.hits,{pos:p.last,method:'保底推算'});
         for(const d of deduced){
           if(!d.pos)continue;
           const ord=deduced.length===p.hits?deduced.indexOf(d)+1:
             d.pos===p.last?p.hits:d.pos===1||first[row.id]===d.t?1:0;
           if(ord)slots.set(ord,{pos:d.pos,t:d.t,method:'时间匹配'});
         }
         // Propagate only forced positions between fixed points, not averages.
         const anchors=[[0,0],...[...slots].map(([i,v])=>[i,v.pos]).sort((a,b)=>a[0]-b[0]),[p.hits+1,p.n+1]];
         if(anchors.some(([i,v],j)=>j&&v-anchors[j-1][1]<i-anchors[j-1][0])){
           p.issue='出货次序冲突';p.hits=null;p.last=null;
         }else for(let i=1;i<=p.hits;i++){
           const [a,u]=anchors.filter(([j])=>j<i).at(-1),[b,v]=anchors.find(([j])=>j>i);
           const low=u+i-a,high=v-(b-i);
           const mark=slots.get(i)||{pos:low===high?low:null,method:low===high?'计数推算':'缺少逐抽记录'};
           const prev=i===1?0:p.marks.at(-1).pos;
           p.marks.push({...mark,ord:i,low,high,cost:mark.pos&&prev!=null?mark.pos-prev:null});
         }
       }
       if(h){
         const exact=realMarks(h,row.id);
         const rest=p.marks.filter(m=>m.ord>exact.length&&m.pos>h.n);
         p.marks=[...exact,...rest];
         for(const m of rest){
           const prev=p.marks.find(x=>x.ord===m.ord-1);
           const boundary=Math.max(prev?.pos||0,h.hits.at(-1)?.pos||0);
           m.cost=m.ord===1||prev?m.pos-boundary:null;
         }
         if(p.hits<exact.length)p.hits=null;
       }
       for(const d of deduced){
         if(h&&d.t<=h.end)continue;
         if(!p.marks.some(m=>m.t===d.t))p.evidence.push(d);
       }
     }
     // A full lifetime order is possible only if the counts reconcile and time spans do not overlap.
     const occupied=row.list.filter(p=>p.hits>0).sort((a,b)=>a.begin-b.begin);
     row.known=occupied.reduce((n,p)=>n+p.hits,0);
     if(row.known>row.qty){
       for(const p of occupied){
         if(p.real)continue;
         p.issue='合计超过扣除后宝数，暂停推算';p.marks=p.marks.filter(m=>m.real);p.hits=null;
       }
       row.known=occupied.reduce((n,p)=>n+(p.hits||0),0);
     }
     row.located=row.list.reduce((n,p)=>n+p.marks.filter(m=>m.pos).length+p.evidence.filter(v=>v.pos).length,0);
     row.spans=row.list.filter(p=>p.marks.length||p.evidence.length);
   }
   return inspect;
 }
 function markText(p){
   const parts=p.marks.filter(m=>m.pos).map(m=>(m.overall?'总'+m.overall+'宝 / ':'')+'池内'+m.ord+'宝 第'+m.pos+'抽'+
      (m.cost?'（耗'+m.cost+'抽）':'（单宝耗抽未知）')+' · '+(m.real?m.method:basis(m)));
   for(const e of p.evidence)parts.push('推算 · 时间匹配 · '+(e.pos?'本池第'+e.pos+'抽':'仅知入手时间')+'，宝序未知');
   return parts.join(' / ');
 }
 // Use the regional banner record. An 11-pull count alone never identifies a lucky bag.
 const labels={bag:'福袋',destiny:'命运召唤',starter:'新手必得',beast:'Beast Order'};
 const specialKind=p=>{
   if(!p)return '';
   if(Object.hasOwn(labels,p[0]))return p[0];
   if(/福袋|lucky\s*bag/i.test(p[1]))return 'bag';
   if(/命运召唤|命運召喚|destiny\s*order|デスティニーオーダー/i.test(p[1]))return 'destiny';
   return '';
 };
 // A single guaranteed banner can yield more than one copy. Show its pulls only once.
 function specialNotes(hits){
   const groups=new Map();
   for(const hit of hits){
     if(!groups.has(hit.id))groups.set(hit.id,{hit,count:0,inferred:false,positions:[]});
     if(hit.source==='硬币推断')groups.get(hit.id).inferred=true;
     if(hit.real)groups.get(hit.id).positions.push('第'+hit.pos+'抽');
     groups.get(hit.id).count++;
   }
   return [...groups.values()].map(({hit,count,inferred,positions})=>hit.note+' #'+hit.id+' · '+(hit.n?hit.n+' 抽':'仅有日志')+' · 扣 '+count+' 宝'+(positions.length?'（实录 '+positions.join('、')+'）':inferred?'（硬币推断）':'（推算）'));
 }
 // One-off banners: match acquisition seconds, never pool opening dates or collection updates.
 function deductions(db,draws,logs,cards,first,copies,coins,eligible,history){
   const events=new Map(),at=new Map(),byUnit={};
   function record(id,t,n){
     if(!id)return;
     const p=db[id],kind=specialKind(p);
     if(kind&&!events.has(id))events.set(id,{id,kind,note:labels[kind],title:p[1],n,t,hits:[],ambiguous:false});
     if(!t)return;
     if(!at.has(t))at.set(t,new Set());
     at.get(t).add(id);
     if(kind&&!events.get(id).t)events.get(id).t=t;
   }
   for(const x of draws)if(int(x.num))record(int(x.gachaId),ts(x.createdAt),int(x.num));
   for(const x of logs)record(int(x.gachaId),ts(x.drawAt),0);
   const blocked=new Set(),matched=new Map();
   for(const [t,ids] of at)for(const id of ids){
     const e=events.get(id);if(!e)continue;
     blocked.add(t);
     if(ids.size>1)e.ambiguous=true;
     else matched.set(t,e);
   }
   for(const e of events.values()){
     const h=history.get(e.id);
     if(!h?.full)continue;
     e.real=true;e.hits=h.hits;e.ambiguous=false;
     for(const hit of h.hits){
       (byUnit[hit.id]??=[]).push({id:e.id,title:e.title,kind:e.kind,note:e.note,n:e.n,
         source:'实录',t:hit.t,pos:hit.pos,pity:hit.pity,real:true});
     }
   }
   const cardTimes=new Set(),seen=new Set(),surviving={};
   function credit(id,t,source){
     const e=matched.get(t);
     if(!e||e.real||(!units[id]?.[3]&&!eligible.has(id))||!copies[id])return;
     const hits=byUnit[id]??=[];
     if(hits.length+(source==='硬币推断'?surviving[id]||0:0)>=copies[id])return;
     hits.push({id:e.id,title:e.title,kind:e.kind,note:e.note,n:e.n,t,source});
     e.hits.push({id,name:units[id]?.[0]||String(id),cls:units[id]?.[1]||'',t,source});
   }
   for(const c of cards){
     const id=int(c.svtId),t=ts(c.createdAt);if(!id||!t)continue;
     const key=id+'/'+c.id;
     if(int(c.id)&&seen.has(key))continue;
     seen.add(key);
     cardTimes.add(id+'/'+t);
     credit(id,t,'卡片入手');
     if(!blocked.has(t))surviving[id]=(surviving[id]||0)+1;
   }
   for(const [id,t] of Object.entries(first))if(!cardTimes.has(id+'/'+t)){
     cardTimes.add(id+'/'+t);
     credit(+id,t,'首次入手');
   }
   // Coins can change for unrelated reasons. Only infer a missing copy on
   // an exact, unique banner second, never another copy of a known hit.
   for(const c of coins){
     const id=int(c.svtId),t=ts(c.updatedAt);
     if(t&&!cardTimes.has(id+'/'+t)&&(!first[id]||first[id]<=t))credit(id,t,'硬币推断');
   }
   const pools=[...events.values()].sort((a,b)=>b.t-a.t);
   return {pools,byUnit,blocked,surviving,missing:pools.some(e=>!e.t||e.ambiguous),
     removed:pools.reduce((n,e)=>n+e.hits.length,0)};
 }

 // The HTTP import report uses the cumulative count for each pool once.
 // Keep this ledger independent of UP attribution, hit inference and manual edits.
 function accountReport(region,draws,book,complete,special,history,partial,story){
   const meta=LUCK_CATALOG.report[region],db=pools[region];
   const eligible=new Set(meta.eligible),pending=new Set(meta.pending);
   const paid=new Set(meta.paid),friend=new Set(meta.friend),missing=new Set(meta.missing);
   // The regional release table can lag behind the live pickup catalogue.
   // Require account evidence in this region; never promote every pending unit.
   for(const x of draws){
     const p=db[int(x.gachaId)];
     if(!int(x.num)||p?.[0]!=='limited')continue;
     for(const id of p[3])if(pending.delete(id))eligible.add(id);
   }
   for(const h of [...history.values(),...partial.values()])for(const hit of h.hits){
     if(pending.delete(hit.id))eligible.add(hit.id);
   }
   const ledger=[],counts=[],skipped=[];
   let pulls=0,hits=0,bags=0,unknown=0,bad=false,paidPulls=0,paidHits=0,unresolved=0;
   const events=new Map(special.pools.map(e=>[e.id,e]));
   for(const x of draws){
     const id=int(x.gachaId),n=natural(x.num);
     if(!id||n===null){bad=true;continue}
     if(id<100||friend.has(id)||!n)continue;
     const hint=story?.id===id?story:null;
     const pool=hint?.conflict?null:db[id],unlisted=!pool||(!hint&&missing.has(id));
     const guaranteed=paid.has(id)||!!specialKind(pool);
     const kind=guaranteed?'必得池':unlisted?'类型未知':pool[0]==='story'?'剧情池':'普通池';
     // Ledger shows the entire SSR lineup. Ranking still reads limited IDs only.
     const solo=LUCK_CATALOG.soloExtras?.[region]?.[id];
     const shared=LUCK_CATALOG.sharedPickups?.[region]?.[id];
     const featured=shared||(solo?[solo]:pool?.[3]||[]);
     const targets=featured.map(sid=>units[sid][0]+'（'+units[sid][1]+'）');
     const note=hint?.note||labels[specialKind(pool)]||(
       pool?.[0]==='class'?'职阶池 · 不分配给单个从者':
       pool?.[0]==='selection'?'主题召唤 · 无指定限定五星 UP':
       pool?.[0]==='story'?'剧情召唤 · 不计入限定 UP':
       solo?'非限定五星 UP':
       shared&&!pool[3].length?'非限定五星共同 UP':
       '');
     const evidence=(history.get(id)?.hits||events.get(id)?.hits||[]).filter(h=>eligible.has(h.id));
     const confirmed=!!history.get(id)?.full;
     const excludedPulls=guaranteed?n:0;
     const excludedHits=guaranteed?(confirmed?evidence.length:Math.max(1,evidence.length)):0;
     if(guaranteed){
       bags++;
       paidPulls+=excludedPulls;
       paidHits+=excludedHits;
       if(!confirmed)unresolved++;
     }
     ledger.push({id,n,evidence,confirmed,excludedPulls,excludedHits,title:pool?.[1]||'未收录卡池',start:pool?.[0]==='story'&&pool[2]>Date.now()/1000?0:pool?.[2]||0,kind,targets,note});
     pulls+=n;

     if(unlisted)unknown++;
   }
   ledger.sort((a,b)=>b.n-a.n);
   for(const x of book){
     const id=int(x.svtId);
     if(!eligible.has(id)&&!pending.has(id))continue;
     if(x.status==null){bad=true;continue}
     if(+x.status!==2)continue;
     const n=natural(x.totalGetNum);
     if(n===null){bad=true;continue}
     if(!n)continue;
     const unit={id,n,name:units[id]?.[0]||String(id),cls:units[id]?.[1]||''};
     if(pending.has(id)){skipped.push(unit);continue}
     hits+=n;counts.push(unit);
   }
   counts.sort((a,b)=>b.n-a.n||a.id-b.id);
   const valid=complete&&!bad&&pulls>0&&hits>=paidHits&&(!skipped.length||hits>0);
   const regularHits=hits-paidHits,regularPulls=pulls-paidPulls;
   const regularRate=valid&&regularPulls>0&&regularHits>=0&&regularHits<=regularPulls?regularHits*100/regularPulls:null;
   return {ledger,counts,skipped,hits,pulls,bags,unknown,paidPulls,paidHits,unresolved,regularHits,regularPulls,regularRate,
     inclusiveRate:valid?hits*100/pulls:null,rate:regularRate,version:date(meta.version,region)};
 }
 function babylonia(region,db,draws){
   const id=500009,pool=db[id];
   if(region!=='CN'||pool?.[0]!=='story'||!pool[5])return;
   const row=draws.find(x=>int(x.gachaId)===id&&int(x.num));
   if(!row)return;
   const created=ts(row.createdAt);
   // createdAt dates the account record, not every pull in the counter.
   const conflict=!!created&&(created<pool[2]||created>1517896799);
   const note=[
     created?'卡池记录建立 '+date(created,region):'缺建档时间',
     conflict?'时间不符，暂不归池':'推定剧情池，不计入限定 UP'].join(' · ');
   return {id,conflict,note};
 }
 function analyze(input,selected='auto'){
   const parsed=extract(input);
   if(!parsed)throw Error('请导入完整的统计 JSON 或已解码的抓包，单次增量响应无法计算全期记录。');
   const {cache,base,updates,time}=parsed;
   const accounts=new Set();
   function table(name,key){
     const map=new Map();
     for(const source of [base,updates]){
       if(!Array.isArray(source[name]))continue;
       for(const x of source[name]){
         if(!x||typeof x!=='object')continue;
         if(x.userId&&+x.userId)accounts.add(String(x.userId));
         const id=String((typeof key==='function'?key(x):x[key])??('row'+map.size));
         map.set(id,{...map.get(id),...x});
       }
     }
     return [...map.values()];
   }
   const draws=table('userGacha','gachaId'),book=table('userSvtCollection','svtId');
   const cards=[...table('userSvt','id'),...table('userSvtStorage','id')];
   const master=table('userGame','userId')[0];
   const logs=table('userGachaDrawLog',x=>[x.gachaId,x.idx,x.drawAt].join('/')).filter(x=>int(x.gachaId)&&ts(x.drawAt));
   const counters=table('userGachaPickupCollateral',x=>[x.gachaPickupCollateralGroupId,x.type,x.rarity].join('/'))
     .filter(x=>int(x.type)===1&&int(x.rarity)===5&&int(x.gachaPickupCollateralGroupId));
   const raw=table('userGachaDrawHistory',r=>[r.gachaId,r.userGachaHistoryId,r.idx].join('/'));
   const first={};
   for(const x of table('userSvtFirstGetTime','svtId'))if(ts(x.getTime))first[int(x.svtId)]=ts(x.getTime);
   if(accounts.size>1)throw Error('检测到多个账号，请每次只导入一个账号。');
   const votes=draws.reduce((a,x)=>a+Number(!!pools.CN[x.gachaId])-Number(!!pools.JP[x.gachaId]),0);
   const region=selected==='auto'?(votes<0?'JP':'CN'):selected;
   const db=pools[region], owned={},earliest={},copies={},archive=new Set();
   for(const u of cards){
     const id=int(u.svtId);
     if(!units[id])continue;
     owned[id]=Math.max(owned[id]??-1,Math.min(5,int(u.treasureDeviceLv1)));
   }
   for(const x of book){
     const id=int(x.svtId);
     if(+x.status===2)archive.add(String(id));
     if((x.status==null||+x.status===2)&&int(x.totalGetNum))copies[id]=int(x.totalGetNum);
   }
   const {history,partial}=readHistory(cache,raw,draws,region);
   // Check lifetime ownership before special-summon deductions or user adjustments.
   const acquired=new Set([...cards.filter(x=>x.svtId).map(x=>int(x.svtId)),...Object.keys(first).map(Number)]);
   for(const x of book)if(+x.status===2||int(x.totalGetNum))acquired.add(int(x.svtId));
   for(const map of [history,partial])for(const h of map.values())for(const hit of h.hits)acquired.add(hit.id);
   const bookKnown=Array.isArray(base.userSvtCollection)&&book.some(x=>int(x.svtId)&&(x.status!=null||x.totalGetNum!=null));
   const boxesKnown=Array.isArray(base.userSvt)&&Array.isArray(base.userSvtStorage)&&cards.some(x=>int(x.svtId));
   const missed=!Array.isArray(base.userGacha)||!(bookKnown||boxesKnown)?null:missedPools(region,draws,acquired);
   const special=deductions(db,draws,logs,cards,first,copies,table('userSvtCoin','svtId'),new Set(LUCK_CATALOG.report[region].eligible),history);
   const regular=cards.filter(c=>!special.blocked.has(ts(c.createdAt)));
   for(const c of regular){
     const id=int(c.svtId),t=ts(c.createdAt);
     if(t)earliest[id]=Math.min(earliest[id]||Infinity,t);
   }
   for(const [id,t] of Object.entries(first)){
     if(special.blocked.has(t))delete first[id];
     else earliest[id]=Math.min(earliest[id]||Infinity,t);
   }
   const inspect=tracing(draws,logs.filter(x=>!special.blocked.has(ts(x.drawAt))),counters,regular,first,history);
   const matched={},unknown=[],excluded=[];
   const story=babylonia(region,db,draws);
   let drawTotal=0,poolCount=0;
   for(const x of draws){
     const id=int(x.gachaId),n=int(x.num),p=db[id];
     if(!id||!n||specialKind(p))continue;
     if(story?.conflict&&id===story.id){unknown.push({id,n,title:'未收录卡池',note:story.note});continue}
     if(!p||p[0]==='unknown'||(p[0]==='limited'&&p[5])){unknown.push({id,n,title:p?.[1]||'卡池未收录'});continue}
     const [kind,title,start,targets,dual]=p;
     if(kind!=='limited'||!targets.length)continue;
     drawTotal+=n;poolCount++;
     for(const sid of targets)(matched[sid]??=[]).push({id,title,start,n,dual,upCount:targets.length,begin:ts(x.createdAt)});
   }
   const rows=[];
   for(const [id,collected] of Object.entries(copies)){
     if(!units[id]?.[3])continue;
     const [name,cls,no,,aliases]=units[id];
     const list=(matched[id]||[]).sort((a,b)=>a.start-b.start||a.id-b.id);
     const removed=special.byUnit[id]||[],qty=Math.max(0,collected-removed.length);
     const reason=!qty?'已全部扣除福袋或其他必得召唤':!list.length?'无匹配 UP 池':earliest[id]&&list[0].start>earliest[id]?'持有时间早于首个匹配池':'';
     const total=list.reduce((sum,p)=>sum+p.n,0);
     const row={id,name,cls,no,aliases,list,total,collected,removed,qty,first:earliest[id],reason};
     inspect(row);
     // An excess over a fully reconciled set of single-UP counters has no
     // match in the draws being ranked. Do not call it a guaranteed hit.
     const covered=!row.reason&&list.length>0&&(list.every(p=>p.real)||!unknown.length&&!story&&list.every(p=>p.group&&!p.shared&&!p.dual&&p.hits!=null&&!p.issue)
       &&new Set(list.map(p=>p.group)).size===list.length);
     row.unmatched=covered?Math.max(0,qty-row.known):0;
     row.qty-=row.unmatched;
     if(row.unmatched&&!row.qty&&!row.reason)row.reason='普通 UP 池无对应出货';
     if(row.qty===row.known){
       const ordered=list.filter(p=>p.hits).sort((a,b)=>a.begin-b.begin);
       if(ordered.every((p,i)=>!i||p.begin>ordered[i-1].end)){
         let before=0;
         for(const p of ordered){
           for(const m of p.marks)m.overall=before+m.ord;
           before+=p.hits;
         }
       }
     }
     row.verified=row.known===row.qty||(!special.missing&&!removed.some(e=>e.source==='硬币推断')&&special.surviving[id]===row.qty);
     if(!row.reason)countedPulls(row,history,partial);
     (row.reason?excluded:rows).push(row);
   }
   let warning='';
   if(!Array.isArray(base.userGacha))warning='文件缺少完整的卡池记录，无法计算全期抽数。';
   else if(!Array.isArray(base.userSvtCollection)||!book.some(x=>x.totalGetNum!=null))warning='文件缺少图鉴累计获得数，不能用当前宝具等级代替。';
   if(warning)rows.length=0;
   special.unmatched=[...rows,...excluded].filter(r=>r.unmatched);
   const stampTime=int(time);
   const account=accountReport(region,draws,book,!warning&&book.length>0,special,history,partial,story);
   account.inferred=story&&!story.conflict?account.ledger.filter(p=>p.id===story.id):[];
   return {account,special,history,partial,copies,missed,pending:int(cache.summonPending),logCount:logs.length,groupCount:counters.length,region,uncertain:selected==='auto'&&!votes,rows,unknown,excluded,warning,owned,archive,
     nickname:String(master?.name||'匿名御主').slice(0,28),stamp:date(stampTime&&stampTime<4102444800?stampTime:Date.now()/1000,region),
     drawTotal,poolCount,complete:Array.isArray(base.userSvt)&&Array.isArray(base.userSvtStorage)};
 }
 // Only the ranking stops at the last copy. Keep account pulls, raw pool
 // totals and individual hit positions unchanged.
 function countedPulls(row,history,partial){
   let observed=0,lastTime=0;
   const matches=h=>(h?.hits||[]).filter(x=>x.id===+row.id);
   for(const p of row.list){
     const prefix=matches(history.get(p.id)),extra=matches(partial.get(p.id));
     p.observed=prefix.length+extra.length;
     observed+=p.observed;
     lastTime=Math.max(lastTime,prefix.at(-1)?.t||0,extra.at(-1)?.t||0);
   }
   const reconciled=observed>0&&observed===row.qty;
   row.rawTotal=row.total;
   row.total=0;
   for(const p of row.list){
     p.counted=p.n;
     const sample=partial.get(p.id),last=p.marks.at(-1);
     if(reconciled&&!p.observed&&p.begin>lastTime){
       p.counted=0;p.countBasis='最后一宝后开抽';
     }else if(sample&&p.observed&&(reconciled||p.observed===p.hits)&&matches(sample).length){
       // The sample size is a denominator, never an absolute hit position.
       p.counted=sample.n;p.countBasis='履历样本';row.sample=true;
     }else if(last?.pos&&(last.ord===p.hits||reconciled&&last.real&&last.ord===p.observed)){
       p.counted=last.pos;p.countBasis=last.real?'实录末宝':'推算末宝';
     }
     // Only subtract intervals with verified absolute positions, and only
     // before the cutoff. Raw totals and the account-wide rate stay intact.
     const others=(history.get(p.id)?.hits||[]).filter(x=>x.id!==+row.id&&x.pos<=p.counted);
     p.otherCost=others.reduce((sum,x)=>sum+x.cost,0);
     if(p.otherCost){
       p.counted-=p.otherCost;
       p.countBasis=(p.countBasis?p.countBasis+' · ':'')+'其他五星耗 '+p.otherCost+' 抽';
     }
     row.total+=p.counted;
   }
 }
 function rank(data,min=1,offset={},exact=false,verifiedOnly=false,worst=false){
   const list=data.rows.map(x=>{
     const qty=x.qty-Math.min(x.qty,int(offset[x.id]));
     const specialCount=(x.removed||[]).filter(e=>e.kind==='bag'||e.kind==='destiny').length;
     const specialTag=specialCount?'（福袋/命定 '+specialCount+'宝）':'';
     return {...x,worst,specialTag,original:x.qty,qty,verified:qty===x.known||(qty===x.qty&&x.verified),avg:x.total/qty};
   }).filter(x=>(!verifiedOnly||x.verified)&&(exact?x.qty===min:x.qty>=min));
   list.sort((a,b)=>(worst?-1:1)*(a.total*b.qty-b.total*a.qty)||a.no-b.no);
   const equal=(a,b)=>!!b&&a.total*b.qty===b.total*a.qty;
   list.forEach((x,i)=>{x.rank=equal(x,list[i-1])?list[i-1].rank:i+1;x.tie=x.rank!==i+1||equal(x,list[i+1])});
   return list;
 }
 // Count all rolls on identifiable single-SSR quartz banners, even one ticket.
 function soloTarget(region,id){
   const p=pools[region][id];
   if(p?.[0]!=='limited'||specialKind(p)||p[4]||p[5]||p[3].length>1)return 0;
   return int(p[3][0]??LUCK_CATALOG.soloExtras?.[region]?.[id]);
 }
 function missedPools(region,draws,acquired){
   const meta=LUCK_CATALOG.report[region],skip=new Set([...meta.paid,...meta.friend]);
   const grouped=new Map();
   for(const x of draws){
     const id=int(x.gachaId),n=int(x.num),sid=soloTarget(region,id);
     if(!n||!sid||skip.has(id)||!units[sid]||acquired.has(sid))continue;
     const [,title,start]=pools[region][id];
     const [name,cls,no]=units[sid];
     if(!grouped.has(sid))grouped.set(sid,{id:sid,name,cls,no,list:[],total:0});
     const entry=grouped.get(sid);
     entry.total+=n;
     entry.list.push({id,title,start,n,counted:n});
   }
   const rows=[...grouped.values()].sort((a,b)=>b.total-a.total||a.no-b.no);
   rows.forEach((r,i)=>{
     r.list.sort((a,b)=>b.n-a.n||a.start-b.start||a.id-b.id);
     r.rank=i&&rows[i-1].total===r.total?rows[i-1].rank:i+1;
   });
   return rows;
 }
 // A shared banner must not contribute its draws or copies to a solo banner.
 function struggle(data,offset={},mode='struggle'){
   const list=[];
   for(const r of rank(data,1,offset)){
     const solo=r.list.filter(p=>p.upCount===1&&!p.dual);
     const shared=r.list.filter(p=>p.upCount!==1||p.dual);
     const pools=solo.filter(p=>p.counted>0).sort((a,b)=>b.counted-a.counted||a.start-b.start);
     const total=pools.reduce((sum,p)=>sum+p.counted,0);
     if(total<(mode==='one'?1:50))continue;
     let qty=r.qty;
     if(shared.length){
       if(shared.every(p=>p.real))qty-=shared.reduce((sum,p)=>sum+p.hits,0);
       else if(solo.every(p=>p.real))qty=Math.min(qty,solo.reduce((sum,p)=>sum+p.hits,0));
       else continue;
     }
     if(mode==='one'&&qty!==1||mode==='lucky'&&qty<2)continue;
     if(qty>0)list.push({...r,list:pools,total,qty,avg:total/qty});
   }
   const direction=mode==='struggle'?-1:1;
   list.sort((a,b)=>direction*(a.total*b.qty-b.total*a.qty)||a.no-b.no);
   list.forEach((x,i)=>{const prev=list[i-1];x.rank=prev&&x.total*prev.qty===prev.total*x.qty?prev.rank:i+1});
   return list;
 }
 // Keep one entry per banner. The ledger includes rolls beyond the last hit.
 function investment(data,year='',now=Date.now()/1000){
   const list=[];
   for(const p of data.account.ledger){
     if(!['普通池','剧情池'].includes(p.kind)||p.excludedPulls||!p.n)continue;
     // Some older story pools carry a future placeholder instead of an opening date.
     const stamp=p.start&&p.start<=now?date(p.start,data.region):'';
     const opened=data.stamp&&stamp>data.stamp?'':stamp;
     if(year&&opened.slice(0,4)!==String(year))continue;
     const sid=soloTarget(data.region,p.id)||pools[data.region][p.id]?.[3]?.[0];
     list.push({...p,opened,sid,unit:units[sid]});
   }
   list.sort((a,b)=>b.n-a.n||b.start-a.start||a.id-b.id);
   list.forEach((p,i)=>p.rank=i&&list[i-1].n===p.n?list[i-1].rank:i+1);
   return list;
 }
 function scores(data){
   function points(r,n){
     const c=r.curve,f=r.core?.8:r.label==='伤害'?.45:.6;
     let progress=(n-1)/4;
     if(c?.[4]>c?.[0])progress=(progress+(c[n-1]-c[0])/(c[4]-c[0]))/2;
     return +(r.base*(f+(1-f)*progress)).toFixed(1);
   }
   return Object.entries(LUCK_SCORES[data.region]).filter(([id])=>id in data.owned||data.archive.has(id)).map(([id,r])=>{
     const level=id in data.owned?data.owned[id]||1:0;
     const value=level?points(r,level):+(r.base*.1).toFixed(1);
     return {...r,id,level,value,estimated:data.owned[id]===0,cls:units[id]?.[1]||'其他',aliases:units[id]?.[4],gain:level&&level<5?+(points(r,level+1)-value).toFixed(1):0};
   }).sort((a,b)=>b.value-a.value||a.no-b.no);
 }
 // Same public overlay for the account poster, both rankings and the website.
 const baseUnits={...units},basePools={CN:{...pools.CN},JP:{...pools.JP}};
 let originalScores;
 function installCatalog(pack){
   if(pack?.schema!==1||!pack.report?.CN?.eligible?.length||!pack.report?.JP?.eligible?.length)
     throw Error('卡池资料尚未就绪，请稍后重试。');
   if(globalThis.LUCK_SCORES)originalScores??={CN:{...LUCK_SCORES.CN},JP:{...LUCK_SCORES.JP}};
   for(const id of Object.keys(units))if(!baseUnits[id])delete units[id];
   Object.assign(units,pack.units,baseUnits);
   for(const r of ['CN','JP']){
     pools[r]={...basePools[r],...pack.pools[r]};
     LUCK_CATALOG.report[r]=pack.report[r];
     if(originalScores)LUCK_SCORES[r]={...pack.scores[r],...originalScores[r]};
   }
   if(globalThis.LUCK_FACES)Object.assign(LUCK_FACES,pack.faces);
 }
 return {installCatalog,analyze,fiveStarRecords,pitySummary,rank,struggle,investment,soloTarget,date,scores,markText,specialNotes,basis};
})();
