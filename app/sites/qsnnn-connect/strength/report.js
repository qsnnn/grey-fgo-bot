(stats)=>{
 const q=(s,p=document)=>p.querySelector(s), all=(s,p=document)=>Array.from(p.querySelectorAll(s));
 const txt=(s,p=document)=>q(s,p)?.textContent.trim()||'';
 const html=(s,p=document)=>q(s,p)?.outerHTML||'';
 const escape=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
 const fmt=n=>Number.isSafeInteger(n)?n.toLocaleString('en-US'):'—';
 const host=q('.sheet');
 if(!host||!q('.hero')||!q('.profile')||q('.qs-team')===null&&q('.section .support-group'))return false;
 const regions=txt('.identity .region'),date=txt('.footer-meta').match(/20\d\d-\d\d-\d\d/)?.[0]||'';
 const career=all('.profile-stats .number').map(x=>x.childNodes[0].textContent.trim());
 const master=txt('.master-name'),subtitle=txt('.photo-caption b');
 const supports=all('.qs-team'),grand=supports.filter(x=>txt('.qs-title',x).startsWith('冠位'));
 const lineup=supports.filter(x=>!grand.includes(x));
 const missing='<div class="missing">本次记录未提供</div>';
 const coverArt=q('.polaroid > img:not(.photo-quartz)')||q('.favorite .portrait');
 const arc=Array.from({length:120},(_,i)=>`<path transform="rotate(${i*3})" d="M0 -318v${i%10===0?21:i%5===0?12:5}" stroke="#edd291" stroke-width="${i%10===0?2:1}"/>`).join('');
 let seed=76;const rand=()=>((seed=seed*16807%2147483647)/2147483647);
 const stars=Array.from({length:145},(_,i)=>`<circle cx="${rand()*1200}" cy="${rand()*570}" r="${rand()*1.9}" opacity="${rand()*.8+.2}" fill="#fff"/>`).join('');
 const emblem=`<svg viewBox="0 0 60 60" width="54" height="54" fill="none" stroke="currentColor"><circle cx="30" cy="30" r="23"/><path d="M30 1L53 30 30 59 7 30Z" stroke-width="1.7"/><path d="M30 4L34 26 52 30 34 34 30 56 26 34 8 30 26 26Z" fill="currentColor"/></svg>`;
 const heading=(num,cn,en)=>`<div class="sec"><i>${num}</i><h2>${cn}</h2><span>${en}</span></div>`;
 const block=(n,cn,en,content)=>`<section>${heading(n,cn,en)}${content||missing}</section>`;
 const metric=(label,count)=>`<div class="metric"><span>${label}</span><strong>${count}</strong></div>`;
 const val=s=>Number(String(s).replace(/[^\d]/g,''))||0;
 const icon=(id)=>stats.icons?.[id]?`<img src="${stats.icons[id]}" alt="">`:'';
 const rateBlock=q('.summon');
 const total=stats.total??(val(txt('.summon-math .number:last-of-type'))||null);
 const regular=Number(rateBlock?.dataset.pulls),hits=Number(rateBlock?.dataset.hits);
 const bagCount=q('.lucky .number')?val(txt('.lucky .number')):null;
 const login=val(career[2]),seq=val(career[3]);
 const days=val(career[1]);
 const badges=[];
 const badge=(label)=>`<span class="seal">${escape(label)}</span>`;
 if(seq>=365)badges.push('全年不断签铁人');
 if(login>=3000)badges.push('三千日同行者');
 if(days>=3650)badges.push('十年人理守望者');
 if(stats.levels?.[0]>=10)badges.push('满配百二殿堂主');
 if(stats.training?.[1]?.[0])badges.push('八技能全满');
 if(total>=5000)badges.push('五千抽星辉老兵');
 if(stats.annual>=1000)badges.push('今年抽到手软');
 if(stats.friend>=100000)badges.push('友情池考古巨匠');
 if(stats.np5?.[0]>=100)badges.push('百骑五宝');
 if(val(q('.bond-big .number')?.firstChild.textContent)>=100)badges.push('百份羁绊珍藏家');
 if(/Lv\.\s*120/.test(txt('.favorite .meta')))badges.push('单推深情御主');
 if(bagCount>=10)badges.push('福袋常客');
 const title=badges[0]|| (days>=365?'迦勒底的旅人':'星海启程者');
 const wallet=stats.wallet?.map((v,i)=>`<span>${icon([6,4001,16][i])}${['圣晶石','呼符','圣晶片'][i]} <b>${fmt(v)}</b></span>`).join('')||'';
 const cover=`<header class="cover">
 <svg class="sky" width="1200" height="605" viewBox="0 0 1200 605">${stars}
 <g transform="translate(892 322)" fill="none" stroke="#f0d590" opacity=".54">
 ${arc}<circle r="326"/><circle r="296"/><circle r="291"/><circle r="259" stroke-dasharray="2 7" stroke-width="3"/>
 <path d="M0 -292 277 90 -172 236 172 236 -277 90Z"/><rect x="-216" y="-216" width="432" height="432" transform="rotate(32)"/></g>
 <path d="M-80 487Q448 575 1200 135M-80 502Q448 590 1200 150" fill="none" stroke="#87d3ee" opacity=".25"/>
 </svg>
 <div class="brandline">${emblem}<b>CHALDEA</b><span>御主档案</span><small>${escape(regions)}　 /　 ${date.replaceAll('-','.')}</small></div>
 <div class="coverText"><div class="badgeTitle">${title}</div><div class="masterTag">MASTER　 /　 ${stats.level?'Lv. '+stats.level:'FATE / GRAND ORDER'}</div>
 <h1 style="font-size:${master.length>13?40:master.length>9?49:61}px">${escape(master)}</h1>
 <div class="flourish">✦</div><div class="days"><div>成为御主的第</div><b>${escape(career[1]||'—')}</b> 天</div>
 <div class="start">启程于　${escape(career[0])}</div><div class="wallet">${wallet}</div></div>
 <div class="coverSeals">${badges.slice(1,3).map(badge).join('')}</div><div class="art-back rev"></div><div class="art-back"></div><div class="art">${coverArt?.outerHTML||emblem}</div>
 <div class="caption"><span>${escape(txt(".favorite .role")||"中意从者")}</span>　${escape(subtitle)}</div>
 <div class="kpis">${metric('累计登录',escape(career[2]||'—')+' <small>天</small>')}${metric('连续登录',escape(career[3]||'—')+' <small>天</small>')}${metric('契约从者',escape(txt('.donut-center .number')||'—'))}${metric('羁绊礼装',escape(q('.bond-big .number')?.firstChild.textContent||'—'))}</div></header>`;
 const pairs=(a,b)=>'<div class="pair">'+a+b+'</div>';
 const fav=html('.favorite-pills');
 const rateHint=q('.summon-left .note'), paidHint=q('.summon-right .lucky .text');
 if(rateHint&&q('.rate-after'))rateHint.textContent='含福袋及命定召唤（不含福袋及命定召唤）';
 if(paidHint)paidHint.textContent='福袋等必得记录';
 const summon=html('.summon');
 const totalUnits=txt('.donut-center').match(/([0-9]+)\s*\/\s*([0-9]+)/);
 if(totalUnits&&+totalUnits[2]>0)q('.donut-center').insertAdjacentHTML('beforeend','<b style="color:#16668b;font-size:25px">'+(100*totalUnits[1]/totalUnits[2]).toFixed(1)+'%</b>');
 const collection=html('.collection'),bond=html('.bond');
 const upper=pairs(block('01','单推与中意','COMPANIONS',fav),block('02','召唤统计','SUMMONS',summon))+
 pairs(block('03','英灵图鉴','COLLECTION',collection),block('04','羁绊记录','BONDS',bond));
 const train=stats.levels?`<div class="training">
 <div class="trainCounts">${metric('Lv.120',fmt(stats.levels[0]))}${metric('Lv.100 及以上',fmt(stats.levels[1]))}${metric('满级主动技能',fmt(stats.levels[2]))}</div>
 <div class="sub">主动技能等级分布 <small>按当前持有从者统计</small></div>
 <div class="dist">${stats.skills.map((n,i)=>`<div><b>${fmt(n)}</b><i style="height:${Math.round(n/Math.max(...stats.skills,1)*120)}px"></i><span>${i+1}</span></div>`).join('')}</div></div>`:'';
 const careerBlock=block('05','从者强化','TRAINING',train);
 const stage=(en,cn)=>`<div class="stage"><div>${en}</div><b>${cn}</b></div>`;
 const completion=all('.rarity').map(row=>{
   const [have,max]=txt('.amount',row).split('/').map(n=>Number(n.trim()));
   if(!Number.isFinite(have)||!max||max<have)return '';
   return `<div>${escape(txt('.label',row))}<b>${have} / ${max}</b><small class="${max===have?'done':''}">${max===have?'全齐':'缺 '+(max-have)}</small></div>`;
 }).join('');
 const summary=`<div class="overview">${completion?`<div class="rarities">${completion}</div>`:''}<div class="milestones">${[
   ['五宝',stats.np5?.[0]],['五星五宝',stats.np5?.[1]],['120 级',stats.levels?.[0]],['八技能全满',stats.training?.[1]?.[0]]
 ].map(([k,n])=>metric(k,fmt(n))).join('')}</div></div>`;
 const parts=(counts,i)=>{
   const label=i?'主动 × 3 ＋ 追加 × 5':'主动 × 3';
   if(!counts)return `<p class="sub">${label}</p><p class="note">本次未提供追加技能等级。</p>`;
   const [ten,nine,low]=counts,all=ten+nine+low;
   return `<div class="skill"><h4>${label}</h4><div class="bands">${['全 Lv.10','全 Lv.9 及以上','有技能低于 Lv.9'].map((t,j)=>`<div><span>${t}</span><b>${[ten,'<small>+'+nine+' ＝ </small>'+(nine+ten),low][j]}</b> 骑</div>`).join('')}</div>
    <div class="gauge">${counts.map(n=>`<i style="width:${n*100/(all||1)}%"></i>`).join('')}</div></div>`;
 };
 const crystal=all('.resource-row').find(r=>txt('.resource-name',r)==='传承结晶');
 const [first,second]=crystal?all('.v',crystal).map(x=>val(x.textContent)):[];
 const training=stats.training?`<div class="skillArea">${heading('07','技能达成','SKILL MASTERY')}<div class="sub">已识别 ${fmt(stats.training[0].reduce((a,b)=>a+b,0))} 骑 <small>同名不同灵基分开统计，重复从者只计一次</small></div>
 <div class="pair">${stats.training.map(parts).join('')}</div>
 ${crystal&&second!=null&&crystal.textContent.includes('追加')?`<div class="used">${html('.resource-icon',crystal)}传承结晶已消耗　<b>${fmt(first)}</b> 主动 ＋ <b>${fmt(second)}</b> 追加 ＝ <strong>${fmt(first+second)}</strong></div>`:''}</div>`:'';
 const memories=stats.memories?.length?`<div class="pair memories">${stats.memories.map(([when,name,owner],i)=>`<div><span>${i?'最近获得':'最早获得'} · ${when}</span><h3>${escape(name)}</h3><p>${escape(owner)}</p></div>`).join('')}</div>`:'';
 // Compare against a fixed independent 1% model, not other users' private data.
 let luck='',grade='',percent='';
 if(regular>0&&hits>=0&&hits<=regular){
   const z=(hits-.01*regular)/Math.sqrt(regular*.0099);
   const t=1/(1+.2316419*Math.abs(z));
   const tail=Math.exp(-z*z/2)/Math.sqrt(2*Math.PI)*t*(.319381530+t*(-.356563782+t*(1.781477937+t*(-1.821255978+1.330274429*t))));
   const percentile=100*(z>=0?1-tail:tail);
   percent=percentile>=99.95?'＞99.9':percentile<.05?'＜0.1':percentile.toFixed(1);
   grade=percentile>=95?'EX':percentile>=75?'A':percentile>=50?'B':percentile>=25?'C':'D';
   const x=170+Math.max(-3.3,Math.min(3.3,z))*46;
   const line=Array.from({length:341},(_,i)=>`${i} ${98-88*Math.exp(-.5*((i-170)/46)**2)}`).join(' L');
   luck=`<div class="luckline"><div class="medal">${grade}</div><div><h3>召唤幸运度　${percent}% 分位</h3><p>常规池 ${fmt(hits)} 次五星 ／ ${fmt(regular)} 抽</p><small>按 1% 独立出率作正态近似，非全服排位</small></div><svg viewBox="0 0 340 105" width="330"><defs><clipPath id="cut"><rect width="${x}" height="102"/></clipPath></defs><path d="M${line} L340 99 H0Z" fill="#244568" stroke="#94cbe3"/><path d="M${line} L340 99 H0Z" fill="#eac579" clip-path="url(#cut)"/><path d="M${x} 6V100" stroke="#fff1bd" stroke-width="2"/></svg></div>`;
 }
 const nums=`<div class="rolls">${metric('累计圣晶石召唤',fmt(total)+' <small>抽</small>')}${metric((stats.year||'本')+' 年至少',fmt(stats.annual)+' <small>抽</small>')}${metric('友情召唤',fmt(stats.friend)+' <small>抽</small>')}</div>`;
 const panels=all('.ranking-panel').reverse();
 panels.forEach((panel,i)=>{
    const rows=all('.banner-rank',panel),numbers=rows.map(r=>val(txt('.banner-count',r)));
    const head=q('.ranking-head h3',panel);
    if(head)head.textContent=(i?head.textContent.replace(/卡池.*/,''):'历年')+'抽得最多的卡池';
    rows.forEach((row,j)=>{
      const rank=numbers.indexOf(numbers[j])+1, tie=numbers.lastIndexOf(numbers[j])!==rank-1;
      const sticker=q('.rank-sticker',row);
      if(sticker)sticker.textContent=(tie?'并列':'')+'第 '+rank+' 名';
    });
 });
 const ranks=panels.length?`<div class="poolRanks">${panels.map(p=>p.outerHTML).join('')}</div>`:'';
 const used=stats.spent?.length?`<div class="consumed"><h3>素材消耗排行</h3><div>${stats.spent.map(([name,n,id],i)=>`<div><i>${i+1}</i>${icon(id)}<span>${escape(name)}</span><b>${fmt(n)}</b></div>`).join('')}</div></div>`:'';
 const lines=[];
 if(grade)lines.push(`常规池的五星出率约为 ${(hits*100/regular).toFixed(2)}%，幸运等级为 ${grade}。`);
 if(total)lines.push(`迄今累计圣晶石召唤 ${fmt(total)} 抽${stats.annual?'，其中 '+stats.year+' 年至少 '+fmt(stats.annual)+' 抽':''}。`);
 if(stats.bond10)lines.push(`已有 ${fmt(stats.bond10)} 骑从者与你达到羁绊 10 级或更高。`);
 if(stats.levels?.[0])lines.push(`你把 ${fmt(stats.levels[0])} 骑从者培养到了 120 级。`);
 const end=`<div class="final"><h3>想记住的事</h3>${lines.map(s=>`<p>◆　${escape(s)}</p>`).join('')}<h3>解锁的御主印记</h3><div class="seals">${(badges.length?badges:[title]).map(badge).join('')}</div><div class="farewell">“ 下一次，也一起出发吧。 ”</div></div>`;
 const res=html('.resources');
 const stock=stats.stock?.length?`<div class="inventory">
 <div class="cash"><div>养成消耗 QP 估算<b>${fmt(stats.qpUsed)}</b></div><div>持有 QP<b>${fmt(stats.qp)}</b></div></div>
 <div class="bins">${stats.stock.map(([name,total,rows],i)=>`<div class="bin"><div class="token t${i}">✦</div><h3>${name}</h3><strong>${fmt(total)}<small> 个</small></strong>${rows.map(([key,n,id])=>`<div class="material">${icon(id)}<span>${escape(key)}</span><b>${fmt(n)}</b></div>`).join('')}</div>`).join('')}</div>
 <div class="tip">各类合计按已识别的灵基再临素材统计，下方列出库存最多的三种。</div>${used}<div class="tip">消耗按现有卡片的灵基再临、主动及追加技能等级估算，未计入升级、灵衣和已变还卡片。</div></div>`:'';
 const gr=grand.map(team=>team.outerHTML).join(''), normal=lineup.map(team=>team.outerHTML).join('');
 if(globalThis.LUCK_FACES && stats.extraFaces)Object.assign(globalThis.LUCK_FACES,stats.extraFaces);
 const sum=xs=>xs.reduce((n,x)=>n+x,0);
 const face=(row)=>globalThis.LUCK_FACES?.[row[0]]?`<img src="${LUCK_FACES[row[0]]}" alt="${escape(row[1])}">`:`<span class="noFace">${escape(row[1].slice(0,3))}</span>`;
 const lineTitle=(title,extra='')=>`<div class="lineTitle"><h3>${title}</h3><span>${extra}</span></div>`;
 const strip=arr=>`<div class="countsBar">${arr.map(([a,b])=>metric(a,b)).join('')}</div>`;
 const chapter=(en,cn,body,key)=>body?`<div class="volume ${key}">${stage(en,cn)}<div class="paper">${body}</div></div>`:'';
 const group=(tag,a)=>a?.length?`<div class="showcase">${lineTitle(tag,fmt(a.length)+' 骑')}<div class="honours">${a.map(row=>`<div><div class="avatar">${face(row)}<b>${escape(row[2])}</b></div><div><strong>${escape(row[1])}</strong><small>Lv.${row[4]||'—'}　${row[3]||'—'} 宝　绊 ${row[5]}</small></div></div>`).join('')}</div></div>`:'';
 const classPanels=stats.panels||[];
 const gallery=classPanels.length?`<div class="wallIntro"><div><small>★ ★ ★ ★ ★　/　SPIRIT ORIGIN</small><h3>五星契约图鉴</h3></div><strong>${sum(classPanels.map(p=>p.five.length))}<small> ／ ${sum(classPanels.map(p=>p.five.length+p.missing.length))} 骑</small></strong></div>
 <div class="tip">头像右下角为当前持有的最高宝具等级，五宝标金色。已契约但未读到卡片的标「–」。</div>
 ${classPanels.map(p=>`<div class="wallClass"><div class="wallMeta"><strong>${p.cls}</strong><span>${p.five.length} / ${p.five.length+p.missing.length}</span><b>${p.five.filter(v=>v[3]===5).length} 五宝</b></div><div>
 <div class="wallUnits">${p.five.map(v=>`<div class="${v[3]===5?'npGold':''}">${face(v)}<b>${v[3]||'–'}</b></div>`).join('')}</div>
 ${p.missing.length?`<div class="missList"><b>缺 ${p.missing.length} 骑</b>　${p.missing.map(x=>escape(x[1])).join('、')}</div>`:`<div class="missList complete">本职阶已集齐</div>`}</div></div>`).join('')}`:'';
 const board=n=>n?`<span class="${n[0]===n[1]?'finished':''}">${n[0]} / ${n[1]}</span>`:'—';
 const classes=classPanels.length?`<div class="matrix">${lineTitle('九职阶养成进度','含各星级从者 · 重复灵基只计一次')}
 <div class="fields"><b>职阶</b><b>契约进度</b><b>缺少</b><b>五宝</b><b>等级 ≥ 100</b><b>羁绊 ≥ 10</b><b>职阶刻痕</b><b>冠位刻痕</b></div>
 ${classPanels.map(p=>`<div class="fields"><b>${p.cls}</b><b>${p.count} / ${p.total}</b><span>${p.total-p.count||'全齐'}</span><span>${p.np}</span><span>${p.hundred}</span><span>${p.bond}</span>${board(p.score)}${board(p.grand)}</div>`).join('')}</div>`:'';
 const hist=(title,vs,labels)=>`<div class="miniDist">${lineTitle(title)}<div>${vs.map((n,i)=>`<div><strong>${fmt(n)}</strong><i style="height:${Math.round(n*86/Math.max(1,...vs))}px"></i><span>${labels[i]}</span></div>`).join('')}</div></div>`;
 const npLabels=['1 宝','2 宝','3 宝','4 宝','5 宝'];
 const chart=stats.distributions?`<div class="distributions">${hist('五星宝具分布',stats.distributions[0],npLabels)}${hist('四星宝具分布',stats.distributions[1],npLabels)}${hist('羁绊等级分布',stats.distributions[2],[10,11,12,13,14,15].map(n=>n+' 绊'))}${hist('从者等级分布',stats.distributions[3],['＜70','70–79','80–89','90–99','100–119','120'])}</div><p class="tip">宝具与等级取每位从者当前持有的最高值，羁绊图仅列出达到 10 绊的从者。</p>`:'';
 const lower=stats.gaps?.filter(x=>x[1].length)||[];
 const otherMissing=lower.length&&sum(lower.map(x=>x[1].length))<=50?`<div class="otherMissing">${lineTitle('四星及以下未契约从者',sum(lower.map(x=>x[1].length))+' 骑')}${lower.map(([k,names])=>`<p><b>${k}阶</b>　${names.map(escape).join('、')}</p>`).join('')}</div>`:'';
 const progress=chapter('CLASS SCORE  /  PROGRESS','职阶与养成',classes+otherMissing+chart+(stats.append?`<div class="appendBox">${lineTitle('追加技能满级人数','Lv.10 · 每骑每项只计一次')}${strip(stats.append.map((v,i)=>['追加技能 '+['Ⅰ','Ⅱ','Ⅲ','Ⅳ','Ⅴ'][i],fmt(v)]))}</div>`:''),'progress');
 const heroes=chapter('HALL OF HONOUR','并肩同行的英灵',group('120 级从者',stats.maxed)+group('羁绊 15 级',stats.bond15)+group('三主动与五追加全满',stats.perfect),'heroes');
 const roster=chapter('SERVANT GALLERY','五星从者图鉴',gallery,'album');
 const cost=stats.apples?`<div class="reserve">${lineTitle('体力储备','当前持有')}${strip(stats.apples.map((v,i)=>[['金苹果','银苹果','铜苹果','蓝苹果','青铜树苗'][i],fmt(v)]))}
 ${lineTitle('其他强化记录')}${strip([['满级御主礼装',stats.suits?stats.suits.join(' / '):'—'],['灵衣记录',fmt(stats.costumes)],['双 2000 芙芙',fmt(stats.fou)],['足迹用量估算',fmt(stats.paws?.[0])],['五张指令卡满强化',fmt(stats.paws?.[1])]])}</div>`:'';
 const history=stats.years?.length?`<div class="cohorts">${lineTitle('历年卡池投入','按卡池首次抽取年份归组')}
 <div class="season labels"><span>年份</span><span>累计抽数分布</span><span>抽数</span><span>卡池数</span><span>其中必得池</span></div>
 ${stats.years.map(([y,n,k,g])=>`<div class="season"><strong>${y||'未知'}</strong><div><i style="width:${100*n/Math.max(1,...stats.years.map(v=>v[1]))}%"></i></div><b>${fmt(n)}</b><span>${fmt(k)}</span><span>${fmt(g)}</span></div>`).join('')}
 <p class="tip">同一卡池的累计抽数归到首次抽取的年份，缺少记录时按开池年份归组。跨年池无法按实际抽取日期拆分。</p>
 ${lineTitle('每池投入分布',sum(stats.depth)+' 个卡池 · 不含友情召唤')}${strip(stats.depth.map((n,i)=>[['1–10 抽','11–99 抽','100–329 抽','330–659 抽','660 抽及以上'][i],fmt(n)+' <small>池</small>']))}</div>`:'';


 const partial=!!q('.partial-badge');
 const result=cover+`<div class="paper">${upper}${memories}</div>${summary}<div class="paper">${careerBlock}${training}</div>`+
 stage('SUMMONING ARCHIVE','召唤记录')+`<div class="poolBody">${luck}${nums}<div class="bagLine">福袋及命定等必得召唤　${fmt(bagCount)} 池　 /　 ${stats.year||"本"} 年已识别 ${fmt(stats.annualPaid)} 池</div>${ranks||missing}${history}<div class="tip">年度抽数只计当年首次抽取或当年开放的卡池。年度榜按当年开池或结束的短期卡池累计抽数排名。</div></div>`+
 heroes+roster+progress+stage('DA VINCI’S WORKSHOP','达·芬奇工房')+`<div class="paper">${res||missing}${stock}${cost}</div>`+
 (gr||normal?stage('SUPPORT LINEUP','助战编成')+`<div class="paper"><div class="grands">${gr}</div>${normal}<div class="tip">技能下行为追加技能，– 为未解锁，? 为数据未知。礼装 ★ 表示满破。</div> </div>`:'')+
 end+`<div class="footNotes">${partial?'部分数据仅含可识别记录，缺失项不计入。':''} 羁绊礼装按当前持有及仓库中的礼装统计。<br>五星出率为估算值，括号内排除福袋和命定等必得召唤。逐宝记录请查看「抓包-五星明细」、最欧或最非卡池。</div>
 <footer>${emblem}<div><b>CHALDEA</b>　御主档案<br><small>非官方统计　 /　 Chaldea　·　 Atlas Academy</small></div><span>${escape(txt('.footer-meta').split('统计内容')[0])}</span></footer>`;
 const oldStyle=q('.qs-team')?.parentElement?.querySelector('style')?.textContent||'';
 const style=document.createElement('style');style.textContent=oldStyle+`*{box-sizing:border-box}html,body{margin:0;width:1200px;background:#0a1930;color:#112e4d;font:21px/1.4 "Microsoft YaHei","Noto Sans CJK SC",sans-serif;font-variant-numeric:tabular-nums}
.sheet{width:1200px;overflow:hidden;background:#f5fafc}b,strong,.number{font-family:Arial,"Microsoft YaHei","Noto Sans CJK SC",sans-serif;font-weight:700}h1,h2,h3,h4,p{margin:0}
.cover{height:727px;background:radial-gradient(ellipse at 80% 45%,#256a89,#103056 40%,#091b35 70%,#08142b);position:relative;color:white;overflow:hidden}
.cover:after{content:'';inset:18px 18px 14px;position:absolute;border:1px solid #e9d49a8a;pointer-events:none}
.sky{position:absolute;left:0;top:0}.brandline{position:absolute;top:36px;left:52px;right:55px;display:flex;align-items:center;gap:15px;color:#f8dda1}
.brandline b,footer b{font:700 31px Georgia;letter-spacing:5px}.brandline span{border-left:1px solid #d3bd9180;padding-left:22px;letter-spacing:8px;font-weight:600;font-size:23px}
.brandline small{font:700 20px Arial,sans-serif;letter-spacing:2px;margin-left:auto;color:#fff}
.coverText{position:absolute;left:75px;top:153px;width:590px}.masterTag,.start{color:#a5dbec;letter-spacing:3px;font:600 21px/1.5 Arial,sans-serif}.cover h1{display:flex;align-items:center;line-height:1.23;overflow-wrap:anywhere;max-width:580px;min-height:85px;margin:8px 0 6px;color:#fff9e8;font-family:"Microsoft YaHei","Noto Serif CJK SC",serif}
.flourish{display:flex;align-items:center;gap:13px;color:#f1cf88;font:32px Georgia;width:480px;margin:11px 0 15px}.flourish:after,.flourish:before{content:'';height:1px;flex:1;background:linear-gradient(90deg,#d5ac64,transparent)}.flourish:before{max-width:66px;background:#dfc282}
.days{font-size:32px;color:#ffdf96}.days div{font-weight:500;color:white;font-size:25px;letter-spacing:4px}.days b{font-size:110px;line-height:1.08;letter-spacing:-4px}.start{margin-top:18px;font-weight:400;color:#d2eaf4}
.art,.art-back{--cut:polygon(0 12%,16% 0,84% 0,100% 12%,100% 90%,86% 100%,14% 100%,0 90%);position:absolute;left:708px;top:103px;width:364px;height:474px;clip-path:var(--cut);background:linear-gradient(130deg,#fff2bc,#ca9642 31%,#fff2bb 63%,#b99352)}
.art-back{transform:rotate(10deg) scale(.98);opacity:.6}.art-back:before{content:'';position:absolute;inset:5px;background:repeating-linear-gradient(45deg,#23405d 0 9px,#334861 9px 10px);clip-path:var(--cut)}
.art img{width:calc(100% - 10px);height:calc(100% - 10px);margin:5px;object-fit:cover;object-position:50% 15%;clip-path:var(--cut)}
.caption{position:absolute;right:130px;width:360px;background:#0d233fef;color:white;font-weight:700;text-align:center;bottom:162px;padding:13px 14px;font-size:25px;clip-path:polygon(5% 0,95% 0,100% 50%,95% 100%,5% 100%,0 50%)}.caption span{color:#f3d28b;font-size:18px}
.kpis{position:absolute;bottom:0;left:0;right:0;height:133px;display:grid;grid-template-columns:repeat(4,1fr);background:#08182edb;padding:18px 36px 23px;border-top:2px solid #ddbc80}
.kpis .metric{padding-left:42px;border-left:1px solid #c6d9e451}.kpis .metric:first-child{border:0}.metric span{display:block;color:#50718b;font-size:20px;font-weight:500}.kpis span{color:#bfd4e0}.metric strong{font-size:39px;line-height:1.3}.metric small,.number small{font-size:19px;font-weight:500}.kpis strong{color:#fff4d3}
.paper,.ledger{padding:36px 48px 38px;background:linear-gradient(100deg,#f1f8fb 0%,white 55%,#edf7fb 100%);border-left:8px solid #142c48;border-right:8px solid #142c48}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:48px}.pair+.pair{margin-top:39px}.pair section{min-width:0}
.sec{display:flex;align-items:center;gap:14px;position:relative;padding:0 0 13px;border-bottom:2px solid #86bac8;margin-bottom:19px}
.sec:after{position:absolute;content:'';bottom:-4px;left:0;width:66px;height:5px;background:#cfa454}
.sec i{font:italic 700 28px Georgia;color:#a17a3b}h2{font-size:31px;letter-spacing:2px}.sec span{font:bold 15px Arial;letter-spacing:1.7px;color:#568099;margin-left:auto}
.favorite{display:flex;align-items:center;gap:21px}.favorite+.favorite{margin-top:15px;padding-top:15px;border-top:1px solid #b8d3de}.portrait{width:128px;height:128px;object-fit:cover;border:2px solid #cdac65;clip-path:polygon(0 0,90% 0,100% 10%,100% 100%,10% 100%,0 90%)}.role{font-size:17px;color:#986c30;font-weight:bold}.favorite h3{font-size:25px;line-height:1.25;margin:3px 0}.meta{font-size:19px;color:#375b70}
.kicker{font-size:20px;font-weight:bold}.estimated{font:16px sans-serif;color:#5e798c;border:1px solid #99bccb;margin-left:10px;padding:1px 8px}
.rate{color:#0c698e;font-size:60px;line-height:1.2;white-space:nowrap;letter-spacing:-2px}.rate .unit{font-size:32px}.rate-after{padding-left:12px;font-size:39px;color:#2a4a70;letter-spacing:-1px}
.note,.tip,.missing,.resource-note,.footNotes{font-size:17px;color:#527086;line-height:1.6}
.summon-math{font-size:22px;display:flex;gap:9px;align-items:baseline;margin:7px 0 12px}.summon-math .number{font-size:28px}.lucky{display:flex;align-items:center;gap:15px;margin-bottom:3px}.summon-right{border-top:1px solid #bbd6e2;padding-top:11px}.lucky-mark{color:#c69740;font-size:30px}.lucky .number{color:#976d2c;font-size:27px;margin-right:10px}
.collection{display:grid;grid-template-columns:236px 1fr;gap:15px;align-items:center}.donut{position:relative;width:330px;height:330px;transform:scale(.72);transform-origin:left top}.collection>div:first-child{width:236px;height:238px}
.ring-symbol{position:absolute;width:34px;height:34px}.donut-center{position:absolute;top:0;left:0;width:330px;height:330px;display:flex;align-items:center;justify-content:center;flex-direction:column}.donut-center .number{font-size:54px;line-height:1.2}
.collection-stats,.bond-minis,.trainCounts{display:flex;gap:13px;justify-content:space-between}.collection-stats .label,.bond-mini .label{font-size:16px;color:#547287}.collection-stats .number,.bond-mini .number{font-size:34px}.rarity{display:flex;gap:8px;align-items:center;font:19px/1.9 Arial}.track{height:9px;background:#dce9ed;flex:1}.fill{height:100%;background:#1582a4}.amount{min-width:81px;text-align:right}.collection-note,.bond .note,.bond .track,.chart-heading{display:none}
.bond-left{display:grid;grid-template-columns:1.05fr 1fr;align-items:center;column-gap:13px}.bond-big .number{font-size:39px}.bond-big .label,.bond-progress{font-size:18px;color:#547287}.bond-progress{grid-column:1;grid-row:2}.bond-progress strong{padding-left:12px;color:#117b98}.bond-minis{grid-column:2;grid-row:1/3}.bond-chart svg{width:100%}.bond-chart text{font-size:21px}
.trainCounts{padding-top:15px}.trainCounts .metric strong{color:#116d92}.sub{margin:30px 0 13px;font-weight:700}.sub small{float:right;font-size:16px;font-weight:400;color:#547287}.dist{display:grid;grid-template-columns:repeat(10,1fr);text-align:center;align-items:end;font:18px/1.6 Arial;color:#43627a}.dist i{display:block;background:#8cc9d7;width:30px;margin:1px auto}.dist>div:last-child i{background:#b88a42}
.quest-card{display:grid;grid-template-columns:32px 1fr auto;gap:13px;align-items:center;padding:12px 0}.quest-card+.quest-card{border-top:1px solid #c3d8e2}.quest-icon{color:#ac8243;font-size:29px}.quest-label{color:#5c778d;font-size:17px}.quest-name{font-size:20px;font-weight:600}.quest-count{font-size:27px;color:#156785}
.stage{background:repeating-linear-gradient(119deg,transparent 0 12px,#cbe7ff06 13px 14px),radial-gradient(ellipse at top,#234c71,#091c34 80%);text-align:center;padding:21px 50px 24px;color:#fbe2ab;border-block:2px solid #cbae70}
.stage div{font:600 16px Georgia;letter-spacing:4px;color:#c7dfec}.stage b{display:flex;align-items:center;justify-content:center;gap:29px;font:700 37px/1.5 "Noto Serif CJK SC","SimSun",serif;letter-spacing:7px}
.stage b:before,.stage b:after{content:'✦';font:22px/1 Georgia;width:265px;background:linear-gradient(90deg,transparent,#d4b66f) left center/91% 1px no-repeat;text-align:right;letter-spacing:0}.stage b:after{transform:rotate(180deg)}
.rankings,.bins{display:grid;grid-template-columns:1fr 1fr;gap:35px}.ranking-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}.ranking-head span{font:bold 15px Arial;color:#607c8e}.ranking-head h3{font-size:26px}
.ranking-panel{min-width:0}.banner-rank{display:flex;gap:15px;align-items:center;padding:12px 0;border-top:1px solid #bfd8de}.banner-frame{position:relative;width:48%;flex-shrink:0}.banner-frame img{display:block;width:100%}.rank-sticker{position:absolute;top:-4px;left:-4px;background:#122d4d;color:white;font:bold 20px Georgia;padding:4px 8px;border-bottom:2px solid #e2c17c}.banner-rank:nth-child(2) .rank-sticker{background:#f1d390;color:#152b4a}.banner-meta{flex:1}.banner-meta h4{font-size:19px;line-height:1.3}.banner-meta p{font-size:16px;color:#61798d}.banner-count{font-size:27px;color:#116c8f}.tip{margin-top:18px}
.resource-row{display:flex;gap:17px;align-items:center;padding:10px 0;border-bottom:1px solid #c4dce7}.resource-icon img{width:58px;height:58px;object-fit:contain}.resource-name{font-size:24px;font-weight:bold}.resource-formula{margin-left:auto;display:flex;align-items:baseline;gap:10px;font-size:26px;font-weight:bold}.resource-formula .label,.plus{color:#5a778d;font-size:19px;font-weight:400}.sum{font-size:32px;color:#146a8d}.resource-note{margin:13px 0}
.cash{display:flex;align-items:center;justify-content:space-between;color:#fff6d6;background:linear-gradient(115deg,#0d213c,#214a72);padding:15px 30px;border-left:6px solid #ebca75;margin:26px 0 19px}.cash b{font-size:34px}
.bins{grid-template-columns:repeat(3,1fr);gap:20px}.bin{background:#e6f2f7;padding:24px 20px 15px;border:1px solid #cddfe7;text-align:center}.token{border:2px solid #a07c3c;display:inline-grid;place-items:center;width:39px;height:39px;transform:rotate(45deg);margin:5px auto 14px;background:linear-gradient(120deg,#e0a43a,#fff6b1,#e6b85b);color:#76501a}.t1{filter:grayscale(.93)}.t2{filter:hue-rotate(-24deg) saturate(.7)}.bin h3{font-size:21px}.bin strong{font-size:38px}.bin small{font-size:18px}.material{display:flex;justify-content:space-between;align-items:center;border-top:1px solid #c2d9e4;padding:9px 1px;font-size:20px}.material b{color:#116185}
.qs-team{margin:0 0 27px}.qs-title{font-size:26px;border-left:5px solid #bb964b;padding-left:14px}.qs-title small{color:#53758b;font-weight:400;margin-left:15px}.qs-grid{padding:14px 10px;gap:6px;box-shadow:none;border:1px solid #c4dbe5;background:#e2f0f6;border-radius:0}
.grands .qs-grid{display:flex;flex-wrap:wrap;justify-content:center;gap:19px 9px;background:radial-gradient(ellipse at 50% 0,#235078,#071832);padding:27px 18px 33px;border:2px solid #c5a368}.grands .qs-slot{width:19%}.grands .qs-class{width:57px!important;height:57px!important}.grands .qs-face{aspect-ratio:1/1.74}.grands .qs-card{border-radius:0;border:2px solid #91ddf2}.grands .qs-equip{width:100%;height:auto;aspect-ratio:150/68}.grands .qs-mlb{font-size:25px}.grands .qs-stat{font-size:21px;padding:7px 12px}.grands .qs-stat small{font-size:16px}.grands .qs-sk{font-size:26px}.grands .qs-sk div{font-size:21px}.grands .qs-lv,.grands .qs-np{font-size:21px}
.footNotes{padding:9px 50px 30px;border-inline:8px solid #142c48}footer{background:#0c203c;padding:32px 45px;display:flex;gap:18px;align-items:center;color:#f3d79f;border-top:3px solid #d2af6c}footer span{margin-left:auto;color:white;font-size:18px}footer small{color:#bad9e6;font-size:16px}.record>span{overflow-wrap:anywhere}.qs-title{overflow-wrap:anywhere}.qs-team .qs-title small{max-width:780px}.qs-blank{min-height:180px}.qs-stat div{white-space:nowrap}.cover{height:805px}.sky{height:660px}.coverText{top:111px;left:60px;width:630px}.badgeTitle{font:700 50px/1.4 "Noto Serif CJK SC",SimSun,serif;letter-spacing:5px;color:#ffde93;text-shadow:0 3px 6px #93611c;margin:0 0 12px}.cover h1{min-height:72px;margin:0}.flourish{margin:1px 0 5px}.days b{font-size:99px}.start{margin-top:9px}.art,.art-back{top:135px}.art-back.rev{transform:rotate(-13deg)}.caption{bottom:191px}.wallet,.wallet span,.used,.used .resource-icon,.material,.consumed>div>div{display:flex;align-items:center}.wallet{margin-top:22px;gap:22px}.wallet span{gap:7px;font-size:18px;color:#cfe5f3}.wallet img{width:45px;height:45px}.wallet b{color:white;font-size:25px}
.overview,.poolBody,.final{background:radial-gradient(ellipse at right top,#1a4164,#0a1c38 72%);color:#eef9ff;padding:30px 52px}.rarities,.milestones,.rolls,.seals,.consumed>div{display:grid;text-align:center}.rarities,.milestones,.rolls{border:1px solid #caa961;padding:18px 0;grid-template-columns:repeat(6,1fr);background:#07162b60}.rarities>div,.milestones>div,.rolls>div{border-right:1px solid #afc9de55}.rarities>div:last-child,.milestones>div:last-child,.rolls>div:last-child{border:none}.rarities{color:#f1d390;font-weight:700}.rarities b,.rarities small{display:block}.rarities b{font-size:26px;color:white}.rarities .done{color:#8cebcf}.milestones{grid-template-columns:repeat(4,1fr);margin-top:16px}.milestones .metric,.rolls .metric{display:flex;flex-direction:column-reverse}.milestones strong,.rolls strong{color:#ffe0a0}.milestones span,.rolls span{color:#e1effc}
.skillArea,.grind{margin-top:40px}.skillArea .sub,.grind .sub{margin:0 0 18px}.skill h4{font-size:23px}.bands,.gauge{display:flex;justify-content:space-between}.bands{margin:13px 0;color:#466580;font-size:17px}.bands span{display:block}.bands b{font-size:29px;color:#163653}.bands small{font-size:20px}.bands span:before{content:'';width:12px;height:12px;display:inline-block;margin-right:7px;border-radius:100%;background:#11739a}.bands>div:nth-child(2) span:before,.gauge i:nth-child(2){background:#ce8a2b}.bands>div:last-child span:before,.gauge i:last-child{background:#bfcedc}.gauge{height:15px}.gauge i{background:#11739a}.used{margin-top:24px;gap:12px;background:#e0f0f5;color:#375877;padding:9px 18px}.used strong{font-size:30px;color:#0b668e}.used img{width:45px;height:45px}.memories{margin-top:20px}.memories>div{padding:15px 20px;background:#e4f1f6;border-left:4px solid #c39b50}.memories span,.memories p{font-size:18px;color:#486581}.memories h3{margin:6px 0}
.rolls{grid-template-columns:repeat(3,1fr)}.poolBody{padding-bottom:33px}.luckline{display:flex;align-items:center;justify-content:space-between;gap:20px;margin:0 0 24px}.luckline h3,.ranking-head h3,.final h3{font-size:28px;color:#ffe0a0}.luckline small,.poolBody .tip,.poolBody .missing{color:#b4d4ea}.medal{display:grid;place-items:center;border-radius:50%;border:3px double #dbb367;width:112px;height:112px;color:#f4cd75;font:700 53px Georgia;background:#0d1935;box-shadow:inset 0 0 16px #9f824d88}.bagLine{font-size:21px;letter-spacing:1px;color:#ffe0a0;margin-top:16px}
.poolRanks .ranking-panel{display:grid;grid-template-columns:repeat(2,1fr);gap:14px;margin-top:34px}.poolRanks .ranking-head{grid-column:1/-1;margin:0}.ranking-head span{color:#a4cce4}.ranking-head h3:before{content:'◆';margin-right:12px}.poolRanks .banner-rank{flex-direction:column;align-items:stretch;gap:8px;border:1px solid #bba374;background:#06152a80;padding:14px 18px;min-width:0}.poolRanks .banner-rank:nth-child(2){grid-column:1/-1;flex-direction:row;align-items:center;gap:28px}.poolRanks .banner-frame{width:100%}.poolRanks .banner-frame img{height:165px;object-fit:contain}.poolRanks .banner-meta{display:flex;flex-direction:column}.poolRanks .banner-meta h4{font-size:22px;line-height:1.42}.poolRanks .banner-meta p{color:#abc8de;font-size:17px}.poolRanks .banner-count{order:-1;color:#ffdb8b;font-size:32px}.poolRanks .banner-rank:nth-child(2) .banner-frame{width:52%}.poolRanks .banner-rank:nth-child(2) img{height:194px}.rank-sticker{font:700 19px sans-serif;left:0;top:0;background:#16365bdd}.poolRanks .ranking-panel+.ranking-panel{grid-template-columns:repeat(3,1fr)}.poolRanks .ranking-panel+.ranking-panel .banner-rank{grid-column:auto;flex-direction:column;align-items:stretch;gap:10px;border-color:#6190b5;padding:12px}.poolRanks .ranking-panel+.ranking-panel .banner-frame{width:100%}.poolRanks .ranking-panel+.ranking-panel img{height:132px}.poolRanks .ranking-panel+.ranking-panel h4{font-size:20px}
.cash>div{display:flex;flex-direction:column}.cash b{color:#ffde90}.material img,.consumed img{width:43px;height:43px}.material{font-size:18px;gap:6px;text-align:left}.material b,.consumed b{margin-left:auto}.consumed h3{margin:28px 0 12px}.consumed>div{grid-template-columns:repeat(3,1fr);gap:0 25px}.consumed>div>div{gap:8px;text-align:left;font-size:18px;border-top:1px solid #c5dbe6;padding:10px 0}.consumed i{color:#9d742f;font:bold 22px Georgia}
.final{padding:33px 65px;background:radial-gradient(ellipse at bottom,#234973,transparent 70%),linear-gradient(130deg,#091830,#0c2444)}.final p{margin-top:12px}.final h3{margin:16px 0}.final h3:not(:first-child){margin-top:32px}.seals{grid-template-columns:repeat(3,1fr);gap:18px 34px;padding-top:6px}.seal{justify-self:center;background:linear-gradient(#732c26,#421719);border:1px solid #cea156;padding:7px 14px;color:#ffe8ae;font-weight:bold;box-shadow:inset 0 0 0 3px #4f1718,0 0 0 2px #9a7043}.seal:before,.seal:after{content:'◆';color:#e3ba70;font-size:14px;margin:0 9px}.farewell{font:700 40px/1.8 "Noto Serif CJK SC",SimSun,serif;text-align:center;color:#ffdf99;margin-top:33px;letter-spacing:7px}.footNotes{padding:22px 50px;background:#e7f1f6}`;
 style.textContent+=`
 .coverSeals{position:absolute;left:64px;bottom:166px;display:flex;gap:23px;font-size:18px}
 .coverSeals .seal{padding:5px 9px}.wallet{margin-top:14px}.coverText{top:102px}.cover h1{max-width:610px}
 .reconstructed{background:radial-gradient(ellipse at center,#386388,#101e3b 68%);border:1px solid #b49157}
 .poolRanks .reconstructed img{padding:7px;filter:drop-shadow(0 0 8px #e5c67988)}
 .reconstructed:before,.reconstructed:after{position:absolute;content:'✦';top:39%;left:20%;font-size:35px;color:#ebca82}
 .reconstructed:after{left:auto;right:20%}.fallback-label{font-size:17px;color:#e8c987}
 .coverText h1{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;line-height:1.45}
 .coverText .flourish{margin:0}.coverText .days b{font-size:92px}
 `;
 style.textContent+=`.lineTitle,.wallIntro,.lineTitle{margin:0 0 18px;border-bottom:1px solid #aacbd7;padding-bottom:12px;gap:16px}.lineTitle h3{font-size:27px;line-height:1.35;border-left:5px solid #bd9856;padding-left:15px}.lineTitle span{font-size:18px;color:#56778c}.fields,.season{display:grid;align-items:center;text-align:center;padding:12px 8px;grid-template-columns:1fr 1.4fr .8fr .8fr 1.24fr 1.22fr 1.24fr 1.24fr;font-size:21px}.fields:nth-child(odd){background:#e4f0f5}.fields:nth-child(2){background:#15365a;color:#ffdf9a;font-size:20px}.fields .finished{color:#0b807a;font-weight:700}.distributions,.countsBar,.honours{display:grid}.distributions{grid-template-columns:repeat(2,minmax(0,1fr));gap:32px 50px;margin-top:35px}.miniDist>div:last-child{display:flex;text-align:center;align-items:end}.miniDist>div:last-child>div{flex:1;font:17px Arial,sans-serif;color:#537086}.miniDist i{display:block;width:46%;margin:6px auto 0;background:linear-gradient(#53adc0,#20608f)}.miniDist>div>div:last-child i{background:linear-gradient(#edcb7e,#b58131)}.miniDist strong{font-size:23px;color:#113d5b}.miniDist>div>div>span{display:block;padding:9px 0 0;border-top:1px solid #acc7d6}.countsBar{grid-template-columns:repeat(5,minmax(0,1fr));text-align:center;background:#e1f0f6;border-left:5px solid #bd9554;padding:17px 0}.countsBar .metric+.metric{border-left:1px solid #b7d0dd}.countsBar .metric strong{font-size:32px}.countsBar .metric span{font-size:19px}.appendBox,.reserve,.reserve .lineTitle:not(:first-child),.showcase+.showcase,.cohorts,.cohorts .tip+.lineTitle{margin-top:33px}
.heroes .paper{background:linear-gradient(125deg,#122948,#09162b 50%,#1d405d);color:#fff6dd}.heroes .lineTitle{border-color:#7491ab}.heroes .lineTitle span{color:#d9edf7}.honours{grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.honours>div{display:flex;align-items:center;gap:12px;background:linear-gradient(100deg,#3a546e77,#688aa025);border:1px solid #7494ae77;padding:8px}.avatar,.wallUnits>div{position:relative;flex-shrink:0}.avatar img,.noFace,.wallUnits img{display:block;width:80px;height:80px;object-fit:cover;background:#071628;border:1px solid #a8d2df;clip-path:polygon(0 10%,10% 0,100% 0,100% 90%,90% 100%,0 100%)}.noFace{display:grid;place-items:center;font-size:16px;color:#ffe5ac}.avatar b,.wallUnits b{position:absolute;bottom:0;right:0;background:#112442ee;color:white;font-size:15px;min-width:23px;text-align:center;padding:1px 4px}.avatar b,.npGold b{background:#ffe1a2;color:#142444}.honours strong{font-size:20px;display:block;line-height:1.25;overflow-wrap:anywhere}.honours small{font-size:17px;display:block;color:#a8d7e7;margin-top:5px}
.wallIntro strong{font-size:42px;color:#135f8b}.wallIntro small{font-size:17px;color:#90671f;letter-spacing:2px}.wallIntro h3{font-size:31px;margin-top:6px}.wallClass{display:grid;grid-template-columns:110px 1fr;gap:17px;align-items:center;border-top:1px solid #a8c6d2;padding:18px 0}.album .tip{margin-bottom:18px}.wallMeta{display:flex;flex-direction:column;gap:4px;align-items:center}.wallMeta strong{font-size:29px;color:#173d61}.wallMeta b{font-size:17px;color:#956622}.wallUnits{display:flex;flex-wrap:wrap;gap:6px}.wallUnits img,.wallUnits .noFace{width:68px;height:68px}.wallUnits b{font-size:18px}.missList{font-size:19px;color:#4e637b;line-height:1.55;margin-top:7px}.missList b{color:#a36333}.missList.complete{color:#08796b;font-weight:700}
.cohorts .lineTitle{border-color:#57758e}.cohorts .lineTitle span,.cohorts .metric span{color:#b9d8ed}.season{grid-template-columns:105px 1fr 145px 125px 150px;border-bottom:1px solid #69819650;font-size:22px;padding:8px 0}.season b{color:#ffdd92}.season>div{background:#24435d;height:13px}.season i{background:linear-gradient(90deg,#59acc5,#9adaeb);height:100%;display:block}.season:nth-child(3) i{background:linear-gradient(90deg,#bf9140,#ffe3a2)}.season.labels{font-size:19px;color:#b1d1e9}.cohorts .countsBar{background:#132e4b;border:1px solid #6586a1;color:#ffde95}.cohorts .countsBar .metric+.metric{border-color:#638099}
.volume .paper{padding-block:32px}.album .wallClass:last-child{padding-bottom:0}.part2 .stage{border-top:2px solid #dfbe79}

.otherMissing{margin-top:34px}.otherMissing p{margin-top:7px;font-size:20px}.otherMissing b{color:#166481}`;
 const main=document.createElement('main');main.className='sheet';main.innerHTML=result;
 document.head.querySelectorAll('style').forEach(el=>el.remove());document.head.append(style);
 document.body.replaceChildren(main);
 const name=q('.coverText h1');
 while(name.scrollWidth>name.clientWidth&&parseFloat(name.style.fontSize)>23)name.style.fontSize=(parseFloat(name.style.fontSize)-1)+'px';
 return true;
}
