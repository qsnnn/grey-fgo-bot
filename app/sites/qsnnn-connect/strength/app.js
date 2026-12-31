'use strict';
const $=id=>document.getElementById(id), fmt=n=>n.toLocaleString('zh-CN');
let data,power,rows,visible,adjust={},tab='luck',version=0,timer;
const label=()=>($('exact').checked?'仅':'')+(' 一二三四五'[+$('minimum').value]||$('minimum').value)+'宝'+($('exact').checked?'':$('minimum').value==='1'?'起':'及以上');
const caption=()=>!$('exact').checked&&$('minimum').value==='1'?'全期':label();
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
function warn(s){
 clearTimeout(timer);$('error').textContent=s;$('error').hidden=!s;
 if(s)timer=setTimeout(()=>warn(''),7500);
}
function reset(){
 if($('voyage').open)$('voyage').close();
 $('voyageBody').replaceChildren();$('voyageTools').replaceChildren();
 version++;data=null;power=rows=visible=[];adjust={};while($('minimum').length>5)$('minimum').remove(5);$('search').value='';$('minimum').value='5';$('exact').checked=$('sign').checked=$('verified').checked=false;$('sort').value='value';
 for(const id of ['list','stats','pages','note','stamp'])$(id).replaceChildren();
 $('report').hidden=true;$('landing').hidden=false;warn('');
}
function start(d,demo=false){
 reset();data=d;power=Luck.scores(d);$('report').hidden=false;$('landing').hidden=true;
 $('stamp').textContent=(demo?'示例数据  /  ':'')+(d.region==='CN'?'国服':'日服')+(d.uncertain?'（暂定）':'')+'  /  '+d.stamp;
 if(Luck.rank(d,5).length===0)$('minimum').value='1';
 $('cls').replaceChildren(new Option('全部职阶',''),...[...new Set([...d.rows,...power,...Luck.fiveStarRecords(d)].map(x=>x.cls))].map(v=>new Option(v+'阶',v)));
 switchTab(d.warning&&power.length?'power':'luck');window.scrollTo(0,0);
}
function waitFor(check,notice){
 if(check())return Promise.resolve();
 warn(notice);
 return new Promise((resolve,reject)=>{
  const start=Date.now();
  const poll=setInterval(()=>{
    if(check()){clearInterval(poll);warn('');resolve()}
    else if(Date.now()-start>90000){clearInterval(poll);reject(Error('资源加载超时，请刷新页面重试。'))}
  },150);
 });
}
let currentCatalog;
async function ready(){
 await waitFor(()=>globalThis.Luck&&globalThis.LUCK_SCORES,'正在加载卡池资料，稍后自动分析…');
 if(location.protocol==='file:'||!document.querySelector('script[src*="engine.js"]'))return;
 // Revalidate on each new import, including an already-open tab. No account data is sent.
 const resp=await fetch('catalog.json',{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(15000)});
 if(!resp.ok)throw Error('最新卡池资料暂时无法读取，请稍后重试。');
 const pack=await resp.json();
 Luck.installCatalog(pack);
 currentCatalog=pack;
}
async function load(file){
 if(!file)return;
 const request=++version;
 try{
  if(file.size>96*1024*1024)throw Error('请使用小于 96 MB 的单账号统计文件。');
  const s=await file.text();await ready();if(request!==version)return;
  start(Luck.analyze(s,$('server').value));
 }catch(e){warn((data?'未切换文件，仍显示原记录。':'')+e.message)}
}
for(const btn of document.querySelectorAll('.pick'))btn.onclick=()=>$('file').click();
$('file').onchange=e=>{load(e.target.files[0]);e.target.value=''};
document.ondragover=e=>{e.preventDefault();document.body.classList.add('drag')};
document.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove('drag')};
document.ondrop=e=>{e.preventDefault();document.body.classList.remove('drag');if(e.dataTransfer.files.length!==1)return warn('每次请拖入一个账号文件。');load(e.dataTransfer.files[0])};
$('clear').onclick=reset;
$('demo').onclick=async()=>{
 const request=++version;
 try{await ready()}catch(e){warn(e.message);return}
 if(request!==version)return;
 const base={userGame:[{name:'示例御主'}],userGacha:[],userGachaPickupCollateral:[],userGachaDrawLog:[],userSvtCollection:[],userSvt:[],userSvtStorage:[]};
 const entries=Object.entries(LUCK_CATALOG.pools.CN);
 [[314,339,9],[280,254,6],[51,405,8],[90,254,5],[196,356,7],[295,265,5],[112,356,6],[209,299,5],[106,310,5],[173,320,5],[250,38,1],[88,112,2],[160,87,3],[68,214,4]].forEach(([no,n,qty])=>{
  const sid=+Object.keys(LUCK_CATALOG.units).find(k=>LUCK_CATALOG.units[k][2]===no);
  const list=entries.filter(([,p])=>p[0]==='limited'&&!p[4]&&p[3].includes(sid)).slice(-2);
  const begin=1700000000+no*1000,num=n-11*(list.length-1);
  list.forEach(([gachaId],i)=>base.userGacha.push({gachaId,num:i===0?num:11,createdAt:begin+i*700}));
  base.userGachaPickupCollateral.push({gachaPickupCollateralGroupId:no,rarity:5,type:1,getNum:qty,stackLoseNum:3,createdAt:begin,updatedAt:begin+num-1});
  if(no===51){
   for(let i=0;i<num;i++)base.userGachaDrawLog.push({gachaId:list[0][0],drawAt:begin+i,idx:3});
   for(const pos of [14,48,82,111,124,195,290,num-3])base.userSvt.push({svtId:sid,createdAt:begin+pos-1});
  }
  base.userSvtCollection.push({svtId:sid,totalGetNum:qty,status:2});
  base.userSvt.push({svtId:sid,treasureDeviceLv1:Math.min(qty,5)});
 });
 // Demo rolls on banners for servants missing from the sample collection.
 for(const [id,rolls] of [[705100,[93,46,32,11]],[2500700,[66,31,14]],[704000,[52,35,6]],[2500900,[42,37]],[2500200,[35,25]],[2301100,[47,11]],[501900,[30,11,4]],[106500,[9]]]){
   const banners=entries.filter(([gid])=>Luck.soloTarget('CN',gid)===id).slice(-rolls.length);
   banners.forEach(([gid,p],i)=>base.userGacha.push({gachaId:+gid,num:rolls[i],createdAt:p[2]}));
 }
 start(Luck.analyze(base,'CN'),true);data.demo=true;
};
const isRanking=t=>t==='luck'||t==='worst';
const rankTitle=()=>tab==='worst'?'最非卡池':'最欧卡池';
function switchTab(next){
 const keepFilters=isRanking(tab)&&isRanking(next);
 tab=next;$('pages').replaceChildren();
 for(const b of document.querySelectorAll('#tabs button'))b.setAttribute('aria-pressed',b.dataset.tab===next);
 for(const id of ['eq','minimum','png','nick','verifiedBox'])$(id).hidden=!isRanking(next);
 if(next==='five')for(const id of ['png','nick'])$(id).hidden=false;
 $('sort').hidden=next!=='power';$('filters').hidden=$('csv').hidden=next==='audit'||next==='groups';
 $('cls').hidden=next==='report';
 $('search').placeholder=next==='five'?'搜索从者、卡池、日期或池号':next==='report'?'搜索福袋、命运召唤、池号或从者':'搜索从者或图鉴编号';
 $('search').setAttribute('aria-label',$('search').placeholder);
 if(!keepFilters)$('cls').value=$('search').value='';
 draw();
}
$('tabs').onclick=e=>{if(e.target.dataset.tab)switchTab(e.target.dataset.tab)};
for(const id of ['cls','minimum','exact','sort','search','sign','verified'])$(id).oninput=draw;
const voyage=$('voyage');
$('closeVoyage').onclick=()=>voyage.close();
voyage.addEventListener('click',e=>{
 if(e.target!==voyage)return;
 const rect=voyage.getBoundingClientRect();
 if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)voyage.close();
});
const boardRules={
 Career:['生涯投入最多','每个圣晶石池单独排名，保留出货后的抽数。\n排除友情、必得及未知池。「全期」为从者跨池宝数。'],
 Annual:['今年最上头','按所在区服的开池年份归类，跨年池计入开池年。\n仅列日期已知的圣晶石池。「全期」为从者跨池宝数。'],
 One:['一发入魂','单 UP 限定，扣除必得后恰好 1 宝。\n按计入抽数从低到高排列，不设最低抽数。'],
 Lucky:['欧气高光','单 UP 限定，累计满 50 抽且至少 2 宝。\n按每宝耗抽升序排列，不含福袋及命定召唤。'],
 Voyage:['苦战沉船录','单 UP 限定，累计满 50 抽且至少 1 宝。\n按每宝耗抽降序排列，不含福袋及命定召唤。'],
 Missed:['擦肩而过','抽过单 UP 圣晶石池，尚未持有的五星。\n按累计抽数从高到低排列。'],
 Calibrate:['福袋校准','只补扣尚未识别的福袋或命定宝数，已自动扣除的无需再扣。\n只影响本次从者排名，原始抽数和召唤履历保持不变。']
};
for(const key of Object.keys(boardRules))$('open'+key).onclick=()=>showBoard(key);
function portraitFor(id,cls){
 const face=globalThis.LUCK_FACES?.[id];
 return face?'<img loading="lazy" alt="" src="'+esc(face)+'">':'<span '+(id?'data-face="'+id+'" ':'')+'class="portrait">'+esc(cls||'✦')+'</span>';
}
function boardDetails(rank,portrait,title,meta,value,unit,badge,high,pools){
 return '<details><summary><span class="v-place" data-place="'+rank+'">'+String(rank).padStart(2,'0')+'</span>'+
  portrait+'<span class="v-name">'+esc(title)+'<small>'+esc(meta)+'</small></span>'+
  '<span class="v-avg">'+value+'<small> '+unit+'</small>'+(badge?'<span class="v-qty'+(high?' high':'')+'">'+esc(badge)+'</span>':'')+'</span>'+
  '<span class="v-arrow" aria-hidden="true"></span></summary><div class="v-pools">'+pools+'</div></details>';
}
function bannerRow(p){
 const [name,cls]=p.unit||[];
 const targets=p.targets.length?p.targets.join('、'):name?name+'（'+cls+'）':p.kind;
 const info='<div><span>#'+p.id+' · '+esc(targets)+'</span></div>';
 const hits=p.evidence.map(h=>'<div><span>'+esc(h.name)+' · '+esc(h.cls)+'阶</span><b>'+(h.pos?'第 '+h.pos+' 抽':esc(h.source||'位置未知'))+'</b></div>').join('');
 const note=p.confirmed?(hits?'':'本池实录未出五星'):'履历不完整，无法确认本池全部五星。';
 const solo=Luck.soloTarget(data.region,p.id);
 const servant=solo&&data.rows.find(x=>+x.id===solo);
 const matched=servant&&servant.list.find(x=>x.id===p.id);
 let label=p.confirmed?'五星 '+p.evidence.length+' 张':'';
 if(solo&&p.confirmed)label='UP '+p.evidence.filter(h=>+h.id===solo).length+' 宝';
 else if(matched&&matched.hits!=null&&!matched.shared&&!matched.issue&&!adjust[solo])label='推算 '+matched.hits+' 宝';
 else if(servant)label='全期 '+(servant.qty-(adjust[solo]||0))+' 宝';
 return boardDetails(p.rank,portraitFor(p.sid,cls),p.title,[p.opened||'开池日期未知',name||p.kind].join(' · '),fmt(p.n),'抽',label,true,info+hits+(note?'<small>'+note+'</small>':''));
}
function servantRow(r,mode){
 const missed=mode==='missed',single=mode==='one';
 const avg=missed||single?fmt(r.total):r.avg.toLocaleString('zh-CN',{maximumFractionDigits:2});
 const meta=missed?r.list.length+' 个单 UP 池':r.list.length+' 池共 '+fmt(r.total)+' 抽'+(!r.verified?' · 待核':'');
 const pools=r.list.map(p=>'<div><span>'+esc(p.title)+' <time>#'+p.id+(p.start?' · '+Luck.date(p.start,data.region):'')+'</time>'+
  (p.counted!==p.n?'<small>原始 '+fmt(p.n)+' 抽 · '+esc(p.countBasis)+'</small>':'')+
  '</span><b>'+fmt(p.counted)+' 抽</b></div>').join('');
 return boardDetails(r.rank,portraitFor(r.id,r.cls),r.name,r.cls+'阶 · '+meta,avg,missed||single?'抽':'抽/宝',missed?'未持有':r.qty+' 宝',r.qty>=5,pools);
}
function showBoard(key){
 if(!data||voyage.open)return;
 const body=$('voyageBody'),tools=$('voyageTools');
 body.replaceChildren();tools.replaceChildren();tools.hidden=true;
 voyage.className=key.toLowerCase();
 $('voyageHeading').textContent=boardRules[key][0];
 $('voyageRule').textContent=boardRules[key][1];
 if(key==='Calibrate')calibration(tools,body);
 else if(key==='Annual'||key==='Career'){
   const now=Date.now()/1000;
   const banners=Luck.investment(data,'',now);
   if(key==='Career')boardPages(banners,bannerRow,'池','暂无可识别的圣晶石卡池。');
   else{
     const current=Luck.date(now,data.region).slice(0,4);
     const years=new Set([current,...banners.filter(p=>p.opened).map(p=>p.opened.slice(0,4))]);
     tools.hidden=false;
     tools.innerHTML='<label for="openingYear">开池年份</label><select id="openingYear"></select>';
     const select=$('openingYear');
     for(const year of [...years].sort().reverse())select.add(new Option(year+' 年',year));
     select.value=current;
     function renderYear(){
       const year=select.value;
       $('voyageHeading').textContent=year===current?boardRules.Annual[0]:year+' 年最上头';
       boardPages(Luck.investment(data,year,now),bannerRow,'池',year+' 年暂无可识别的开池记录，可切换年份查看。');
     }
     select.onchange=renderYear;
     renderYear();
   }
 }else{
   const mode=key==='Voyage'?'struggle':key.toLowerCase();
   const entries=mode==='missed'?data.missed:Luck.struggle(data,adjust,mode);
   const empty=mode==='missed'?(entries?'已识别的单 UP 池中，没有尚未获得的五星从者。':'缺少卡池或持有记录，请导入含图鉴的完整抓包。'):data.warning||'暂无符合条件的单 UP 限定从者。';
   boardPages(entries,r=>servantRow(r,mode),'位',empty);
 }
 voyage.showModal();
 body.scrollTop=0;
}
function boardPages(entries,row,unit,empty){
 const body=$('voyageBody'),more=document.createElement('button');
 body.replaceChildren();body.scrollTop=0;
 more.className='v-more';
 let shown=0;
 function appendPage(){
   const total=entries.length,end=Math.min(shown+50,total);
   more.remove();
   body.insertAdjacentHTML('beforeend',entries.slice(shown,end).map(row).join(''));
   $('voyageCount').textContent=(end<total?'前 '+end+' / ':'')+'共 '+total+' '+unit;
   if(end<total){
     more.textContent='再看 '+Math.min(50,total-end)+' '+unit;
     body.append(more);
   }
   if(shown)body.querySelectorAll('summary')[shown]?.focus();
   shown=end;
 }
 more.onclick=appendPage;
 if(entries?.length)appendPage();
 else{
   $('voyageCount').textContent=entries?'共 0 '+unit:'';
   body.innerHTML='<p class="v-empty">'+esc(empty)+'</p>';
 }
}
const extraTotal=()=>Object.values(adjust).reduce((sum,n)=>sum+n,0);
function calibration(tools,body){
 const roster=[...data.rows].sort((a,b)=>b.qty-a.qty||b.total-a.total||a.no-b.no);
 tools.hidden=false;
 tools.innerHTML='<input id="bagSearch" type="search" aria-label="搜索从者" placeholder="搜索从者名、职阶或编号"><button id="bagReset">全部归零</button>';
 const search=$('bagSearch'),reset=$('bagReset');
 function sync(){
   $('voyageCount').textContent='补扣 '+extraTotal()+' 宝';
   reset.disabled=!extraTotal();
 }
 function update(row,r){
   const n=adjust[r.id]||0;
   row.querySelector('output').textContent=n;
   row.querySelector('small').textContent=r.cls+'阶 · '+fmt(r.rawTotal??r.total)+' 抽 · 计入 '+(r.qty-n)+' 宝'+(r.removed.length?' · 已自动扣 '+r.removed.length+' 宝':'');
   row.classList.toggle('edited',n>0);
   row.querySelector('.minus').disabled=!n;
   row.querySelector('.plus').disabled=n>=r.qty;
 }
 function render(){
   const q=search.value.trim().toLowerCase();
   const matches=roster.filter(r=>[r.name,r.cls+'阶',r.no,...(r.aliases||[])].some(t=>String(t).toLowerCase().includes(q)));
   body.replaceChildren();
   for(const r of matches){
     const row=document.createElement('div');
     row.className='bag-row';
     row.innerHTML=portraitFor(r.id,r.cls)+'<span class="v-name">'+esc(r.name)+'<small></small></span>'+
      '<div><button class="minus" aria-label="减少'+esc(r.name)+'扣除">−</button><output></output><button class="plus" aria-label="增加'+esc(r.name)+'扣除">+</button></div>';
     row.onclick=e=>{
       if(!e.target.matches('button:enabled'))return;
       const n=(adjust[r.id]||0)+(e.target.classList.contains('plus')?1:-1);
       if(n)adjust[r.id]=n;else delete adjust[r.id];
       update(row,r);sync();draw();
     };
     update(row,r);body.append(row);
   }
   if(!matches.length)body.innerHTML='<p class="v-empty">'+(roster.length?'没有匹配的从者。':'暂无可校准的限定五星记录。')+'</p>';
   sync();
 }
 reset.onclick=()=>{adjust={};render();draw()};
 search.oninput=()=>{render();body.scrollTop=0};
 render();
}
function who(x){
 return '<span class="person">'+(globalThis.LUCK_FACES?.[x.id]?'<img loading="lazy" alt="" src="'+LUCK_FACES[x.id]+'">':'<span data-face="'+x.id+'" class="portrait">'+esc(x.cls)+'</span>')+
 '<span>'+esc(x.name)+'<small>'+esc(x.cls)+'阶 · '+(x.list?x.list.length+' 池'+(x.verified===false?' · 待核':'')+(x.tie?' · 并列':'')+(x.located?' · 可定位 '+x.located+' 宝':'')+(x.specialTag?'<span class="summon-tag">'+esc(x.specialTag)+'</span>':''):x.rarity+'★ · '+esc(x.label)+(x.multiText?' · '+esc(x.multiText):''))+'</small></span></span>';
}
function header(cols){return '<div class="grid head">'+cols.map(t=>'<span>'+t+'</span>').join('')+'</div>'}
function line(title,detail,value,tag=''){
 const badge=tag?'<strong class="pool-tag">'+esc(tag)+'</strong>':'';
 return '<div class="line"><span>'+badge+esc(title)+'<small>'+esc(detail)+'</small></span><b>'+esc(value)+'</b></div>'}
function adjuster(x){
 return '<label>额外扣除（不含已自动扣除的宝数）　<input class="adjust" aria-label="'+esc(x.name)+'扣除宝数" type="number" min="0" max="'+x.original+'" value="'+(adjust[x.id]||0)+'"></label> <button data-id="'+x.id+'">应用</button>';
}
function poolNote(p){
 const a=[];
 if(p.dual)a.push((p.upCount>1?p.upCount+' 骑限定五星 · ':'')+'按从者分别核对出货');
 if(p.countBasis)a.push(p.countBasis+' · 计入 '+p.counted+' 抽');
 if(p.logCount)a.push('日志 '+p.logCount+' 条');
 if(p.group){
   a.push('保底组 '+p.group);
   if(p.groupHits!=null)a.push('组内出货 '+p.groupHits+' 次');
   if(p.tail!=null)a.push('未出货计数 '+p.tail);
 }
 if(p.shared)a.push('可能与组 '+p.shared+' 共用保底');
 if(p.issue)a.push(p.issue);
 return a.join(' · ')||'仅有卡池抽数';
}
function poolDetail(p){
 const positions=p.marks.map(m=>{
  const hit=m.pos?'第 '+m.pos+' 抽':m.low+'–'+m.high+' 抽';
  return '<div class="hit"><span>池内 '+m.ord+' 宝'+(m.overall?' · 全期 '+m.overall+' 宝':'')+'</span><b>'+hit+'</b>'+
    '<span>'+(m.cost?'耗 '+m.cost+' 抽':'耗抽未知')+'</span><small>'+(!m.pos?'推算范围 · 保底未知':Luck.basis(m))+(m.t?' · '+Luck.date(m.t,data.region):'')+'</small></div>';
 }).join('');
 return '<div class="pool">'+line(p.title,(p.start?Luck.date(p.start,data.region):'开池日未知')+' · #'+p.id+(p.dual?' · 多 UP':'')+' · '+poolNote(p),fmt(p.n)+' 抽')+
 positions+p.evidence.map(e=>line('推算 · 时间匹配 · 宝序未知',Luck.date(e.t,data.region),e.pos?'第 '+e.pos+' 抽':'位置未知')).join('')+'</div>';
}
function detailRows(r){
 return '<article class="trace">'+who(r)+'<div>'+r.spans.map(poolDetail).join('')+'</div></article>';
}
function historyExtras(query,cls){
 const ranked=new Set(Luck.rank(data,1).flatMap(r=>r.spans.flatMap(p=>p.marks.filter(m=>m.real).map(m=>p.id+'/'+m.pos))));
 return data.account.ledger.flatMap(pool=>(data.history.get(pool.id)?.hits||[])
   .filter(h=>!ranked.has(pool.id+'/'+h.pos)&&(!cls||h.cls===cls)&&[h.name,pool.title,pool.id,...(LUCK_CATALOG.units[h.id]?.[4]||[])].some(x=>String(x).toLowerCase().includes(query)))
   .map(hit=>({pool,hit})));
}
function traceCSV(){
 const lines=[['从者','职阶','池号','卡池','池内总抽','保底组','组内出货','未出货计数','全期宝序','池内宝序','池内第几抽','单宝耗抽','推算下界','推算上界','依据','备注','图鉴累计','自动扣除必得','普通池未匹配','自动扣除后宝数','从者必得备注','触发UP保底']];
 for(const x of visible)for(const p of x.list){
   const prefix=[x.name,x.cls,p.id,p.title,p.n,p.group||p.shared||'',p.groupHits??'',p.tail??''];
   const entries=[...p.marks,...p.evidence.map(e=>({...e,method:'时间匹配 · 宝序未知'}))];
   if(!entries.length)entries.push({});
   for(const m of entries)lines.push([...prefix,m.overall||'',m.ord||'',m.pos||'',m.cost||'',m.pos||m.low||'',m.pos||m.high||'',m.method?Luck.basis(m):'未知',poolNote(p),x.collected,x.removed.length,x.unmatched,x.qty,Luck.specialNotes(x.removed).join(' / '),m.atLimit?'达保底线':m.real&&m.pity!=null?(m.pity?'是':'否'):'未知']);
 }
 for(const {pool,hit} of historyExtras($('search').value.trim().toLowerCase(),$('cls').value))
    lines.push([hit.name,hit.cls,pool.id,pool.title,pool.n,'','','','',hit.ord,hit.pos,hit.cost,hit.pos,hit.pos,'实录',pool.note,'','','','','',hit.atLimit?'达保底线':hit.pity==null?'未知':hit.pity?'是':'否']);
 return lines;
}
function npSeal(count){
 const title=count+' 宝';
 return '<span class="np-seal" data-count="'+count+'" role="img" aria-label="'+title+'" title="'+title+'">'+title+'</span>';
}
function renderSeals(){
 if(!globalThis.LuckSeal)return;
 const images=new Map();
 for(const el of $('list').querySelectorAll('.np-seal')){
   const n=Number(el.dataset.count);
   if(!images.has(n)){
     const canvas=document.createElement('canvas');
     canvas.width=336;canvas.height=126;
     LuckSeal(canvas.getContext('2d'),n,168,63,336);
     images.set(n,canvas.toDataURL('image/png'));
   }
   const img=new Image();img.alt=n+' 宝';img.src=images.get(n);
   el.replaceChildren(img);
 }
}
function hitNames(hits){
 return hits.map(h=>h.name+(h.cls?'（'+h.cls+'）':'')+' · '+(h.real?'池内 '+h.ord+' 宝 · 第 '+h.pos+' 抽'+(h.cost?' · 耗 '+h.cost+' 抽':'')+' · '+Luck.basis(h):'推算 · '+h.source)).join('、');
}
function specialNote(){
 const events=data.special.pools;
 const describe=(arr,label)=>label+' '+arr.length+' 池 / '+(arr.some(e=>!e.n)?'已知 ':'')+arr.reduce((n,e)=>n+e.n,0)+' 抽 / '+arr.reduce((n,e)=>n+e.hits.length,0)+' 宝';
 const others=events.filter(e=>e.kind!=='bag');
 return '已排除'+describe(events.filter(e=>e.kind==='bag'),'福袋')+(others.length?'，'+describe(others,'其他必得'):'')+'。已读取 ' +data.history.size+ ' 个池的履历。必得池优先按实录逐张扣除，缺失时按入手时间等推算。'+(data.special.unmatched.length?'另有 '+data.special.unmatched.length+' 骑按完整普通池出货数修正。':'')+(data.special.missing?'部分卡池时间缺失或冲突，无法自动扣全。':'');
}
function specialAudit(){
 const {pools,unmatched}=data.special;
 return (unmatched.length?'<h3>普通 UP 池已全部核对 · 多出的宝数不计入</h3>'+unmatched.map(r=>line(r.name+'（'+r.cls+'）','图鉴 '+r.collected+' 宝 · 已扣必得 '+r.removed.length+' 宝 · 普通池合计 '+r.known+' 宝','另扣 '+r.unmatched+' 宝')).join(''):'')+
 '<h3>福袋及其他必得 · 已扣 '+data.special.removed+' 宝五星</h3>'+
 pools.map(e=>line(e.title+' · #'+e.id,(e.t?Luck.date(e.t,data.region):'缺少召唤时间')+' · '+
 (e.hits.length?hitNames(e.hits):e.ambiguous?'同秒有其他卡池，未扣宝':'无可匹配的限定五星，未扣宝'),e.n?'排除 '+e.n+' 抽':'仅有日志',e.note)).join('');
}
function luckRow(x){
 return '<details><summary class="grid"><span class="rank '+(x.rank<=3?'top':'')+'">'+x.rank+'</span>'+who(x)+'<b>'+fmt(x.total)+'</b>'+npSeal(x.qty)+'<span class="avg">'+x.avg.toFixed(2)+'</span><span class="chev">⌄</span></summary>'+
 '<div class="detail">图鉴累计 '+x.collected+' 宝 · 必得扣除 '+x.removed.length+' 宝'+(x.unmatched?' · 普通池未匹配 '+x.unmatched+' 宝':'')+' · 额外扣除 '+(x.original-x.qty)+' 宝　·　'+(x.first?'现存最早入手 '+Luck.date(x.first,data.region):'未记录入手时间')+
 x.removed.map(e=>line(e.title,Luck.date(e.t,data.region)+' · #'+e.id+(e.n?' · '+e.n+' 抽':' · 仅有日志')+' · '+(e.real?'实录第 '+e.pos+' 抽':'推算 · '+e.source),'已扣 1 宝',e.note)).join('')+
 x.list.map(poolDetail).join('')+
 '<p>'+(x.rawTotal!==x.total?'原始 '+fmt(x.rawTotal)+' 抽 · ':'')+(x.sample?'按履历样本计入 ':'计入 ')+fmt(x.total)+' 抽 ÷ '+x.qty+' 宝 = 平均 '+x.avg.toFixed(2)+' 抽 / 宝</p>'+adjuster(x)+'</div></details>';
}
function draw(){
 $('calibrated').textContent=extraTotal()?' · 补扣 '+extraTotal()+' 宝':'';
 $('pages').replaceChildren();
 const strict=isRanking(tab)&&$('verified').checked;
 rows=Luck.rank(data,+$('minimum').value,adjust,$('exact').checked,strict,tab==='worst');
 const query=$('search').value.trim().toLowerCase(),cls=$('cls').value;
 const match=x=>(!cls||x.cls===cls)&&[x.name,x.no,...(x.aliases||[])].some(t=>String(t).toLowerCase().includes(query));
 const allRanked=Luck.rank(data,1,adjust,false,strict),cutoff=allRanked.filter(x=>x.qty>=5).length;
 const account=data.account;
 const records=tab==='five'?Luck.fiveStarRecords(data):[];
 const stats=tab==='five'?[['五星实录',records.length+' 张'],['不同从者',new Set(records.map(r=>r.id)).size+' 骑'],['UP 保底',Luck.pitySummary(records)],['福袋及命定',records.filter(r=>['福袋','命定召唤'].includes(r.type)).length+' 张']]:tab==='report'?[['普通池五星出率 · 估算',account.regularRate==null?'—':account.regularRate.toFixed(2)+'%'],['含必得五星',account.inclusiveRate==null?'—':fmt(account.hits)+' 次'],['含必得总抽',fmt(account.pulls)+' 抽'],['福袋等必得',account.bags+' 池']]:tab==='power'?[['持有从者',power.filter(x=>x.level).length+' 骑'],['仅图鉴',power.filter(x=>!x.level).length+' 骑'],['当前五宝',power.filter(x=>x.level===5).length+' 骑'],['周回参考总分',power.reduce((a,b)=>a+b.value,0).toFixed(1)]]:
 [['限定 UP 池',data.poolCount+' 个'],['限定 UP 抽数',fmt(data.drawTotal)],['五宝及以上',cutoff+' 骑'],['全期入榜',allRanked.length+' 骑']];
 $('stats').innerHTML=stats.map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('');
 let html='',note='';
 if(tab==='five'){
  visible=records.filter(r=>(!cls||r.cls===cls)&&[r.name,r.poolTitle,r.poolId,r.type,r.stamp,r.pityLabel,...r.aliases].some(v=>String(v).toLowerCase().includes(query)));
  $('png').disabled=!visible.length;
  note='仅显示五星从者实录，按召唤时间倒序排列。每池从第 1 抽起算，每出一张五星从者就重新计数，包括歪卡。五星礼装不重置耗抽。宝序按从者分别计算，保底列只看 UP 保底。';
  if(records.some(r=>r.atLimit))note+=' “达保底线”表示按已存履历数到第 330 抽出 UP，游戏未标记触发。歪卡不重置 UP 计数。';
  if(data.partial.size)note+=' 履历不全时，标有“推算”的抽位假设缺失记录都在开头。耗抽按已存记录中相邻两张五星从者的间隔计算。缺少起点或跨缺口时，耗抽范围从能确认的最少抽数算到把缺失抽数都计入的上限。';
  if(data.pending)note='近期还有 '+data.pending+' 个卡池待查，下次读取绑定账号时会继续补查。'+note;
  html=visible.map(r=>'<div class="five-row">'+who(r)+'<div class="five-pool">'+esc(r.poolTitle)+'<small>#'+r.poolId+'　·　'+r.stamp+'</small>'+
   (r.historyNote?'<small>'+esc(r.historyNote)+'</small>':'')+'</div>'+
   '<div class="five-pos"><b>'+esc(r.positionText)+'</b><small>'+(r.ord?'池内 '+r.ord+' 宝 · ':'')+esc(r.costText)+'</small>'+
   (r.coverage?'<small>'+esc(r.coverage)+'</small>':'')+'</div>'+
   '<span class="five-flag'+(r.pity||r.atLimit?' yes':'')+'">'+r.pityLabel+'</span></div>').join('');
  if(!visible.length)html='<p class="empty">'+(records.length?'没有匹配的五星记录。':(data.history.size||data.partial.size)?'已读取的履历里没有五星从者。':'当前文件没有可核对的逐抽履历。可用国服 QQ 绑定账号读取，或导入含履历的抓包。')+'</p>';
 }else if(isRanking(tab)){
  visible=rows.filter(match);
  note=data.warning||('当前 '+visible.length+' 骑 · '+label()+'，按计入抽数 ÷ 计入宝数估算，'+(tab==='worst'?'每宝抽数从高到低':'每宝抽数从低到高')+'。全账号共 '+fmt(account.pulls)+' 抽（含必得），其中限定 UP 池 '+fmt(data.drawTotal)+' 抽，多 UP 池在总数中只计一次。详见「召唤报告」。'+specialNote()+'\n'+(strict?'仅显示可核对宝数的从者。':'待核表示宝数来源不全，可能仍含已合宝的福袋出货。可展开补扣。')+'\n'+(data.history.size||data.logCount||data.groupCount?'可定位 '+visible.filter(r=>r.located).length+' 骑的部分或全部出货，展开查看依据。':'旧文件缺少抽卡日志和保底记录，请重新抓包查看出货位置。')+'各池算到该从者最后一宝，扣除其他五星从者已核实的耗抽。履历不全但出货数吻合时用已存样本，无法定位时保留原抽数。资料待核 '+data.unknown.length+' 池共 '+fmt(data.unknown.reduce((a,p)=>a+p.n,0))+' 抽，另有 '+data.excluded.length+' 骑未参排。');
  html=header(['排名','限定五星从者','计入抽数','计入宝数','抽 / 宝',''])+visible.map(luckRow).join('');
  $('png').disabled=!visible.length;
 }else if(tab==='trace'){
  visible=Luck.rank(data,1).filter(r=>r.spans.length&&match(r));
  const marks=visible.flatMap(x=>x.spans.flatMap(p=>p.marks));
  note='已存 '+data.history.size+' 池履历 · '+data.logCount+' 条抽卡日志 · '+data.groupCount+' 个五星保底组 · '+visible.length+' 骑有出货线索 · '+marks.filter(m=>m.cost).length+' 宝可计算池内单宝耗抽。'+
    '\n实录按履历先后逐张计数，保底标记取自游戏，达保底线按 UP 间隔 330 抽另列。时间匹配和末尾计数均标为推算，无法确认是否保底。'+
    '\n每池从第 1 抽起算，耗抽从上一张五星从者之后算起，包括歪卡。推算记录可能缺少中途出货。全期宝序只计算普通 UP 出货。';
  const other=historyExtras(query,cls);
  html=(other.length?'<h3>福袋、命定及其他榜外五星 · 实录</h3>'+other.map(({pool,hit})=>line(hit.name+'（'+hit.cls+'）',pool.title+' · #'+pool.id+' · '+Luck.date(hit.t,data.region),'池内 '+hit.ord+' 宝 · 第 '+hit.pos+' 抽 · 耗 '+hit.cost+' 抽',Luck.basis(hit))).join('')+'<h3>普通 UP 池</h3>':'')+visible.map(detailRows).join('');
  if(!visible.length&&!other.length)html='<p class="empty">'+(data.history.size||data.logCount||data.groupCount?'暂无可定位记录，请调整筛选或展开卡池榜查看各池计数。':'此文件没有日志或保底计数，重新抓包后再导入即可。')+'</p>';
 }else if(tab==='groups'){
  note=specialNote()+'\n按扣除后的宝数分组。待核宝数按估算计入。点任意一行查看对应从者。各组计入抽数按从者相加，多 UP 会重复计入。';
  const all=Luck.rank(data,1,adjust);
  const levels=[1,2,3,4,5,...new Set(all.map(x=>x.qty).filter(n=>n>5).sort((a,b)=>a-b))];
  html=header(['','计入宝数','从者','计入抽数','抽 / 宝','']);
  for(const n of [...levels,0]){
   const set=all.filter(r=>n?r.qty===n:r.qty>=5);
   const sum=set.reduce((a,r)=>a+r.total,0),qty=set.reduce((a,r)=>a+r.qty,0);
   html+='<button class="grid group" '+(set.length?'':'disabled')+' data-n="'+n+'"><span></span><span>'+(n?n+' 宝':'五宝及以上')+'<small>'+(set.length?'最欧 · '+esc(set[0].name)+' '+set[0].avg.toFixed(2)+' 抽 / 宝':'暂无记录')+'</small></span><span>'+set.length+' 骑</span><b>'+fmt(sum)+'</b><span class="avg">'+(qty?(sum/qty).toFixed(2):'—')+'</span><span>›</span></button>';
  }
 }else if(tab==='report'){
  const {ledger,counts,skipped,hits,pulls,bags,unknown,inclusiveRate,version}=account;
  const ok=inclusiveRate!=null;
  const rateText=ok?inclusiveRate.toFixed(2)+'%（'+(account.regularRate==null?'—':account.regularRate.toFixed(2)+'%')+'）':'图鉴或抽数不足，无法计算';
  const regular=account.regularRate==null?'资料不足':fmt(account.regularHits)+' 次 / '+fmt(account.regularPulls)+' 抽 = '+account.regularRate.toFixed(2)+'%';
  note='五星出率 '+rateText+' · 含福袋及命定召唤（不含福袋及命定召唤）\n普通池估算 · '+regular+'。整池排除福袋、命运召唤等 '+bags+' 池，共 '+account.paidPulls+' 抽、'+account.paidHits+' 次五星。普通池 11 抽照计。'+
   '\n有履历的必得池按实际五星张数扣除。缺少履历的 '+account.unresolved+' 池按入手证据推算，无证据时按 1 宝估算。'+

   '\n资料版本 '+version+'。各池只计一次，包含未匹配 UP 的抽数，不受两榜筛选或手动扣除影响。'+
   (unknown?'另有 '+unknown+' 个类型未知的池，保留抽数，未扣必得。':'')+
   (skipped.length?'\n区服资料尚未列入，未计五星数的有 '+skipped.map(x=>x.name+' × '+x.n).join('、')+'。':'');
  visible=ledger.filter(x=>[x.title,x.id,x.kind,x.note,hitNames(x.evidence),...x.targets].some(k=>String(k).toLowerCase().includes(query)));
  html='<details><summary class="ledger-toggle">图鉴计入明细 · '+counts.length+' 骑，'+hits+' 次 <span>展开核对 ⌄</span></summary><div class="detail">'+
    counts.map(x=>line(x.name,x.cls+'阶 · #'+x.id,x.n+' 次')).join('')+'</div></details>'+
    '<h3>卡池原始记录 · '+visible.length+' 池 / '+fmt(visible.reduce((n,x)=>n+x.n,0))+' 抽</h3>'+
    visible.map(x=>line(x.title,'#'+x.id+' · '+x.kind+(x.start?' · '+Luck.date(x.start,data.region):'')+(x.targets.length?' · 五星 UP 参考 '+x.targets.join('、'):'')+(x.evidence.length?' · '+hitNames(x.evidence):data.history.get(x.id)?.full?' · 实录无五星':x.kind==='必得池'?' · 出货未定位，按保底 1 宝估算':''),fmt(x.n)+' 抽',x.excludedPulls?x.note+' · 扣 '+x.excludedPulls+' 抽 / '+x.excludedHits+' 次五星（'+(x.confirmed?'实录':'推算')+'）':x.note)).join('');
 }else if(tab==='power'){
  note='按当前持有的最高宝具等级估算周回强度，五宝封顶。仅图鉴收录按基础分的 10% 计，缺失等级按一宝估算。分数不代表实战伤害。'+(data.complete?'':'\n缺少背包或保管室记录，持有情况可能不完整。');
  visible=power.filter(match).sort((a,b)=>b[$('sort').value]-a[$('sort').value]);
  html=header(['序号','从者','宝具','参考分','下一宝',''])+visible.map((x,i)=>'<div class="grid power"><span class="rank">'+(i+1)+'</span>'+who(x)+'<span>'+(x.level?(x.estimated?'约'+x.level+' 宝':npSeal(x.level)):'图鉴')+'</span><b>'+x.value.toFixed(1)+'</b><span class="avg">'+(x.gain?'+'+x.gain.toFixed(1):'—')+'</span></div>').join('');
 }else{
  note=(data.warning||specialNote()+'\n没有未识别池且所有匹配的普通 UP 池均有独立出货计数时，超出合计的宝数另列为未匹配。仅看可核对的榜单要求普通池出货数吻合，或所有计入的卡都保留了与已知必得池不重合的入手时间。')+'\n按未取整的平均抽数并列。未提供入手时间时保留参排，无法核实的池不分配抽数。';
  const adjustments=data.rows.filter(x=>adjust[x.id]);
  html=specialAudit()+'<h3>手动额外扣除 · '+adjustments.length+' 骑</h3>'+adjustments.map(x=>'<div class="line">'+esc(x.name)+' −'+adjust[x.id]+' 宝<button data-reset="'+x.id+'">撤销</button></div>').join('')+
    (account.inferred.length?'<h3>推定卡池 · '+account.inferred.length+' 个</h3>'+account.inferred.map(x=>line(x.title,'#'+x.id+' · '+x.note,x.n+' 抽')).join(''):'')+
    '<h3>未识别卡池 · '+data.unknown.length+' 个</h3>'+data.unknown.map(x=>line(x.title,'#'+x.id+(x.note?' · '+x.note:''),x.n+' 抽')).join('')+
    '<h3>未参排 · '+data.excluded.length+' 骑</h3>'+data.excluded.map(x=>line(x.name+' · '+x.cls+'阶',x.reason+(x.removed.length?' · 已扣 '+x.removed.length+' 宝':'')+(x.first&&x.list[0]?.start?'　入手 '+Luck.date(x.first,data.region)+' / 开池 '+Luck.date(x.list[0].start,data.region):''),x.qty+' 宝')).join('');
 }
 $('csv').disabled=!visible.length;
 if(tab==='power'&&currentCatalog){
   const ids=currentCatalog.pendingScores[data.region].filter(id=>id in data.owned&&!(id in LUCK_SCORES[data.region]));
   if(ids.length)note+='\n暂无评分，未计入 '+ids.map(id=>LUCK_CATALOG.units[id]?.[0]||id).join('、')+'。';
 }
 $('note').textContent=note;
 $('list').innerHTML=html+(tab!=='five'&&tab!=='report'&&tab!=='audit'&&tab!=='groups'&&tab!=='trace'&&!visible.length?'<p class="empty">没有符合条件的从者，请调整筛选或查看统计核对。</p>':'');
 renderSeals();
}
$('list').onclick=e=>{
 const group=e.target.closest('[data-n]');
 if(group){
  const n=+group.dataset.n;
  if(n>5&&!$('minimum').querySelector('option[value="'+n+'"]'))$('minimum').add(new Option(n+' 宝起',n));
  $('minimum').value=n||5;$('exact').checked=!!n;switchTab('luck');return;
 }
 const {id,reset:sid}=e.target.dataset;
 if(sid){delete adjust[sid];draw()}
 if(id){
  const box=e.target.parentNode.querySelector('input');
  if(!box.reportValidity())return;
  adjust[id]=Number(box.value);draw();warn('已重新排名，可在「统计核对」撤销扣除。');
 }
};
function save(blob,name){
 const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;
 a.download=(data.demo?'示例-':'')+data.region+'-'+data.stamp+'-'+name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
$('csv').onclick=()=>{
 const out=tab==='five'?[['召唤时间','五星从者','职阶','卡池编号','卡池名称','类型','池内宝序','池内第几抽','单宝耗抽','UP保底','依据'],...visible.map(r=>[r.stamp,r.name,r.cls,r.poolId,r.poolTitle,r.type,r.ord??'未知',r.pos??r.estimatedPos??'未知',r.cost??r.costRange??'未知',r.pityLabel,['实录',r.coverage,r.estimatedPos?'抽位推算':'',r.multiText,r.historyNote,r.costRange?'耗抽范围':'',r.atLimit?(r.pity===false?'UP 间隔 330 抽，履历标记为 0':'UP 间隔 330 抽，履历标记未知'):''].filter(Boolean).join(' · ')])]:tab==='report'?[['卡池编号','卡池名称','类型','开池日','累计抽数','五星 UP 参考','备注','出货与依据','整池扣除五星','整池扣除抽数','计入普通池抽数','扣除依据'],...visible.map(x=>[x.id,x.title,x.kind,x.start?Luck.date(x.start,data.region):'',x.n,x.targets.join(' / '),x.note,hitNames(x.evidence),x.excludedHits,x.excludedPulls,x.n-x.excludedPulls,x.excludedPulls?(x.confirmed?'实录':'推算'):''])]:tab==='trace'?traceCSV():isRanking(tab)?[['排名','从者','职阶','卡池数','计入抽数','原始抽数','图鉴累计','自动扣除福袋','自动扣除其他必得','普通池未匹配','额外扣除','扣除后宝数','宝数核对','自动扣除池号','抽/宝','各期抽数','出货位置与依据','必得备注'],...visible.map(x=>[x.rank,x.name,x.cls,x.list.length,x.total,x.rawTotal,x.collected,x.removed.filter(e=>e.kind==='bag').length,x.removed.filter(e=>e.kind!=='bag').length,x.unmatched,x.original-x.qty,x.qty,x.verified?'可核对':'待核',x.removed.map(e=>'#'+e.id).join(' / '),x.avg.toFixed(2),x.list.map(p=>p.title+' #'+p.id+' '+p.n+'抽'+(p.countBasis?'（'+p.countBasis+'，计入'+p.counted+'抽）':'')).join(' / '),x.spans.map(p=>'#'+p.id+' '+Luck.markText(p)).join(' / '),Luck.specialNotes(x.removed).join(' / ')])]:
 [['从者','职阶','当前宝具','参考分','下一宝收益'],...visible.map(x=>[x.name,x.cls,x.level||'仅图鉴',x.value,x.gain])];
 const field=x=>'"'+String(x).replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';
 save(new Blob(['\uFEFF'+out.map(r=>r.map(field).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),(tab==='five'?'五星明细':tab==='report'?'卡池抽数':tab==='trace'?'逐宝明细':isRanking(tab)?rankTitle():'从者强度')+'.csv');
};
async function download(i){
 const list=visible,source=data,detail=tab==='five',title=detail?'五星明细':(source.demo?'示例 · ':'')+caption();
 try{
  await waitFor(()=>globalThis.LUCK_FACES,'正在准备从者头像，完成后会自动保存…');
  if(source!==data||list!==visible)return;
  const canvas=await LuckPoster(source,list,title,i,$('sign').checked);
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',.94));
  if(source===data&&list===visible&&blob)save(blob,title+(detail?'':rankTitle())+'-'+(i+1)+'.jpg');
 }catch{warn('长图生成失败，请缩小筛选范围再试。')}
}
$('png').onclick=()=>{
 const pages=Math.ceil(visible.length/44);
 if(pages===1)return download(0);
 $('pages').replaceChildren(...Array.from({length:pages},(_,i)=>{
  const b=document.createElement('button');b.textContent='保存第 '+(i+1)+' / '+pages+' 张';b.onclick=()=>download(i);return b;
 }));
};
window.addEventListener('load',()=>{
 if(currentCatalog&&globalThis.LUCK_FACES)Object.assign(LUCK_FACES,currentCatalog.faces);
 for(const placeholder of document.querySelectorAll('[data-face]')){
   const url=globalThis.LUCK_FACES?.[placeholder.dataset.face];
   if(url){
     const img=new Image();img.loading='lazy';img.src=url;img.alt='';
     placeholder.replaceWith(img);
   }
 }
});
