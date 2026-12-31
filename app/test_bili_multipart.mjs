import assert from 'node:assert/strict';
import {sendBiliParts} from './bili-card.mjs';
import {deliverBiliPost} from './bili-delivery.mjs';
const states={}, calls=[];
let fail=true;
const base={name:'123.json',targets:['group'],originalGroup:'group',legacyDelivered:new Set(),states,now:100,
 allowed:()=>true,save:async()=>{},send:async(group,start,checkpoint)=>sendBiliParts({parts:['body','poster']},start,async part=>{
   calls.push(part);if(part==='poster'&&fail)throw Error('QQ OpenAPI HTTP 400');
 },checkpoint)};
assert.equal(await deliverBiliPost(base),false);
assert.equal(states['group:123.json'].sent_parts,1);
fail=false;
assert.equal(await deliverBiliPost({...base,now:3701}),true);
assert.deepEqual(calls,['body','poster','poster']);
const uncertain={},attempts=[];
const scenario={...base,states:uncertain,send:async(g,start,checkpoint)=>sendBiliParts({parts:['body','poster']},start,async part=>{
 attempts.push(part);if(part==='poster')throw Error('timeout');
},checkpoint)};
await deliverBiliPost(scenario);await deliverBiliPost({...scenario,now:5000});
assert.deepEqual(attempts,['body','poster']);
assert.equal(uncertain['group:123.json'].status,'uncertain');
console.log('PASS: multipart ordered delivery, acknowledged body not repeated, uncertain poster not duplicated');
