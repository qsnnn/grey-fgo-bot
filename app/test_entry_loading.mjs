import assert from 'node:assert/strict';
import vm from 'node:vm';
import { loadingScript, loadingMarkup } from './sites/qsnnn-connect/worker/cinematic-loading.js';
import { page } from './sites/qsnnn-connect/worker/page.js';

assert.match(page,/<body class="booting">/);
assert.doesNotMatch(loadingMarkup.split('>')[0],/\bhidden\b/);
assert.doesNotMatch(loadingMarkup,/boot-initial-status|正在加载画面/);
assert.match(loadingMarkup,/id="boot-frame-0"[^>]+class="is-shown"/);
assert.ok(page.indexOf('classList.add("task-entry")')<page.indexOf('<body'));

function fixture(task=false){
  const classes=()=>{const names=new Set();return {add:n=>names.add(n),remove:n=>names.delete(n),contains:n=>names.has(n)};};
  const pending=[];let decoded=0,clock=0,id=0;const timers=[];
  const element=()=>({classList:classes(),hidden:false,style:{setProperty(){}},setAttribute(){},removeAttribute(){},contains:()=>false,textContent:''});
  const image=()=>({...element(),decode:()=>{decoded++;return new Promise(resolve=>pending.push(resolve));}});
  const frames=Array.from({length:9},image),actions=Array.from({length:3},image),add=image();
  const nodes=new Map(['boot-loader','site-content','boot-initial-status','boot-fill','boot-progress','boot-state'].map(n=>[n,element()]));
  nodes.set('boot-add-image',add);const panel=element(),body=element();
  const context=vm.createContext({document:{body,documentElement:{classList:{contains:n=>task&&n==='task-entry'}},querySelectorAll:s=>s==='.boot-scene img'?frames:actions,querySelector:()=>panel,getElementById:n=>nodes.get(n)},matchMedia:()=>({matches:false}),setTimeout:(fn,delay)=>{const key=++id;timers.push({key,fn,time:clock+delay});return key;},clearTimeout:key=>{const at=timers.findIndex(t=>t.key===key);if(at>=0)timers.splice(at,1);}});
  vm.runInContext(loadingScript,context);
  const advance=ms=>{const until=clock+ms;for(;;){timers.sort((a,b)=>a.time-b.time);if(!timers.length||timers[0].time>until)break;const timer=timers.shift();clock=timer.time;timer.fn();}clock=until;};
  return {frames,nodes,body,advance,ready:()=>vm.runInContext('bootReady()',context),decodeAll:()=>pending.forEach(resolve=>resolve()),decoded:()=>decoded};
}
const flush=async()=>{for(let n=0;n<12;n++)await Promise.resolve();};
const normal=fixture();await flush();normal.ready();
assert.equal(normal.nodes.get('boot-loader').hidden,false);
assert.equal(normal.frames[0].classList.contains('is-shown'),true,'The character loading scene must be visible immediately');
assert.equal(normal.decoded(),13,'Other frames warm up in the background');
normal.decodeAll();await flush();
assert.equal(normal.frames[0].classList.contains('is-shown'),true);
normal.advance(3360);assert.equal(normal.body.classList.contains('booting'),false);
normal.advance(650);assert.equal(normal.nodes.get('boot-loader').hidden,true);

const direct=fixture(true);await flush();
assert.equal(direct.decoded(),0,'Binding/verification links must not wait for animation decoding');
direct.advance(0);
assert.equal(direct.body.classList.contains('booting'),false,'Task links enter the operation page without waiting for API or animation');
direct.ready();direct.advance(0);
assert.equal(direct.body.classList.contains('booting'),false);
assert.equal(direct.nodes.get('boot-loader').hidden,true);
assert.equal(direct.frames.some(f=>f.classList.contains('is-shown')),false);
console.log('PASS: character scene is the only home loader; no preliminary loading screen; task links enter immediately without animation or blocking on API');
