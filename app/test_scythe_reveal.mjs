import assert from 'node:assert/strict';
import vm from 'node:vm';
import { createHash } from 'node:crypto';
import { scytheScript } from './sites/qsnnn-connect/worker/scythe-reveal.js';
import { grayActionFrames, grayActionDurations, grayOriginalFrameCount } from './sites/qsnnn-connect/worker/gray-action-art.js';

assert.equal(grayOriginalFrameCount,21);
assert.equal(grayActionFrames.length,29);
const originalHash=createHash('sha256');
for(const frame of grayActionFrames.slice(0,21)) originalHash.update(Buffer.from(frame.split(',')[1],'base64'));
assert.equal(originalHash.digest('hex'),'66b7dce0d5dfe46554a94f1dd89e92396cda6a9eab6464b9aa21b396bf3f706d','All original frames must remain unchanged before continuation');

function fixture(reduced=false,task=false) {
  const classes=new Set(['booting']);let observe,clock=0;const timers=[];
  const body={classList:{add:(...names)=>names.forEach(n=>classes.add(n)),remove:(...names)=>names.forEach(n=>classes.delete(n)),contains:n=>classes.has(n)}};
  const content={inert:true,attributes:new Map(),setAttribute(k,v){this.attributes.set(k,v);},removeAttribute(k){this.attributes.delete(k);}};
  const frames=Array.from({length:grayActionFrames.length},(_,index)=>{const names=new Set(index===0?['is-active']:[]);return {decode:()=>Promise.resolve(),classList:{add:n=>names.add(n),remove:n=>names.delete(n),contains:n=>names.has(n)}};});
  const context={document:{body,documentElement:{classList:{contains:n=>task&&n==='task-entry'}},getElementById:()=>content,querySelectorAll:()=>frames},matchMedia:()=>({matches:reduced}),MutationObserver:class{constructor(fn){observe=fn;}observe(){}disconnect(){}},setTimeout:(fn,delay)=>{timers.push({fn,time:clock+delay});return timers.length;}};
  vm.runInNewContext(scytheScript,context);
  const advance=ms=>{const until=clock+ms;for(;;){timers.sort((a,b)=>a.time-b.time);if(!timers.length||timers[0].time>until)break;const timer=timers.shift();clock=timer.time;timer.fn();}clock=until;};
  return {classes,content,frames,advance,leaveBoot(){classes.delete('booting');observe();}};
}
const standard=fixture();
standard.advance(4000);assert.equal(standard.classes.has('binding-ready'),false);
standard.leaveBoot();assert.equal(standard.classes.has('slash-scene-dark'),true);
// Allow decoding and the readiness race to resolve before advancing the clock.
for(let n=0;n<10;n++)await Promise.resolve();
standard.advance(750);assert.equal(standard.classes.has('slash-playing'),true);
assert.equal(standard.content.inert,true);
const originalTailStart=grayActionDurations.slice(0,20).reduce((a,b)=>a+b,0);
standard.advance(originalTailStart);assert.equal(standard.frames[20].classList.contains('is-active'),true);
assert.equal(standard.frames.filter(frame=>frame.classList.contains('is-active')).length,1);
assert.equal(standard.classes.has('slash-impact'),false);
const continuationStart=grayActionDurations.slice(0,21).reduce((a,b)=>a+b,0);
standard.advance(continuationStart-originalTailStart+100);
assert.equal(standard.frames[22].classList.contains('is-active'),true);
assert.equal(standard.classes.has('slash-impact'),true);
standard.advance(grayActionDurations.reduce((a,b)=>a+b,0)+250-continuationStart-100);assert.equal(standard.classes.has('binding-ready'),true);assert.equal(standard.content.inert,true);
assert.equal(standard.frames.at(-1).classList.contains('is-active'),true);
standard.advance(680);assert.equal(standard.content.inert,false);assert.equal(standard.classes.has('binding-interactive'),true);
const reduced=fixture(true);reduced.leaveBoot();reduced.advance(0);
assert.equal(reduced.content.inert,false);assert.equal(reduced.classes.has('slash-playing'),false);
const task=fixture(false,true);task.leaveBoot();task.advance(0);
assert.equal(task.content.inert,false);assert.equal(task.classes.has('slash-playing'),false);
assert.equal(task.frames.at(-1).classList.contains('is-active'),true);
console.log('PASS: dark scene switches before Gray action; ordered full-character frames play once; binding unlocks after reveal; reduced motion skips action');
