import assert from 'node:assert/strict';
import {deliverBiliPost} from './bili-delivery.mjs';
const name='123.json',A='a'.repeat(32),B='b'.repeat(32);
const states={},sent=[];let writes=0;
const base={name,targets:[A,B],originalGroup:A,legacyDelivered:new Set([name]),states,now:100,allowed:()=>true,send:async g=>sent.push(g),save:async()=>writes++};
assert.equal(await deliverBiliPost(base),true);assert.deepEqual(sent,[B]);assert.equal(states[A+':'+name].status,'sent');assert.equal(states[B+':'+name].status,'sent');
await deliverBiliPost(base);assert.deepEqual(sent,[B]);
const isolated={},calls=[];
const scenario={...base,legacyDelivered:new Set(),states:isolated,send:async g=>{calls.push(g);if(g===A)throw Error('QQ OpenAPI HTTP 400，QQ 错误码 40034105');}};
assert.equal(await deliverBiliPost(scenario),false);assert.deepEqual(calls,[A,B]);assert.equal(isolated[B+':'+name].status,'sent');
await deliverBiliPost({...scenario,now:101});assert.deepEqual(calls,[A,B]);
assert.equal(await deliverBiliPost({...scenario,now:3701,send:async g=>calls.push(g)}),true);assert.deepEqual(calls,[A,B,A]);
const uncertain={};let attempts=0;
const unknown={...base,targets:[B],legacyDelivered:new Set(),states:uncertain,send:async()=>{attempts++;throw Error('TimeoutError');}};
await deliverBiliPost(unknown);await deliverBiliPost({...unknown,now:5000});assert.equal(attempts,1);assert.equal(uncertain[B+':'+name].status,'uncertain');
let disabledCalls=0;assert.equal(await deliverBiliPost({...base,states:{},legacyDelivered:new Set(),allowed:()=>false,send:async()=>disabledCalls++}),false);assert.equal(disabledCalls,0);
assert.ok(writes);console.log('PASS: group-specific receipts, new subscriber backfill, failure isolation, bounded rejection retry, ambiguous-send suppression, disabled group gate');

// Both group requests must enter before either completes; durable writes remain serial.
let release;const gate=new Promise(r=>release=r),entered=[];let concurrentWrites=0,maxWrites=0;
const parallel=deliverBiliPost({...base,legacyDelivered:new Set(),states:{},
  send:async g=>{entered.push(g);if(entered.length===2)release();await gate;},
  save:async()=>{concurrentWrites++;maxWrites=Math.max(maxWrites,concurrentWrites);await new Promise(r=>setTimeout(r,2));concurrentWrites--;}});
await Promise.race([parallel,new Promise((_,reject)=>{const timer=setTimeout(()=>reject(Error('Group requests were not concurrent')),1000);timer.unref();})]);
assert.deepEqual(entered,[A,B]);assert.equal(maxWrites,1);console.log('PASS: simultaneous group requests in one process; receipt writes serialized');
