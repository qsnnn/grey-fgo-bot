import { lookbackFrames } from './lookback-art.js';
import { addLoadingStyles, addLoadingMarkup } from './add-loading.js';

export const loadingStyles = String.raw`
.boot-loader{position:fixed;inset:0;z-index:100;overflow:hidden;background:#050b13}.boot-scene{position:absolute;inset:0;overflow:hidden}.boot-scene img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:42% center;opacity:0;transition:opacity .26s linear}.boot-scene img.is-shown{opacity:1}.boot-panel{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(72vw,460px)}.boot-bar{height:4px;width:100%;background:#ffffff36;border:1px solid #ffffff50;overflow:hidden;box-shadow:0 1px 16px #0b284044}.boot-bar span{display:block;width:0%;height:100%;background:#e5fbff;box-shadow:0 0 14px #d4ffff;transition:width .35s ease}.boot-sr-only{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;border:0}.boot-leaving{opacity:0;transition:opacity .65s ease;pointer-events:none}.booting{overflow:hidden}.booting #site-content{visibility:hidden}
@media(max-width:600px){.boot-panel{width:76vw}}
@media(prefers-reduced-motion:reduce){.boot-scene img,.boot-bar span,.boot-leaving{transition:none!important}}
/* The existing character scene IS the loader; no preliminary screen. */
${addLoadingStyles}
.boot-add{opacity:1}.boot-add img{animation-play-state:running}.task-entry .boot-loader{display:none!important}.task-entry .gray-action-scene img.is-active{opacity:0}.task-entry .gray-action-scene img:last-child{opacity:1}

`;

export const loadingMarkup = `<section id="boot-loader" class="boot-loader" aria-label="页面加载状态"><div class="boot-scene" aria-hidden="true">${lookbackFrames.map((src,index)=>`<img id="boot-frame-${index}" src="${src}" class="${index===0?'is-shown':''}" alt="" decoding="async">`).join('')}</div><div class="boot-panel"><div id="boot-progress" class="boot-bar" role="progressbar" aria-label="页面与开场动画准备进度" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span id="boot-fill"></span></div>${addLoadingMarkup}</div><p id="boot-state" class="boot-sr-only" role="status" aria-live="polite">正在准备画面…</p></section>`;

export const loadingScript = String.raw`
const bootLoader=document.getElementById('boot-loader'),bootContent=document.getElementById('site-content');
const bootTaskEntry=document.documentElement.classList.contains('task-entry');
const bootReduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const bootImages=Array.from(document.querySelectorAll('.boot-scene img'));
let bootFinished=false,bootAppReady=false,bootAnimationDone=false,bootFrame=0,bootCloseTimer,bootSafetyTimer;
const bootFrameTimers=[];
bootLoader.hidden=false;document.body.classList.add('booting');bootContent.inert=true;bootContent.setAttribute('aria-hidden','true');
function updateBootProgress(){const progress=Math.round(bootFrame/8*90+(bootAppReady&&bootAnimationDone?10:0));document.querySelector('.boot-panel').style.setProperty('--add-progress',progress+'%');document.getElementById('boot-fill').style.width=progress+'%';document.getElementById('boot-progress').setAttribute('aria-valuenow',String(progress));}
function finishBoot(){if(bootFinished)return;bootFinished=true;clearTimeout(bootCloseTimer);clearTimeout(bootSafetyTimer);bootFrameTimers.forEach(clearTimeout);document.body.classList.remove('booting');bootContent.inert=false;bootContent.removeAttribute('aria-hidden');bootLoader.classList.add('boot-leaving');if(bootLoader.contains(document.activeElement))document.activeElement.blur();setTimeout(()=>{bootLoader.hidden=true;},bootReduced||bootTaskEntry?0:650);}
function maybeFinishBoot(){if(!bootFinished&&bootAppReady&&bootAnimationDone){bootCloseTimer=setTimeout(finishBoot,bootReduced||bootTaskEntry?0:400);}}
async function bootReady(){if(bootAppReady)return;bootAppReady=true;updateBootProgress();if(bootAnimationDone)document.getElementById('boot-state').textContent='连接就绪';maybeFinishBoot();}
if(bootTaskEntry){bootAnimationDone=true;finishBoot();}else{
bootImages[0].classList.add('is-shown');
const bootResources=bootReduced?[bootImages[8]]:[bootImages[0],document.getElementById('boot-add-image')];
// Warm remaining frames without putting a loading page in front of the scene.
Promise.all([...bootImages.slice(1),...document.querySelectorAll('.gray-action-scene img')].map(image=>Promise.resolve().then(()=>image.decode?image.decode():undefined).catch(()=>{})));
const bootArtReady=Promise.all(bootResources.map(image=>Promise.resolve().then(()=>image.decode?image.decode():undefined).catch(()=>{}))).then(()=>{
 if(bootFinished)return;
 bootLoader.classList.add('boot-art-ready');
 document.getElementById('boot-state').textContent='正在前往迦勒底…';
 if(bootReduced){bootFrame=8;bootImages[8].classList.add('is-shown');bootAnimationDone=true;updateBootProgress();maybeFinishBoot();return;}
 bootImages[0].classList.add('is-shown');updateBootProgress();
 const timings=[0,420,650,900,1170,1430,1700,1980,2260];
 for(let index=1;index<9;index++)bootFrameTimers.push(setTimeout(()=>{if(bootFinished)return;bootFrame=index;bootImages[index].classList.add('is-shown');updateBootProgress();},timings[index]));
 bootFrameTimers.push(setTimeout(()=>{bootAnimationDone=true;updateBootProgress();document.getElementById('boot-state').textContent=bootAppReady?'连接就绪':'正在获取绑定状态…';maybeFinishBoot();},2960));
});
}
// A failed image or stalled request must never leave the binding page inaccessible.
if(!bootFinished)bootSafetyTimer=setTimeout(finishBoot,12000);
`;
