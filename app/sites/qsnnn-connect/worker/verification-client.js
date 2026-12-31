// Keep widget lifecycle and challenge identity separate from page polling.
export function createVerificationController(options) {
  const {getChallenge, loadSdk, submit, onStatus, onError}=options;
  const later=options.setTimeout||setTimeout, cancel=options.clearTimeout||clearTimeout;
  const now=options.now||(()=>Date.now()/1000);
  let generation=0,widget=null,ready=false,pending=null,timer=null,cancelPending=null,submittedId='',phase='idle';
  const messages={loading:'正在加载官方验证组件…',ready:'请在弹出的官方窗口完成验证。',closed:'验证窗口已关闭，可再次点击打开。',submitting:'验证通过，正在提交验证结果…',submitted:'验证结果已提交，正在继续登录…',idle:''};
  const status=value=>{phase=value;onStatus(value,messages[value]||'');};
  function valid(challenge){return challenge&&challenge.id&&challenge.parameters?.gt&&challenge.parameters?.challenge&&challenge.expires>now();}
  function reset(){generation++;cancel(timer);timer=null;cancelPending?.();cancelPending=null;try{widget?.destroy?.();}catch(_){}widget=null;ready=false;pending=null;submittedId='';phase='idle';}
  async function open(){
    if(pending)return pending;
    const challenge=getChallenge();
    if(!valid(challenge)){onError('验证已过期，请在 QQ 重新发起本次操作。');return;}
    if(submittedId===challenge.id)return;
    if(widget&&ready){widget.verify();return;}
    const stamp=++generation;
    const current=()=>stamp===generation&&getChallenge()?.id===challenge.id&&valid(challenge);
    status('loading');
    pending=(async()=>{
      try{
        const initialize=await loadSdk();
        if(!current())return;
        await new Promise((resolve,reject)=>{
          cancelPending=resolve;
          timer=later(()=>reject(Error('官方验证组件准备超时，请点击重试。')),20000);
          initialize({...challenge.parameters,offline:false,new_captcha:true,product:'bind',https:true,timeout:15000},instance=>{
            try{
            if(!current()){instance.destroy?.();resolve();return;}
            widget=instance;
            // Register success/error BEFORE onReady: a ready widget may verify synchronously.
            instance.onSuccess(async()=>{
              if(!current()||submittedId===challenge.id)return;
              const proof=instance.getValidate();
              if(!proof||!['geetest_challenge','geetest_validate','geetest_seccode'].every(key=>typeof proof[key]==='string'&&proof[key])){
                onError('未收到有效的官方验证结果，请重试。');return;
              }
              submittedId=challenge.id;status('submitting');
              try{
                await submit({id:challenge.id,result:{challenge:proof.geetest_challenge,validate:proof.geetest_validate,seccode:proof.geetest_seccode}});
                if(stamp===generation)status('submitted');
              }catch(error){if(stamp===generation){reset();status('idle');onError(error.message||'验证结果提交失败，请重试。');}}
            });
            instance.onError(event=>{
              if(stamp!==generation)return;
              const code=String(event?.error_code||'').replace(/[^a-zA-Z0-9_-]/g,'').slice(0,32);
              reject(Error('官方验证加载失败'+(code?'（'+code+'）':'')+'，请点击重试。'));
              reset();status('idle');onError('官方验证加载失败'+(code?'（'+code+'）':'')+'，请点击重试。');
            });
            instance.onClose?.(()=>{if(current()&&submittedId!==challenge.id)status('closed');});
            instance.onReady(()=>{if(!current()){resolve();return;}cancel(timer);timer=null;cancelPending=null;ready=true;status('ready');resolve();});
            }catch(error){reject(error);}
          });
        });
        if(current()&&ready&&submittedId!==challenge.id)widget.verify();
      }catch(error){if(stamp===generation){reset();status('idle');onError(error.message||'官方验证暂不可用，请重试。');}}
      finally{if(stamp===generation)pending=null;}
    })();
    return pending;
  }
  return {open,reset,message:()=>messages[phase]||'',isSubmitted:id=>Boolean(id&&submittedId===id)};
}

export const verificationScript = String.raw`
${createVerificationController.toString()}
let geetestPromise=null;
function loadGeetest(){
  if(typeof window.initGeetest==='function')return Promise.resolve(window.initGeetest);
  if(!geetestPromise)geetestPromise=new Promise((resolve,reject)=>{
    const script=document.createElement('script');let timer;
    const fail=()=>{clearTimeout(timer);script.remove();geetestPromise=null;reject(Error('官方验证脚本加载失败或超时，请检查网络后点击重试。'));};
    script.src='https://static.geetest.com/static/js/gt.0.5.0.js';
    script.onload=()=>{clearTimeout(timer);if(typeof window.initGeetest!=='function')fail();else resolve(window.initGeetest);};
    script.onerror=fail;timer=setTimeout(fail,12000);document.head.append(script);
  });
  return geetestPromise;
}
const verificationController=createVerificationController({
  getChallenge:()=>state?.challenge,
  loadSdk:loadGeetest,
  submit:value=>api('verify',value),
  onStatus:(phase,message)=>{
    $('progress-message').textContent=message;
    $('verify-button').disabled=['loading','submitting'].includes(phase);
    $('verify-button').textContent=phase==='loading'?'正在准备验证…':phase==='submitting'?'正在提交验证…':'完成官方验证';
    if(phase==='submitted'){$('verify-button').hidden=true;if(!polling)poll();}
  },
  onError:message=>{error(message);$('verify-button').disabled=false;$('verify-button').textContent='重试官方验证';}
});
$('verify-button').onclick=()=>{error('');return verificationController.open();};
// Fetch the official SDK while the user reads the page; never run verification here.
if(code)loadGeetest().catch(()=>{});
`;
