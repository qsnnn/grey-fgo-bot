import assert from 'node:assert/strict';
import vm from 'node:vm';
import {page} from './sites/qsnnn-connect/worker/page.js';
import {createVerificationController} from './sites/qsnnn-connect/worker/verification-client.js';

function fixture({immediate=false,autoPass=false,submitFailure=false}={}){
  let challenge={id:'challenge-one',expires:1180,parameters:{gt:'synthetic-gt',challenge:'synthetic-challenge'}},now=1000,loads=0,verifyCount=0;
  const widgets=[],submitted=[],statuses=[],errors=[],timers=new Map();let id=0;
  const controller=createVerificationController({getChallenge:()=>challenge,now:()=>now,
    setTimeout:fn=>{timers.set(++id,fn);return id;},clearTimeout:id=>timers.delete(id),
    loadSdk:async()=>{loads++;return (_options,callback)=>{
      const events={};const widget={events,destroyed:false,onSuccess(fn){events.success=fn;return this;},onError(fn){events.error=fn;return this;},onClose(fn){events.close=fn;return this;},onReady(fn){events.ready=fn;if(immediate)fn();return this;},verify(){verifyCount++;if(autoPass)events.success();},destroy(){this.destroyed=true;},getValidate(){return {geetest_challenge:'proof-challenge',geetest_validate:'proof-validate',geetest_seccode:'proof-seccode'};}};
      widgets.push(widget);callback(widget);
    };},
    submit:async value=>{submitted.push(value);if(submitFailure)throw Error('Synthetic relay failure');},
    onStatus:value=>statuses.push(value),onError:value=>errors.push(value)
  });
  return {controller,widgets,submitted,statuses,errors,loads:()=>loads,verifies:()=>verifyCount,expire:()=>now=1200,replace:()=>challenge={...challenge,id:'challenge-two'},timeout:()=>[...timers.values()].forEach(fn=>fn())};
}
const flush=async()=>{for(let n=0;n<8;n++)await Promise.resolve();};
const immediate=fixture({immediate:true,autoPass:true});
await Promise.all([immediate.controller.open(),immediate.controller.open()]);await flush();
assert.equal(immediate.loads(),1);assert.equal(immediate.verifies(),1);assert.equal(immediate.submitted.length,1);
assert.equal(immediate.statuses.at(-1),'submitted','An immediately ready widget must not lose its success callback');

const delayed=fixture();const opening=delayed.controller.open();delayed.controller.open();await flush();
assert.equal(delayed.loads(),1);assert.equal(delayed.verifies(),0);
delayed.widgets[0].events.ready();await opening;assert.equal(delayed.verifies(),1);
await Promise.all([delayed.widgets[0].events.success(),delayed.widgets[0].events.success()]);
assert.equal(delayed.submitted.length,1);assert.equal(delayed.submitted[0].id,'challenge-one');
assert.equal(delayed.controller.isSubmitted('challenge-one'),true);

const failed=fixture();const first=failed.controller.open();await flush();
failed.widgets[0].events.error({error_code:'error_111'});await first;
assert.match(failed.errors[0],/error_111/);assert.equal(failed.widgets[0].destroyed,true);
const retry=failed.controller.open();await flush();failed.widgets[1].events.ready();await retry;assert.equal(failed.verifies(),1);

const timed=fixture();const timedOpen=timed.controller.open();await flush();timed.timeout();await timedOpen;
assert.match(timed.errors[0],/超时/);assert.equal(timed.widgets[0].destroyed,true);

const expired=fixture();const expiredOpen=expired.controller.open();await flush();expired.expire();expired.widgets[0].events.ready();await expiredOpen;
assert.equal(expired.verifies(),0);await expired.controller.open();assert.match(expired.errors[0],/过期/);

const stale=fixture();const staleOpen=stale.controller.open();await flush();stale.replace();stale.controller.reset();await staleOpen;
assert.equal(stale.verifies(),0);assert.equal(stale.widgets[0].destroyed,true);

const rejected=fixture({immediate:true,autoPass:true,submitFailure:true});await rejected.controller.open();await flush();
assert.equal(rejected.controller.isSubmitted('challenge-one'),false);assert.match(rejected.errors[0],/Synthetic relay failure/);
console.log('PASS: ready-before-open, immediate success, double-click isolation, proof submitted once, timeout/error retry, expired and replaced challenge rejection');

// Exercise the actual page renderer: polling must not erase a widget failure.
const elements=new Map();
const element=id=>{
  if(!elements.has(id))elements.set(id,{hidden:false,disabled:false,textContent:'',classList:{toggle(){}},setAttribute(){},removeAttribute(){}});
  return elements.get(id);
};
const context=vm.createContext({renderAccounts(){},reauthOpened:false,requestedReauth:null,$:element,state:null,lastChallenge:'same',document:{body:{dataset:{}}},
  verificationController:{message:()=>'',isSubmitted:()=>false,reset(){}},
  error:message=>{element('error').textContent=message;element('error').hidden=!message;},section(){},Date});
const renderer=page.slice(page.indexOf('function show(value)'),page.indexOf('async function poll()'));
vm.runInContext(renderer,context);
element('error').textContent='官方验证加载失败（error_111），请点击重试。';
context.value={status:'verification',challenge:{id:'same',expires:Date.now()/1000+180}};
vm.runInContext('show(value)',context);
assert.match(element('error').textContent,/error_111/,'Polling must preserve the current challenge error');
context.value.challenge.id='replacement';vm.runInContext('show(value)',context);
assert.equal(element('error').hidden,true,'A new challenge clears the previous error');
context.value.challenge.expires=1;vm.runInContext('show(value)',context);
assert.equal(element('verify-button').hidden,true);
assert.equal(element('verify-button').disabled,true);
assert.match(element('progress-title').textContent,/过期/);
for(const script of page.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g))new vm.Script(script[1]);
console.log('PASS: page scripts compile, polling preserves verification errors, expired requests hide the action');
