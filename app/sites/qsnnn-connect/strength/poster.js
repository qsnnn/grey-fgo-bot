'use strict';
// Chaldea NP badge from the supplied FGO-CN-JP-offline.html, shared by the list and exports.
globalThis.LuckSeal=(()=>{
  const metals={
    silver:['#ffffff','#d6e4ef','#98abc8','#f7fdff','#344a72','#172e57','#506689'],
    gold:['#fffde2','#ffe793','#f3ad2b','#fff1a2','#a95d08','#592c02','#865016'],
    ice:['#efffff','#a6f4ff','#31cbff','#a0faff','#086aca','#052f70','#0754a8'],
    none:['#ecf0f5','#cfd7df','#a7b2c3','#d9e1e9','#6d8199','#344960','#647484']
  };
  // The Chaldea badge is drawn at export resolution, also used by the small list.
  function seal(p,n,cx,cy,width=172){
    const type=n>=5?'ice':n>=2?'gold':n===1?'silver':'none';
    const [shine,light,shade,gleam,edge,fg,metal]=metals[type];
    const rim='#132343',navy='#0a1a43';
    p.save();p.translate(cx,cy);p.scale(width/224,width/224);p.translate(-112,-42);
    function g(y,b,...colors){
      const a=p.createLinearGradient(0,y,0,b);colors.forEach((v,i)=>a.addColorStop(i/(colors.length-1),v));return a;
    }
    function line(c,w){p.strokeStyle=c;p.lineWidth=w;p.stroke()}
    function paint(c,stroke,w=1){if(c){p.fillStyle=c;p.fill()}if(stroke)line(stroke,w)}
    function bead(x,y,a,c,e,w=1){
      p.beginPath();p.arc(x,y,a,0,2*Math.PI);paint(c,e,w);
    }
    function cut(k){
      const y=8+k,w=221-k;
      p.beginPath();p.moveTo(41,y);p.lineTo(w-13+k*.5,y);
      p.lineTo(w,y+13-k*.5);p.lineTo(w,84-y-13+k*.5);p.lineTo(w-13+k*.5,84-y);
      p.lineTo(41,84-y);p.closePath();
    }
    p.lineJoin='round';p.lineCap='round';
    const alloy=g(3,82,shine,shade,metal,light,shine,edge,shade,gleam);
    cut(0);paint(alloy,rim,3.5);line(shine,1.2);
    cut(4);paint(g(8,72,shine,light,shade,light,shine),metal,2.2);
    cut(6.5);paint(g(13,71,light,shine,gleam,light,shade),shine,1.25);
    const tint=type==='ice'?'#08478e':type==='gold'?'#322754':'#273d64';
    bead(43,42,40,alloy,rim,3);line(shine,1);
    bead(43,42,35,g(8,76,tint,navy,'#04112e',tint),edge,2.5);line(shine,1.25);
    // Chaldea Security Organization: open orbital C, wave and paired olive branches.
    // Space the leaves farther apart so the silhouette survives at the smallest size.
    p.save();p.translate(42.5,42);p.scale(.259,.248);p.translate(-103,-126);
    const emblem=g(17,236,shine,gleam,shine,light,shine);
    p.lineCap='round';p.lineJoin='round';
    for(const sy of [1,-1]){
      p.save();p.translate(0,128);p.scale(1,sy);
      p.beginPath();p.moveTo(9,0);p.bezierCurveTo(9,-95,97,-134,196,-71);line(emblem,6.8);
      const leaf=(x,y,angle,l,w)=>{
        p.save();p.translate(x,y);p.rotate(angle);
        p.beginPath();p.moveTo(0,0);p.bezierCurveTo(l*.25,-w,l*.68,-w,l,0);
        p.quadraticCurveTo(l*.58,w*.05,l*.39,w*.55);p.quadraticCurveTo(l*.16,w*.67,0,0);
        paint(emblem);p.restore();
      };
      leaf(18,-41,-1.9,40,17);
      leaf(37,-70,-1.15,39,17);
      leaf(73,-91,-.82,38,15.5);
      leaf(109,-96,-.45,37,15);
      leaf(142,-90,-.13,35,14);
      leaf(174,-79,.15,36,14);
      leaf(15,-34,-.59,40,16);
      leaf(35,-66,-.12,42,15.5);
      leaf(66,-87,.31,32,15);
      leaf(139,-92,.83,31,13);
      leaf(178,-78,1.15,29,12);
      p.restore();
    }
    bead(9,128,10,emblem);
    p.beginPath();p.arc(112,125,63,.48,2*Math.PI+.085);line(emblem,6.8);
    p.beginPath();p.moveTo(151,117);
    p.bezierCurveTo(132,82,98,95,98,126);
    p.bezierCurveTo(98,163,135,166,161,145);
    p.bezierCurveTo(146,176,110,183,85,167);
    p.bezierCurveTo(48,144,58,89,96,78);
    p.bezierCurveTo(125,69,149,88,151,117);p.closePath();paint(emblem);
    p.beginPath();p.moveTo(106,142);p.bezierCurveTo(142,170,151,110,197,144);
    p.bezierCurveTo(163,127,146,183,106,142);p.closePath();paint(emblem);
    p.restore();
    // Align the visible ink, since Latin and CJK fallback fonts use different baselines.
    p.textAlign='left';p.textBaseline='alphabetic';
    p.shadowColor=shine;p.shadowOffsetY=1.6;p.shadowBlur=0;p.fillStyle=fg;
    function glyph(s,font,height){
      p.font=font;
      const m=p.measureText(s);
      const a=m.actualBoundingBoxAscent,d=m.actualBoundingBoxDescent;
      const scale=height/Math.max(1,a+d);
      return {s,font,scale,w:(m.actualBoundingBoxLeft+m.actualBoundingBoxRight)*scale,
        left:m.actualBoundingBoxLeft,baseline:(a-d)/2};
    }
    const digits=glyph(String(n),'700 56px "Times New Roman","Liberation Serif","Noto Serif CJK SC",serif',39);
    const unit=glyph('宝','700 48px "Noto Serif CJK SC","Songti SC",SimSun,serif',43);
    const gap=6,span=digits.w+gap+unit.w;
    p.translate(145,42);p.scale(Math.min(1,111/span),1);p.translate(-span/2,0);
    for(const g of [digits,unit]){
      p.save();p.font=g.font;p.scale(g.scale,g.scale);
      p.fillText(g.s,g.left,g.baseline);
      p.restore();p.translate(g.w+gap,0);
    }
    p.restore();
  }
  return seal;
})();
globalThis.LuckPoster=async function(data,rows,label,page=0,showName=false,single=false){
 const pages=single?1:Math.ceil(rows.length/44),len=Math.ceil(rows.length/pages),offset=page*len;
 const part=rows.slice(offset,offset+len),W=1200;
 const detail=label==='五星明细';
 const ribbons=part.map(row=>{
   if(detail)return row.historyNote?[row.historyNote]:[];
   const result=[];
   if(row.removed?.length||row.unmatched||row.original!==row.qty){
     const bags=row.removed.filter(e=>e.kind==='bag').length;
     result.push('图鉴 '+row.collected+' 宝'+(bags?'  −  福袋 '+bags+' 宝':'')+(row.removed.length>bags?'  −  其他必得 '+(row.removed.length-bags)+' 宝':'')+(row.unmatched?'  −  未匹配 '+row.unmatched+' 宝':'')+(row.original!==row.qty?'  −  手动 '+(row.original-row.qty)+' 宝':'')+'  =  计入 '+row.qty+' 宝');
   }
   const notes=Luck.specialNotes(row.removed||[]);
   for(let i=0;i<notes.length;i+=2)result.push(notes.slice(i,i+2).join('    /    '));
   for(const p of row.list||[]){
     if(p.countBasis?.startsWith('履历样本'))result.push('#'+p.id+'  ·  '+p.countBasis+'  ·  计入 '+p.counted+' 抽 / '+p.observed+' 宝，末宝抽位未核实');
     else if(p.counted<p.n)result.push('#'+p.id+'  ·  '+p.countBasis+'  ·  全池 '+p.n+' 抽，计入 '+p.counted+' 抽');
   }
   const shared=(row.list||[]).filter(p=>p.dual);
   for(let i=0;i<shared.length;i+=3){
     result.push('多 UP 原始抽数  ·  '+shared.slice(i,i+3).map(p=>'#'+p.id+'  '+p.n+' 抽').join('   /   '));
   }
   for(const p of row.spans||[]){
     const tags=p.marks.filter(m=>m.pos).map(m=>(m.real?'实录 ':'推算 ')+m.ord+'宝第'+m.pos+'抽'+(m.cost?' (耗'+m.cost+'抽)':'')+(m.real?(m.atLimit?' · 达保底线':m.pity===true?' · 触发保底':m.pity===false?' · 未触发保底':' · 保底未知'):' · 保底未知'));
     for(const v of p.evidence)if(v.pos)tags.push('推算 第'+v.pos+'抽 · 宝序未知');
     for(let i=0;i<tags.length;i+=2)result.push('#'+p.id+'  ·  '+p.n+'抽'+(p.hits!=null?' / '+p.hits+'宝':'')+'    '+tags.slice(i,i+2).join('    '));
   }
   return result;
 });
 const starts=[];let H=645;
 for(const lines of ribbons){starts.push(H-291);H+=164+lines.length*42}
 const bags=(data.special?.pools||[]).filter(e=>e.kind==='bag');
 const extra=!detail&&bags.length?40:0;
 H+=extra;
 const scale=single?Math.min(1,30000/H):1;
 const canvas=document.createElement('canvas');canvas.width=Math.ceil(W*scale);canvas.height=Math.ceil(H*scale);
 const c=canvas.getContext('2d'),ink='#172851',gold='#ffe599';
 c.scale(scale,scale);
 function gradient(x,y,w,h,...colors){
   const g=c.createLinearGradient(x,y,x+w,y+h);colors.forEach((v,i)=>g.addColorStop(i/(colors.length-1),v));return g;
 }
 function panel(x,y,w,h,r,bg,border,line=2){
   c.beginPath();c.moveTo(x+r,y);c.lineTo(x+w-r,y);c.lineTo(x+w,y+r);c.lineTo(x+w,y+h-r);c.lineTo(x+w-r,y+h);c.lineTo(x+r,y+h);c.lineTo(x,y+h-r);c.lineTo(x,y+r);c.closePath();
   if(bg){c.fillStyle=bg;c.fill()}if(border){c.strokeStyle=border;c.lineWidth=line;c.stroke()}
 }
 function text(s,x,y,px,color='#fff',align='center',max=1100,weight=700,serif=false){
   c.fillStyle=color;c.font=weight+' '+px+'px '+(serif?'Georgia, "SimSun", serif':'"Segoe UI","Microsoft YaHei","Noto Sans CJK SC",sans-serif');
   c.textAlign=align;c.textBaseline='middle';c.fillText(s,x,y,max);
 }
 function star(x,y,r){
   c.beginPath();for(let i=0;i<8;i++){const a=i*Math.PI/4,d=i%2?r*.18:r;c.lineTo(x+Math.cos(a)*d,y+Math.sin(a)*d)}c.closePath();c.fillStyle='#fff6ce';c.fill();
 }
 c.fillStyle=gradient(0,0,0,H,'#0a1444','#46387d','#176298','#463578','#245896');c.fillRect(0,0,W,H);
 let seed=104;const rand=()=>((seed=seed*16807%2147483647)/2147483647);
 function mist(x,y,r,rgb){
   const g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,'rgba('+rgb+',.37)');g.addColorStop(1,'rgba('+rgb+',0)');c.fillStyle=g;c.fillRect(x-r,y-r,r*2,r*2);
 }
 for(let i=0;i<H/28;i++){
   const y=rand()*H;
   mist(600+540*Math.cos(y/410)+rand()*300-150,y,100+rand()*260,['102,177,255','141,106,241','239,171,222'][i%3]);
 }
 for(let i=0;i<65;i++){let x=rand()*W;mist(x,H-80+Math.sin(x/58)*24+rand()*50,40+rand()*95,i%2?'253,179,210':'132,195,255')}
 for(let i=0;i<H*1.8;i++){let x=rand()*W,y=rand()*H;c.globalAlpha=rand()*.72+.2;c.fillStyle='white';c.fillRect(x,y,rand()*3,2);if(i%57===0)star(x,y,4+rand()*10)}
 c.globalAlpha=1;
 panel(21,21,W-42,H-42,38,null,'#f9edcecc');panel(29,29,W-58,H-58,34,null,'#bde5ff8c',1);
 star(79,76,15);text('御主  '+(showName?data.nickname:'匿名'),110,76,33,gold,'left',590);
 text((data.region==='JP'?'日服':'国服')+'   /   '+data.stamp,1115,76,33,'#fff','right',410);
 if(detail){
   text('五星召唤明细',600,164,68,'white','center',600,700,true);
   for(const x of [100,916]){c.fillStyle=gold;c.fillRect(x,163,184,1);star(x+92,164,12)}
   text('实录  '+rows.length+' 张      /      UP 保底  '+Luck.pitySummary(rows)+(single?'':'      /      第 '+(page+1)+'  /  '+pages+' 页'),600,227,29);
   panel(52,264,1096,76,16,'#131842da','#dfebff');
   for(const [x,n] of [[295,'五星从者'],[632,'召唤时间'],[843,'池内出货'],[1035,'UP 保底']])text(n,x,301,30,x===843?gold:'white');
   await Promise.all(part.map(async(r,i)=>{
     const y=starts[i],m=y+75;
     panel(52,y,1096,149+42*ribbons[i].length,20,gradient(52,y,1096,25,i%2?'#faf8ff':'#e5f7ff','#f8f8ff',r.pity?'#fff0bf':i%2?'#f5eafe':'#d9fbf6'),r.pity?'#ffd464':i%2?'#f1c2ea':'#86e5ff',4);
     panel(78,y+20,108,108,13,ink,'#a98d57',3);
     text(r.cls,132,m,34);
     const chars=Array.from(r.name);
     if(chars.length>10){
       const k=Math.ceil(chars.length/2);
       text(chars.slice(0,k).join(''),207,m-37,29,ink,'left',292);
       text(chars.slice(k).join(''),207,m-4,29,ink,'left',292);
     }else text(r.name,207,m-22,32,ink,'left',292);
     text(r.cls+'阶  ·  '+r.type+(r.multiText?'  ·  '+r.multiText:''),207,m+37,24,r.type==='普通池'?'#39547b':'#83540c','left',290,500);
     if(r.historyNote){
       panel(81,y+142,1038,37,9,'#192950');
       text(r.historyNote,600,y+161,23,'#fff2ce','center',1000,500);
     }
     c.fillStyle='#bdcbe2';c.fillRect(513,m-40,1,80);
     text(r.stamp.slice(0,10),632,m-33,26,ink);
     text(r.stamp.slice(11),632,m,24,'#405a81');
     text('#'+r.poolId,632,m+35,23,'#526587','center',194,500);
     if(r.coverage){
       text(r.positionText,843,m-34,26,ink,'center',184);
       text(r.costText,843,m+1,26,'#254e7d','center',181);
       text(r.coverage,843,m+35,21,'#526587','center',181,500);
     }else{
       text(r.positionText,843,m-21,35,ink,'center',182);
       text(r.ord+' 宝 · '+r.costText,843,m+26,23,'#39547b','center',181,500);
     }
     const highlight=r.pity||r.atLimit;
     panel(950,m-34,169,68,13,highlight?'#76381e':'#202d57',highlight?'#eabc4f':'#94c0ed');
     text(r.atLimit?'达保底线':r.pity==null?'未知':r.pity?'已触发':'未触发',1035,m,29,highlight?gold:'#fff');
     if(globalThis.LUCK_FACES?.[r.id]){
       const img=new Image();img.src=LUCK_FACES[r.id];
       try{await img.decode();c.save();panel(79,y+21,106,106,12);c.clip();c.drawImage(img,79,y+21,106,106);c.restore()}catch{}
     }
   }));
   const top=H-282;
   panel(52,top,1096,181,18,'#101945df','#f6edff');
   text(data.pending?'近期还有 '+data.pending+' 个卡池待查，下次抓包会继续补查':'✦   仅含五星从者实录   ·   按召唤时间倒序   ✦',600,top+42,30,gold);
   text('耗抽从同池上一张五星从者后算起，歪卡也算。缺记录时显示范围。',600,top+96,26);
   text(rows.some(r=>r.atLimit)?'达保底线表示按履历数到第 330 抽出 UP，游戏未标记触发。':part.some(r=>r.estimatedPos)?'仅抽位按缺失记录都在开头推算，耗抽按已存履历计数。':'福袋和命定必得另行标注。保底状态取自游戏履历，不含推算。',600,top+140,25,'#cdeaff');
   text('F G O     /     C H A L D E A    R E C O R D S',600,H-61,23);
   return canvas;
 }
 text(label.replace('五宝及以上','五宝')+(rows[0]?.worst?'最非卡池':'最欧卡池'),600,164,68,'white','center',600,700,true);
 for(const x of [100,916]){c.fillStyle=gold;c.fillRect(x,163,184,1);star(x+92,164,12);panel(x===100?276:900,151,26,26,13,null,gold)}
 const heading=pages===1?'全榜':pages===2?['上篇','下篇'][page]:'第 '+(page+1)+' 篇';
 text(heading+'     /     第 '+(offset+1)+' – '+(offset+part.length)+(rows.some((r,i)=>r.rank>i+1)?' 行':' 名')+'     /     共 '+rows.length+' 骑',600,227,29);
 panel(52,264,1096,76,16,'#131842da','#dfebff');
 for(const [x,n] of [[109,'排名'],[379,'限定五星从者'],[683,'计入抽数'],[847,'计入宝数'],[1037,'抽 / 宝']])text(n,x,301,32,x>900?gold:'white');
 await Promise.all(part.map(async(row,i)=>{
   const y=starts[i],mid=y+75,r=row.rank,metal=['','#cb841d','#6181ae','#b86337'][r]||'#49638d';
   panel(52,y,1096,149+ribbons[i].length*42,20,gradient(52,y,1096,30,i%2?'#f1faff':'#dff7ff',i%2?'#fff2fc':'#f9f8ff',i%2?'#eee6fa':'#d4faf5'),r===1?'#ffcf60':i%2?'#f1c2ea':'#86e5ff',5);
   panel(70,mid-38,76,76,38,gradient(70,mid-38,0,76,'white',r===1?'#ffe085':r===3?'#ffc2a1':'#d4e4ff'),metal,2);
   text(String(r).padStart(2,'0'),108,mid,30,metal,'center',61);
   panel(160,y+19,112,112,14,ink,metal,3);text(row.cls,216,mid,36);
   const long=row.name.replace(/[a-zA-Z]/g,'x').split('').reduce((a,ch)=>a+(ch==='x'?.55:1),0)>8.7;
   const tag=row.specialTag,shift=tag?(long?11:15):0;
   if(long){let chars=[...row.name],n=Math.ceil(chars.length/2);if(chars.indexOf('〔')>1)n=chars.indexOf('〔');text(chars.slice(0,n).join(''),294,mid-39-shift,31,ink,'left',300);text(chars.slice(n).join(''),294,mid-3-shift,31,ink,'left',300)}
   else text(row.name,294,mid-21-shift,35,ink,'left',300);
   text(row.cls+'阶  ·  '+row.list.length+' 池'+(row.verified===false?'  ·  待核':'')+(row.tie?'  ·  并列':''),294,mid+(tag?(long?19:6):(long?40:30)),tag?23:26,'#39547b','left',302,400);
   if(tag)text(tag,283,mid+(long?48:41),24,'#86510a','left',311,700);
   c.fillStyle='#b4bcd7';c.fillRect(611,mid-34,1,68);
   text(row.total,683,mid,44,ink,'center',128);
   LuckSeal(c,row.qty,847,mid,169);
   panel(944,mid-40,183,80,14,gradient(944,mid-40,183,80,'#172356','#423473','#181f50'),r<=3?gold:'#93bce1');
   text(row.avg.toFixed(2),1036,mid,44,gold,'center',165);
   ribbons[i].forEach((line,j)=>{
     const top=y+140+j*42;
     panel(81,top,1038,37,9,'#182955');
     text(line,600,top+18,23,'#fff1c5','center',1004,500);
   });
   if(LUCK_FACES[row.id]){
     const img=new Image();img.src=LUCK_FACES[row.id];
     try{await img.decode();c.save();panel(161,y+20,110,110,13);c.clip();c.drawImage(img,161,y+20,110,110);c.restore()}catch{}
   }
 }));
 const top=H-282-extra;
 panel(52,top,1096,181+extra,18,'#101945df','#f6edff');
 text('✦   全时期估算   ·   '+(label==='全期'?'一宝起':label)+'   ·   不限抽数   ·   同均值并列   ✦',600,top+36,29,gold);
 text('各池算到该从者最后一宝，扣除其他五星从者已核实的耗抽。',600,top+79,26,'white','center',1040,400);
 text('必得整池排除，履历缺失时按入手记录推算。'+(rows.some(x=>x.verified===false)?'待核项可能含未识别的福袋。':'宝数已按普通池计数或入手时间核对。'),600,top+117,26,'white','center',1040,400);
 text('未识别 '+data.unknown.length+' 池 / '+data.unknown.reduce((a,p)=>a+p.n,0)+' 抽未计入  ·  '+(data.history?.size||data.logCount||data.groupCount?'实录按召唤履历计数，推算不判定保底，括号为单宝耗抽':'缺少出货日志和计数，当前仅展示平均值'),600,top+154,23,'#cdeaff','center',1040,400);
 if(bags.length){
   const pulls=bags.reduce((sum,e)=>sum+e.n,0);
   const amount=bags.every(e=>e.n)?pulls+' 抽':'已知 '+pulls+' 抽，部分仅有日志';
   text('福袋  ·  '+bags.length+' 池 / '+amount+' 已排除    |    按区服与池号识别，普通池 11 抽照常计入',600,top+193,24,gold,'center',1040,500);
 }
 const a=data.account;
 const footer=a?.regularRate!=null?'普通池估算   '+a.regularHits+' 次 / '+a.regularPulls+' 抽   ·   '+a.regularRate.toFixed(2)+'%   ·   必得池扣 '+a.paidHits+' 宝 / '+a.paidPulls+' 抽'+(a.skipped.length?'   ·   区服图鉴不全':''):'✦     F G O      /      C H A L D E A    R E C O R D S     ✦';
 text(footer,600,H-61,23);
 return canvas;
};
