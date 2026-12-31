// Local, silent replay export. One seekable WebM cluster per public round.
;(() => {
'use strict'
const W=1920,H=1080
const gold='#ffdb93',ice='#86e2ef',white='#f3f8ff',dim='#a3bed3'
const classes=['剑阶','弓阶','枪阶','骑阶','术阶','杀阶','狂阶','额外Ⅰ','额外Ⅱ']
const pad=n=>String(n).padStart(2,'0')

// EBML sizes are variable-length unsigned integers. Keep offsets fixed-width
// inside SeekHead so its size doesn't depend on the final position of Cues.
const bytes=(n,size)=>Uint8Array.from({length:size},(_,i)=>n>>>((size-1-i)*8))
const id=n=>bytes(n,Math.max(1,Math.ceil(Math.log2(n+1)/8)))
const text=new TextEncoder()
// Assemble headers as byte slices. Only commit one browser Blob per round,
// avoiding thousands of dependent temporary Blobs in a 200-round export.
const packet=(...parts)=>({
 size:parts.reduce((sum,p)=>sum+(p.size??p.byteLength),0),
 parts:parts.flatMap(p=>p.parts||[p])
})
function tag(type,...parts){
 const content=packet(...parts),size=content.size
 const len=size<127?[128+size]:size<16383?bytes(0x4000+size,2)
   :size<0xfffffff?bytes(0x10000000+size,4):[8,...bytes(size,4)]
 return packet(id(type),new Uint8Array(len),content)
}
function val(type,v){
 return tag(type,typeof v==='string'?text.encode(v):typeof v==='number'?id(v):v)
}
const timeTag=(type,n)=>val(type,bytes(n,4))
function cluster(start,samples){
 if(!samples[0]?.key)throw Error('视频关键帧缺失，请重试。')
 const blocks=samples.map(({data,time,end,key},i)=>{
  const block=tag(0xa1,new Uint8Array([0x81]),bytes(time-start,2),new Uint8Array([0]),data)
  const reference=key?[]:[timeTag(0xfb,samples[i-1].time-time)]
  return tag(0xa0,block,val(0x9b,end-time),...reference)
 })
 return new Blob(tag(0x1f43b675,timeTag(0xe7,start),...blocks).parts)
}
function webm(chunks,interval){
 const head=tag(0x1a45dfa3,val(0x4286,1),val(0x42f7,1),val(0x42f2,4),val(0x42f3,8),
   val(0x4282,'webm'),val(0x4287,2),val(0x4285,2))
 const duration=new ArrayBuffer(8)
 new DataView(duration).setFloat64(0,interval*chunks.length)
 const info=tag(0x1549a966,val(0x2ad7b1,1000000),val(0x4d80,'Grey'),val(0x5741,'Grey'),val(0x4489,duration))
 const tracks=tag(0x1654ae6b,tag(0xae,val(0xd7,1),val(0x73c5,1),val(0x83,1),val(0x86,'V_VP8'),
   tag(0xe0,val(0xb0,W),val(0xba,H))))
 const entry=(type,pos)=>tag(0x4dbb,val(0x53ab,id(type)),timeTag(0x53ac,pos))
 const seek=(pos,cues)=>tag(0x114d9b74,entry(0x1549a966,pos),entry(0x1654ae6b,pos+info.size),entry(0x1c53bb6b,cues))
 const offset=seek(0,0).size
 let pos=offset+info.size+tracks.size
 const cues=tag(0x1c53bb6b,...chunks.map((chunk,i)=>{
  const at=pos
  pos+=chunk.size
  return tag(0xbb,timeTag(0xb3,i*interval),tag(0xb7,val(0xf7,1),timeTag(0xf1,at)))
 }))
 const segment=tag(0x18538067,seek(offset,pos),info,tracks,...chunks,cues)
 return new Blob([...head.parts,...segment.parts],{type:'video/webm'})
}

function canvas(){
 const c=document.createElement('canvas')
 c.width=W;c.height=H
 return c.getContext('2d',{alpha:false})
}
function box(c,x,y,w,h,fill,r=12,stroke=''){
 c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=fill;c.fill()
 if(stroke){c.strokeStyle=stroke;c.lineWidth=1.3;c.stroke()}
}
function label(c,value,x,y,size,color=white,max=W,align='left',weight=600){
 c.font=weight+' '+size+'px "Microsoft YaHei","PingFang SC",system-ui,sans-serif'
 c.textAlign=align;c.textBaseline='middle';c.fillStyle=color
 let s=String(value)
 if(c.measureText(s).width>max){
  const parts=Array.from(s)
  while(parts.length&&c.measureText(parts.join('')+'…').width>max)parts.pop()
  s=parts.join('')+'…'
 }
 c.fillText(s,x,y,max)
}
function portrait(c,sheet,index,x,y,d){
 if(!Number.isInteger(index)||index<0||index>=484)return
 const w=sheet.naturalWidth/22,h=sheet.naturalHeight/22
 c.save();c.beginPath();c.roundRect(x,y,d,d,d*.12);c.clip()
 c.drawImage(sheet,(index%22)*w,Math.floor(index/22)*h,w,h,x,y,d,d)
 c.restore()
}
function crown(c,x,y){
 c.save();c.translate(x,y)
 c.beginPath();c.moveTo(0,1);c.lineTo(6,6);c.lineTo(10,-1)
 c.lineTo(14,6);c.lineTo(20,1);c.lineTo(17,12);c.lineTo(3,12)
 c.closePath();c.fillStyle=gold;c.fill()
 c.fillRect(3,13,14,2);c.restore()
}
function seat(c,images,catalog,f,a,rect,show){
 const {x,y,w,h}=rect,grand=f.phase==='grand',host=a.seat===f.hostSeat
 const u=show&&a.status==='uploaded'&&a.unit,info=catalog[a.svtId||f.svtId]
 c.save();c.translate(x,y);c.scale(w/174,h/154)
 box(c,1,1,172,152,u?'#152f47':'#0d2135',10,host?'#ddba77':u?'#395b74':'#23425c')
 box(c,8,6,24,19,host?'#f9d98e':'#284660',5)
 label(c,pad(a.seat),20,16,13,host?'#172438':ice,22,'center',700)
 label(c,a.name||'御主',38,16,15,host?gold:white,a.left||a.timed?89:128)
 if(a.left||a.timed)label(c,a.left?'离席':'自动',165,16,12,dim,36,'right')
 if(!u){
  const state=a.status==='waiting'?'未回应':!show?(grand?'已封存':'待翻牌'):a.forcedSkip?'本席未选':
    ({skipped:'已跳过',missing:'未持有',waiting:'未回应',locked:'已封存'})[a.status]||'未展示'
  const mark=a.status==='waiting'?'◇':show&&a.status==='missing'?'×':show?'–':'◇'
  label(c,mark,87,75,32,show?dim:host?gold:ice,90,'center')
  label(c,state,87,112,17,dim,154,'center')
  c.restore();return
 }
 const d=grand?56:72,y0=31,k=d+17
 portrait(c,images.cards,info?.icon,9,y0,d)
 if(u.grand){
  box(c,7,28,25,20,'#091b2e',5)
  crown(c,9,30)
 }
 const ce=info?.bondCes?.find(b=>Number.isInteger(b.icon)&&u.bondCes?.includes(b.id))
 if(ce){
  const w=images.bonds.naturalWidth/22,h=images.bonds.naturalHeight/22
  box(c,d-20,y0+d-13,32,16,'#a2dae9',2)
  c.drawImage(images.bonds,ce.icon%22*w,Math.floor(ce.icon/22)*h,w,h,d-19,y0+d-12,30,14)
 }
 const dy=grand?20:24
 label(c,'Lv.'+u.lv,k,y0+9,16,u.lv===120?'#e3c3ff':white,165-k)
 label(c,'宝具 '+u.np,k,y0+9+dy,15,u.np===5?gold:white,165-k)
 label(c,'羁绊 '+(u.bond??'?'),k,y0+9+2*dy,15,ice,165-k)
 if(grand)label(c,(info?.rarity??'?')+'★ '+(info?.name||'从者'),9,100,14,gold,156)
 for(const [y,key,title] of [[121,'sk','主动'],[141,'ap','追加']]){
  label(c,title,9,y,13,dim,35)
  u[key]?.forEach((lv,i)=>label(c,lv,55+24*i,y,14,lv===10?gold:white,23,'center'))
 }
 c.restore()
}
function layout(list,grand){
 const n=list.length,rows=n<=4?1:n<=10?2:n<=21?3:n<=32?4:n<=50?5:Math.ceil(Math.sqrt(n/2.1))
 const cols=Math.ceil(n/rows),gap=12
 const maxW=(1816-gap*(cols-1))/cols,maxH=(828-gap*(rows-1))/rows
 const w=Math.floor(Math.min(maxW,1.2*maxH,646)),h=Math.floor(Math.min(maxH,.95*w,568))
 const y0=Math.round(576-(rows*(h+gap)-gap)/2)
 const order=list.filter(a=>a.seq>0).sort((a,b)=>a.seq-b.seq)
 const items=[]
 for(let r=0;r<rows;r++){
  const count=Math.floor(n/rows)+(r<n%rows?1:0)
  const x0=Math.round((W-count*(w+gap)+gap)/2)
  for(let j=0;j<count;j++){
   const a=list[items.length]
   const start=grand||order.length<2?0:.62*Math.max(0,order.indexOf(a))/(order.length-1)
   items.push({x:x0+j*(w+gap),y:y0+r*(h+gap),w,h,a,start})
  }
 }
 return items
}
function scene(c,images,catalog,f,index,count){
 const grand=f.phase==='grand',card=catalog[f.svtId],accent=grand?gold:ice
 const bg=c.createLinearGradient(0,0,W,H)
 bg.addColorStop(0,grand?'#233247':'#173952');bg.addColorStop(1,'#061322')
 c.fillStyle=bg;c.fillRect(0,0,W,H)
 const tx=grand?54:182
 if(!grand)portrait(c,images.cards,card?.icon,54,26,106)
 const region=f.region==='JP'?'日服':'国服'
 const sub=grand?'戴冠战   /   第 '+f.grandIndex+' 席，共 9 席':
   '五星报菜名   /   第 '+f.round+' 骑，共 '+f.total+' 骑'
 label(c,sub+'   ·   '+region+(f.practice?'   ·   模拟房':''),tx,45,25,accent)
 label(c,grand?classes[f.grandIndex-1]:(card?.name||'五星从者'),tx,101,48,white,1070)
 box(c,54,147,1812,2,'#31516c',1)
 label(c,'青石出品    /    GREY',54,1034,22,dim)
 box(c,322,1030,1360,6,'#264862',3)
 box(c,322,1030,1360*(index+1)/count,6,accent,3)
 label(c,(index+1)+' / '+count,1866,1034,24,accent,180,'right')
}
function paintRound(back,front,images,catalog,f,index,count){
 const seats=[...f.seats,...(f.replaced||[])].filter(a=>a.status!=='empty')
 const grand=f.phase==='grand'
 const items=layout(seats,grand)
 scene(back,images,catalog,f,index,count)
 front.drawImage(back.canvas,0,0)
 label(back,grand?'即将揭晓':'依次翻牌',1866,79,32,dim,540,'right')
 const shown=seats.filter(a=>a.status==='uploaded').length
 label(front,(grand?'展示 ':'持有 ')+shown+' / '+seats.length,1866,55,37,gold,540,'right')
 const stats=[['missing','未持有'],['skipped','跳过'],['waiting','未回应']]
   .map(([kind,name])=>[seats.filter(a=>a.status===kind).length,name])
   .filter(([n])=>n).map(([n,name])=>name+' '+n)
 label(front,stats.join('　·　')||'全员展示',1866,106,23,dim,560,'right')
 for(const rect of items){
  seat(back,images,catalog,f,rect.a,rect,rect.a.status==='waiting')
  seat(front,images,catalog,f,rect.a,rect,true)
 }
 return (c,p)=>{
  if(p===0||p===1){c.drawImage(p===0?back.canvas:front.canvas,0,0);return}
  c.drawImage(back.canvas,0,0)
  for(const {x,y,w,h,start,a} of items){
   if(a.status==='waiting')continue
   const t=Math.min(1,Math.max(0,(p-start)/(grand ? .89 : .38)))
   if(t===0)continue
   // Erase the back before narrowing a card to its edge.
   c.fillStyle='#10263a';c.fillRect(x,y,w,h)
   const width=Math.max(1,Math.round(Math.abs(Math.cos(t*Math.PI))*w))
   c.drawImage(t<.5?back.canvas:front.canvas,x,y,w,h,x+(w-width)/2,y,width,h)
  }
 }
}
// WebP lossy frames contain a VP8 keyframe. This fallback also works without
// WebCodecs and doesn't need recording permission or real-time playback.
async function still(c){
 const blob=await new Promise(resolve=>c.toBlob(resolve,'image/webp',.86))
 if(blob?.type==='image/webp'){
  const view=new DataView(await blob.arrayBuffer())
  for(let i=12;i+8<view.byteLength;){
   const length=view.getUint32(i+4,true)
   if(view.getUint32(i)===0x56503820&&i+8+length<=view.byteLength)return blob.slice(i+8,i+8+length)
   i+=8+length+(length%2)
  }
 }
 throw Error('此浏览器不能生成 WebM 视频，请使用新版 Chrome 或 Edge。')
}
async function render({frames,catalog,seconds=4,onProgress,signal}){
 function check(){
  if(signal?.aborted)throw new DOMException('已取消导出','AbortError')
 }
 check()
 if(!frames.length||frames.some(f=>!f.seats?.length||!['playing','grand'].includes(f.phase)||
   f.phase==='grand'&&(f.complete===false||f.seats.some(a=>['locked','waiting'].includes(a.status)))))
  throw Error('请先选择已公开的回放轮次。')
 const interval=([2,4,6,8].includes(Number(seconds))?Number(seconds):8)*1000
 const images={cards:new Image(),bonds:new Image()}
 await Promise.all(Object.entries(images).map(async ([key,img])=>{
  img.src=key+'.webp'
  try{await img.decode()}catch{throw Error('图鉴加载失败，请检查连接后重试。')}
 }))
 check()
 const back=canvas(),front=canvas(),output=canvas(),chunks=[]
 const cfg={codec:'vp8',width:W,height:H,framerate:12,bitrate:6600000,latencyMode:'realtime'}
 let encoder,failed,encoded=[]
 try{
  if(window.VideoEncoder&&window.VideoFrame&&(await VideoEncoder.isConfigSupported(cfg).catch(()=>null))?.supported){
   encoder=new VideoEncoder({output(chunk){
    const data=new Uint8Array(chunk.byteLength)
    chunk.copyTo(data)
    encoded.push({time:Math.round(chunk.timestamp/1000),key:chunk.type==='key',data})
   },error(e){failed=e}})
   encoder.configure(cfg)
  }
  onProgress?.(0)
  for(const [i,f] of frames.entries()){
   check()
   const paint=paintRound(back,front,images,catalog,f,i,frames.length)
   const start=i*interval
   // Sparse variable-rate video. Long sessions use fewer in-between frames
   // but retain every final board and exactly the requested hold duration.
   const steps=!encoder?2:frames.length>50?5:f.phase==='grand'?7:10
   encoded=[]
   for(let k=0;k<=steps;k++){
    check()
    const time=start+Math.round(k*(f.phase==='grand'?560:800)/steps)
    paint(output,k/steps)
    if(encoder){
     if(failed)throw failed
     const frame=new VideoFrame(output.canvas,{timestamp:time*1000})
     try{encoder.encode(frame,{keyFrame:k===0})}finally{frame.close()}
    }else encoded.push({time,key:true,data:await still(output.canvas)})
   }
   if(encoder)await encoder.flush()
   check()
   if(failed||encoded.length!==steps+1)throw Error('视频编码未完成，请重新导出。')
   encoded.forEach((s,k)=>{s.end=encoded[k+1]?.time??start+interval})
   chunks.push(cluster(start,encoded))
   onProgress?.((i+1)/frames.length)
   if(i+1<frames.length)await new Promise(r=>setTimeout(r,0))
  }
  check()
  return webm(chunks,interval)
 }finally{
  if(encoder&&encoder.state!=='closed')encoder.close()
  for(const c of [front,back,output])c.canvas.width=c.canvas.height=1
 }
}
window.RollVideo=Object.freeze({export:render})
})()
