import test from 'node:test';
import assert from 'node:assert/strict';
import {mergeSnapshot,StateEventDecoder} from './admin-ui/admin-sync.mjs';

test('poll discovers a new group without granting permissions',()=>{
  const previous={groups:[{id:'a',enabled:true,revision:1}]};
  const incoming={groups:[...previous.groups,{id:'b',enabled:false,revision:0}]};
  const merged=mergeSnapshot(previous,incoming,'a',false);
  assert.equal(merged.groups.length,2);
  assert.equal(merged.groups[1].enabled,false);
});
test('new groups appear while an unsaved selection keeps its original revision',()=>{
  const editing={id:'a',label:'original',enabled:true,revision:1};
  const incoming={groups:[{...editing,enabled:false,revision:2},{id:'b',enabled:false,revision:0}]};
  const merged=mergeSnapshot({groups:[editing]},incoming,'a',true);
  assert.equal(merged.groups.length,2);
  assert.equal(merged.groups[0],editing);
  assert.equal(incoming.groups[0].revision,2);
});
test('clean selection receives updates from another administrator',()=>{
  const incoming={groups:[{id:'a',enabled:false,revision:2}]};
  assert.equal(mergeSnapshot({groups:[{id:'a',enabled:true,revision:1}]},incoming,'a',false),incoming);
});
test('state stream parses fragmented UTF-8 and ignores heartbeat frames',()=>{
  const decoder=new StateEventDecoder(),bytes=new TextEncoder().encode(': keepalive\n\nevent: state\ndata: {"label":"新群"}\n\nevent: state\ndata: {"groups":[]}\n\n');
  const result=[];
  for(let i=0;i<bytes.length;i++)result.push(...decoder.push(bytes.slice(i,i+1)));
  assert.deepEqual(result,[{label:'新群'},{groups:[]}]);
});
