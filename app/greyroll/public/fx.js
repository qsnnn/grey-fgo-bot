'use strict';
window.Reveal=(()=>{
 const canvas=document.getElementById('fx'),c=canvas.getContext('2d'),seq=n=>Array.from({length:n},(_,i)=>i)
 const atlas=new Image();atlas.src='cards.webp'
 let idx=0,raf=0,sound,hiddenNode=null,enabled=true
 const reduce=matchMedia('(prefers-reduced-motion: reduce)'),voices=new Set()
 document.addEventListener('click',()=>{if(!enabled||!window.AudioContext)return;sound??=new AudioContext();if(sound.state==='suspended')sound.resume().catch(()=>{})},true)
const gold='#ffda8b',blue='#8ddde5',white='#f2f5ff',dim='#91a6bc'
function txt(s,x,y,size,color=white,align='center',w=1800){c.fillStyle=color;c.textAlign=align;c.font='bold '+size+'px "Microsoft YaHei",sans-serif';c.fillText(s,x,y,w)}
function box(x,y,w,h,bg,line,r=12){c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=bg;c.fill();if(line){c.strokeStyle=line;c.lineWidth=2;c.stroke()}}
const cap=x=>Math.min(1,Math.max(0,x)),tau=2*Math.PI
function shape(points,color,line=0){
 c.beginPath();points.forEach(([x,y])=>c.lineTo(x,y))
 if(line){c.strokeStyle=color;c.lineWidth=line;c.stroke()}else{c.closePath();c.fillStyle=color;c.fill()}
}
function gem(x,y,r,color,n=4,angle=0){
 shape(seq(n*2).map(i=>{let a=i*Math.PI/n+angle,d=i%2?r*.34:r;return [x+d*Math.sin(a),y-d*Math.cos(a)]}),color)
}
function oval(x,y,w,h,color){
 c.fillStyle=color;c.beginPath();c.ellipse(x,y,w,h,0,0,tau);c.fill()
}
function effect({side:s,w,h,j,mask:m},t){
 const mid=w/2,ice='#68faff',sun='#ffcf52',violet='#cb90ff',full=m===7
 c.translate(mid,7);c.scale(s/100,s/100)
 if(m<0){
  let q=Math.sin(tau*2.4*t)*cap(1.6-t)
  c.translate(0,44+3*q);c.rotate(.08*q)
  oval(0,0,37,31,'#7395bf');oval(0,-2,36,29,'#dbeaff')
  for(let a of [-1,1]){
   oval(23*a,6,7,3,'#ff9dae')
   shape([[21*a,-10],[10*a,-5],[21*a,-3]],'#223659',3)
   let y=cap(t/.3)*20
   box(15*a-3,-3,6,6+y,'#65caff',null,3)
   if(t<1.45){let p=(t*2+j*.21)%1;oval(a*(21+24*p),-3-27*p+56*p*p,4*(1-p),6*(1-p),ice)}
  }
  oval(0,10+q,6,4+q,'#404567');oval(0,12+q,4,2,'#fc8fa3');return
 }
 let z=100*w/s,H=h*100/s
 c.save();c.beginPath();c.roundRect(-z/2,-700/s, z,H,6);c.clip()
 const light=full?white:m&2?ice:m&4?violet:sun
 let colors
 if(m){
  let grad=c.createLinearGradient(-z/2,0,z/2,H)
  colors=full?[ice,'#678fff','#ff8bd9',sun,ice]:[m&1?sun:light,m&2?ice:light,m&4?violet:light]
  colors.forEach((col,i)=>grad.addColorStop(i/(colors.length-1),col))
  c.lineWidth=full?3:1.6;c.strokeStyle=grad;c.beginPath();c.roundRect(-z/2+1.5,1.5-700/s,z-3,H-3,5);c.stroke()
 }
 let p=cap((t-j%4*.034)/.75)
 if(p<1){
  let x=-95+200*p,g=c.createLinearGradient(x-18,0,x+18,0)
  g.addColorStop(0,'#ffffff00');g.addColorStop(.5,m?'#fff9dca0':'#ffffff45');g.addColorStop(1,'#ffffff00')
  shape([[x-18,0],[x+48,0],[x+18,78],[x-48,78]],g)
 }
 if(m&4){
  let y=85-79*cap(t/.78)
  for(let a of [-1,1]){
   shape([[a*49,76],[a*41,66],[a*47,68],[a*44,57],[a*53,42],[a*51,75]],violet)
   if(t<1.24)for(let i=0;i<3;i++){
    let k=y+i*12
    shape([[a*53,k+8],[a*46,k],[a*40,k+8]],i? violet:white,2)
   }
  }
  box(-17,61,34,14,'#451e78',null,4);txt('120',0,72,12,'#f6dbff')
 }
 if(m&1){
  box(-34,0,68,14,'#2e1b08db',null,5)
  for(let i=0;i<5;i++){
   let a=cap((t-i*.11)/.3)
   gem((i-2)*13,7+12*(1-a),a*(6+4*Math.sin(a*Math.PI)),sun,5,(1-a)*tau)
  }
 }
 if(m&2){
  let a=cap(t/.83),y=15-33*(1-a)**2
  if(a<1){
   c.save();c.translate(0,71-48*a);c.rotate(a*tau)
   for(let i=0;i<3;i++){c.rotate(tau/3);c.strokeStyle=ice;c.lineWidth=1.5;c.beginPath();c.ellipse(0,0,48,17,0,0,1.8);c.stroke();gem(48,0,6,white)}
   c.restore()
  }
  c.save();c.translate(35,y);c.scale(1+.28*Math.sin(a*Math.PI),1+.28*Math.sin(a*Math.PI))
  oval(0,0,14,14,'#00334beb')
  shape([[-11,-6],[-5,-1],[0,-10],[5,-1],[11,-6],[8,6],[-8,6]],ice)
  shape([[-8,8],[8,8]],white,1.6);gem(0,0,4,'#147388');c.restore()
 }
 let b=cap((t-.8)/1.1)
 if(m&&b>0&&b<1){
  c.globalCompositeOperation='lighter'
  let burst=Math.sin(Math.PI*b)**3
  if(full){
   let r=15+93*b
   c.globalAlpha=(1-b)*.45
   for(let i=0;i<24;i++){
    let a=i*tau/24+b*.32
    shape([[0,41],[r*Math.sin(a),41+r*Math.cos(a)],[r*Math.sin(a+.06),41+r*Math.cos(a+.06)]],colors[i%5])
   }
   c.beginPath();c.arc(0,41,r,0,tau);c.lineWidth=2;c.strokeStyle=white;c.stroke()
  }
  c.globalAlpha=(1-b)*.86
  for(let i=0;i<(full?46:9);i++){
   let a=i*2.4+j+idx,d=(full?6:32)+Math.sqrt(b)*(23+i%7*9)
   gem(Math.cos(a)*d,41+Math.sin(a)*d+32*b*b,1+(2+i%6)*Math.sin(Math.PI*b),colors[i%colors.length],4,a+b*4)
  }
  if(full){
   c.globalCompositeOperation='source-over'
   for(let i=0;i<26;i++){
    let a=i*2.4+idx+j,x=(z/2-5)*Math.cos(a),y=(H-13)*b-25*(i%4)+15
    c.save();c.translate(x,y);c.rotate(a+b*10)
    c.fillStyle=colors[i%5];c.fillRect(-1.6,-3,3.2,6);c.restore()
   }
  }
  c.globalAlpha=burst*.8;gem(0,full?36:8,full?19:9,white)
 }
 c.restore()
}
function voice(source,gain,end){
 voices.add(source)
 source.onended=()=>{voices.delete(source);source.disconnect();gain.disconnect()}
 source.connect(gain).connect(sound.destination);source.start();source.stop(end)
}
function silence(){
 for(const source of voices){source.disconnect();source.stop()}
 voices.clear()
}
function ping(freq,volume=.07){
 if(!sound||sound.state!=='running'||!enabled)return
 let now=sound.currentTime
 for(let [mult,gain] of [[1,volume],[2.01,volume*.28],[3.94,volume*.1]]){
  let o=sound.createOscillator(),g=sound.createGain()
  o.frequency.value=freq*mult;g.gain.setValueAtTime(.0001,now);g.gain.exponentialRampToValueAtTime(gain,now+.008);g.gain.exponentialRampToValueAtTime(.0001,now+.58/mult**.5)
  voice(o,g,now+.64)
 }
}
function paintArrival(t,d,card,last){
 const ease=x=>x*x*(3-2*x),arrive=cap((t-.17)/.4),go=ease(cap((t-last+.53)/.53))
 const midX=960+(d.x+d.w/2-960)*go,midY=566+(d.y+d.h/2-566)*go+470*(1-arrive)**3-115*Math.sin(Math.PI*go)
 const m=card?Number(card.np===5)+2*Number(!!card.grand)+4*Number(card.lv===120):-1
 const accent=m<0?blue:m===7?'#ffea85':m&2?'#78faff':m&4?'#d4a2ff':gold
 c.save()
 c.globalAlpha=cap(t*5)*(1-go)
 c.fillStyle='#010818c7';c.fillRect(-3000,-3000,8000,8000)
 let aura=c.createRadialGradient(960,555,0,960,555,630)
 aura.addColorStop(0,accent+'73');aura.addColorStop(1,accent+'00')
 c.fillStyle=aura;c.fillRect(0,0,1920,1080)
 c.save();c.translate(960,555)
 for(let k=0;k<3;k++){
  let R=(320+53*k)*(1+.06*Math.sin(t*3+k))
  c.save();c.rotate((k%2?1:-1)*(t*(1.7-k*.4)+.6))
  c.strokeStyle=accent+'91';c.lineWidth=k===1?3:1
  for(let i=0;i<12;i++){
   c.rotate(tau/12);c.beginPath();c.arc(0,0,R,.03,.47);c.stroke()
   gem(R,0,i%3?6:16,i%3?accent:white)
  }
  c.restore()
 }
 if(m===7&&t>.86){
  for(let i=0;i<100;i++){
   let a=i*2.4+idx,v=cap((t-.86-(i%5)*.036)/.91),r=160+Math.sqrt(v)*(220+i%13*37)
   c.save();c.translate(Math.cos(a)*r,Math.sin(a)*r+v*v*130)
   c.rotate(i+v*5);gem(0,0,Math.sin(v*Math.PI)*(6+i%16),[gold,blue,'#ff8bc2','#bc9bff',white][i%5]);c.restore()
  }
 }
 c.restore()
 txt(String(d.seat).padStart(2,'0')+'    /    '+d.name,960,119,40,white,'center',720)
 if(t<.25)txt('揭 晓',960,536,44,accent)
 c.restore()
 if(!arrive)return
 let q=(1-(1-arrive)**3+.065*Math.sin(arrive*Math.PI))*(1-go)
 let w=q*410+go*Math.min(d.w,d.h*.68),h=q*623+go*Math.min(d.h,d.w*1.55)
 c.save();c.globalAlpha=1-.75*go**7;c.translate(midX,midY);c.rotate((1-arrive)*-.15+.065*Math.sin(Math.PI*go))
 c.scale(w/410,h/623);c.translate(-205,-311.5)
 let bg=c.createLinearGradient(0,0,410,623);bg.addColorStop(0,'#214360');bg.addColorStop(.56,'#0c2037');bg.addColorStop(1,'#101b32')
 box(0,0,410,623,bg,accent,22)
 if(card){
  if(atlas.naturalWidth)c.drawImage(atlas,(d.icon%22)*116,Math.floor(d.icon/22)*116,116,116,25,18,360,360)
  box(21,320,368,59,'#08172af7',null,8)
  txt('Lv.'+card.lv+'    ·    宝具 '+card.np,205,361,32,accent)
  txt(card.sk.join('   '),205,431,38,white)
  txt(card.ap.join('  '),205,478,31,dim)
  txt('羁绊 '+card.bond,205,531,35,accent)
 }else{
  txt('抱歉啦…',205,433,47,blue);txt('这次还没抽到',205,498,29,dim)
 }
 box(9,552,392,61,'#214059',null,12)
 txt(d.name,205,594,32,white,'center',360)
 c.save();c.translate(0,0);effect({side:360,w:410,h:623,j:0,mask:m},cap((t-.27)/1.46)*2);c.restore()
 c.restore()
 if(t>.58&&go<.8){
  let tags=!card?['未持有']:[m&1?'五宝':'',m&2?'戴冠':'',m&4?'120 级':''].filter(Boolean)
  if(!tags.length)tags=['宝具 '+card.np]
  c.save();c.globalAlpha=cap((t-.58)*6)*(1-go)
  txt(tags.join('   ✦   '),960,979,46,accent);c.restore()
 }
}

 // Short papery thump, generated locally only after user interaction.
 function pop(){
  if(!enabled||sound?.state!=='running')return
  const rate=sound.sampleRate,buf=sound.createBuffer(1,Math.ceil(rate*.24),rate),samples=buf.getChannelData(0)
  let low=0
  for(let i=0;i<samples.length;i++){
   const t=i/rate,noise=Math.random()*2-1
   low+=.09*(noise-low)
   samples[i]=Math.min(1,t*650)*(low*Math.exp(-23*t)+noise*.25*Math.exp(-52*t)+.46*Math.sin(42*(1-Math.exp(-20*t)))*Math.exp(-29*t))
  }
  const source=sound.createBufferSource(),gain=sound.createGain()
  gain.gain.value=.12;source.buffer=buf;voice(source,gain,sound.currentTime+.25)
 }
 function shine(x,y,size,color){
  const light=c.createRadialGradient(x,y,0,x,y,size)
  light.addColorStop(0,color);light.addColorStop(1,color.slice(0,7)+'00')
  c.fillStyle=light;c.fillRect(x-size,y-size,size*2,size*2)
 }
 function gild(x,y){
  const g=c.createLinearGradient(-x,-y,x,y)
  const stops=['#aa6124','#ffdc76','#fffadc','#e8a239','#ffe992','#96501b']
  stops.forEach((col,i)=>g.addColorStop(i/5,col))
  return g
 }
 function cannon(age){
  const flash=cap(1-age/.23)*Number(age>=0)
  c.save();c.globalAlpha=cap((age+.21)*7)*cap((1.13-age)*3)
  c.translate(-95*(1-cap((age+.21)*6))**2-11*flash-130*cap((age-.78)*3)**2,0)
  const brass=gild(0,26)
  shape([[-170,-19],[-8,-26],[-8,26],[-170,19]],brass)
  shape([[-155,-15],[-15,-21],[-15,21],[-155,15]],'#10436b')
  shape([[-155,-12],[-15,-18],[-15,-10],[-155,-7]],'#287cab')
  for(const x of [-119,-90,-22])box(x,-24,6,48,brass,'#bc7d2c',3)
  gem(-54,0,17,gold);gem(-54,0,9,'#4edcfd')
  shape([[-74,0],[-38,0]],gold,1)
  box(-14,-29,14,58,brass,'#ffdd8b',4)
  oval(0,0,9,29,brass);oval(1,0,6,23,'#643813')
  if(flash){
   c.globalAlpha*=flash;shine(12,0,107,'#fff2bded')
   gem(9,0,38+14*(1-flash),white,8)
  }
  c.restore()
 }
 function award(label,w,h,t){
  const a=cap((t-.26)*3.8),fade=cap((2.18-t)*3)
  if(!a||!fade)return
  const size=Math.min(1.12,w/530,h/430)
  c.save()
  c.translate(w/2,Math.min(112,h*.12)+12*size-40*(1-a)**3-9*(1-fade))
  c.scale(size,size);c.globalAlpha=a*fade
  const brass=gild(0,37)
  for(const side of [-1,1]){
   c.save();c.scale(side,1)
   shape([[135,-20],[234,-20],[209,0],[234,20],[135,20]],'#0c3556ec')
   shape([[142,-31],[193,-31],[219,0],[193,31],[142,31]],'#ddae59')
   shape([[172,-18],[242,-18],[222,0],[242,18],[172,18]],'#0b2949')
   gem(211,0,9,gold,4,t*.6)
   c.restore()
  }
  const edge=[[-190,0],[-159,-35],[159,-35],[190,0],[159,35],[-159,35],[-190,0]]
  shape(edge,'#0c2038f5');shape(edge,brass,2)
  shape([[-151,-29],[151,-29]],'#70d5ed9c',1)
  shape([[-151,29],[151,29]],'#70d5ed9c',1)
  for(const side of [-1,1])gem(side*153,0,7,blue)
  shine(0,-46,45,'#ffaa2f69')
  shape([[-24,-54],[-10,-44],[0,-63],[10,-44],[24,-54],[19,-33],[-19,-33]],brass)
  gem(0,-43,7,'#195580');gem(0,-43,4,'#96f7ff')
  for(const x of [-24,0,24])oval(x,x?-54:-63,2.5,2.5,'#fffade')
  txt(label+' · 展示完成',0,10,29,'#fff2c5','center',269)
  c.restore()
 }
 function celebrate(classLabel){
  stop()
  if(reduce.matches||document.hidden)return
  const label=String(classLabel||'冠位').trim(),start=performance.now()
  const colors=['#ffcf5a','#5ad8ff','#fff1b7','#309eff','#ffa731','#f9fcff']
  // Each side has its own burst. No card images or room requests are needed.
  const bursts=[1,-1].map((side,j)=>({
   side,delay:.21+j*.12,fired:false,
   pieces:seq(innerWidth<600?57:96).map(i=>({
    target:.07+.8*Math.random(),apex:.06+.51*Math.random(),rise:.42+.72*Math.random(),
    phase:Math.random()*tau,spin:4+Math.random()*7,size:3+Math.random()*4,
    color:colors[i%colors.length],kind:i<7?'ribbon':i%8?'foil':'star'
   }))
  }))
  canvas.hidden=false
  function frame(){
   const t=(performance.now()-start)/1000
   if(t>=2.65||document.hidden||reduce.matches){stop();return}
   const w=innerWidth,h=innerHeight,dpr=Math.min(devicePixelRatio||1,2,Math.sqrt(3200000/(w*h)))
   const pw=Math.round(w*dpr),ph=Math.round(h*dpr)
   if(canvas.width!==pw||canvas.height!==ph){canvas.width=pw;canvas.height=ph}
   c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h)
   const k=Math.min(1.2,Math.max(.54,w/930),h/600),angle=Math.min(1.04,Math.atan2(.63*h,.48*w))
   for(const b of bursts){
    const age=t-b.delay
    if(!b.fired&&age>=0){b.fired=true;if(age<.16)pop()}
    c.save();c.translate(b.side===1?0:w,0);c.scale(b.side,1)
    const x0=94*k*Math.cos(angle),y0=h*.81-94*k*Math.sin(angle)
    c.save();c.translate(x0,y0);c.rotate(-angle);c.scale(k,k);cannon(age);c.restore()
    if(age>0)for(const p of b.pieces){
     const s=age/p.rise,q=Math.max(0,age-p.rise),a=p.phase+age*p.spin
     const x=x0+(w*p.target-x0)*(1-Math.exp(-1.75*s))+18*k*Math.sin(a*.64)*cap(s)
     const y=y0-(y0-p.apex*h)*(1-Math.max(0,1-s)**2)+h*.76*q*q/(.7+q)
     const r=p.size*(.52+.48*k)
     c.globalAlpha=cap((2.61-t)*2.6)*cap(s*9)
     if(p.kind==='ribbon'){
      const len=k*(62+11*p.size)*cap(s*2)
      c.lineWidth=3.6*k
      c.beginPath()
      for(let l=0;l<=25;l++){
       const u=l/25
       c.lineTo(x+Math.sin(a+u*16)*10*k-u*len*.44*(1-cap(s)),y+u*len)
      }
      c.strokeStyle=p.color;c.stroke()
     }else if(p.kind==='star'){
      gem(x,y,r*(1.1+.6*Math.sin(a)),p.color,4,a*.19)
     }else{
      c.save();c.translate(x,y);c.rotate(a*.54)
      c.fillStyle=p.color;c.fillRect(-r*.53,-r*Math.cos(a),r*1.06,2*r*Math.cos(a));c.restore()
     }
    }
    c.restore()
   }
   award(label,w,h,t)
   raf=requestAnimationFrame(frame)
  }
  frame()
 }
 function stop(){
  cancelAnimationFrame(raf);raf=0;canvas.hidden=true;silence()
  if(hiddenNode)hiddenNode.style.visibility=''
  hiddenNode=null
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()})
 window.addEventListener('pagehide',stop)
 reduce.addEventListener('change',()=>{if(reduce.matches)stop()})
 function show(row,icon,round,mine){
  if(row.seat!==mine||reduce.matches||document.hidden)return
  stop();idx=round
  const node=document.getElementById('seat'+row.seat)
  if(!node){stop();return}
  let start=performance.now(),last=row.unit?2.19:1.43,tone=0,beats=row.unit?[.34,.64,.94]:[.4]
  let pixel=Math.min(2,devicePixelRatio||1)
  canvas.width=Math.round(innerWidth*pixel);canvas.height=Math.round(innerHeight*pixel);canvas.hidden=false
  const scale=Math.min(innerHeight/1080,innerWidth/660)*pixel
  hiddenNode=node;node.style.visibility='hidden'
  function frame(){
   const t=(performance.now()-start)/1000
   if(t>=last||!node.isConnected){
    stop()
    if(node.isConnected){
     node.classList.remove('pop');void node.offsetWidth;node.classList.add('pop')
     ping(row.unit?1245:380)
    }
    return
   }
   while(tone<beats.length&&t>=beats[tone]){ping(row.unit?[830,1108,1661][tone]:510);tone++}
   let b=node.getBoundingClientRect()
   let x0=canvas.width/2-960*scale,y0=canvas.height/2-540*scale
   let d={...row,icon,x:(b.x*pixel-x0)/scale,y:(b.y*pixel-y0)/scale,w:b.width*pixel/scale,h:b.height*pixel/scale}
   c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,canvas.width,canvas.height)
   c.setTransform(scale,0,0,scale,x0,y0)
   paintArrival(t,d,row.unit,last)
   raf=requestAnimationFrame(frame)
  }
  frame()
 }
 return {stop,show,celebrate,sound:on=>{enabled=on;if(!on)silence()}}
})()
