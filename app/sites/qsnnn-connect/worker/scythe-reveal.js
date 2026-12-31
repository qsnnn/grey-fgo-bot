import { grayActionFrames, grayActionDurations, grayActionImpactTime } from './gray-action-art.js';
import { compositionStyles, cutPath } from './slash-composition.js';

export const scytheStyles = String.raw`
.scythe-effect{position:fixed;inset:0;z-index:8;pointer-events:none;overflow:hidden;background:#06080c}.gray-action-scene{position:absolute;inset:0}.gray-action-scene img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 40%;opacity:0}.gray-action-scene img.is-active{opacity:1}.gray-scene-dimmer{position:absolute;inset:0;background:#02040935;transition:background .6s ease}.slash-scene-dark .gray-scene-dimmer{background:#02040999}.slash-playing .gray-scene-dimmer{background:#02040925}.binding-ready .gray-scene-dimmer{background:linear-gradient(90deg,#03060c55,#03060c30 40%,#03060c65)}
.slash-trail{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.slash-trail path{fill:none;stroke:#f3f7ff;stroke-linecap:round;stroke-dasharray:1;stroke-dashoffset:1;opacity:0}.slash-trail .scar-glow{stroke-width:13;filter:blur(9px)}.slash-trail .scar-core{stroke-width:1.6}.slash-trail .scar-edge{stroke-width:.6;stroke:#ccdced;transform:translate(0,7px)}.slash-flash{position:absolute;inset:0;background:#f1f5ff;opacity:0}.slash-impact .scar-glow{animation:scar-draw .5s ease-out both}.slash-impact .scar-core{animation:scar-draw .5s .025s ease-out both}.slash-impact .scar-edge{animation:scar-draw .5s .07s ease-out both}.slash-impact .slash-flash{animation:slash-hit .35s ease-out both}.binding-ready .slash-trail path{stroke-dashoffset:0;opacity:.4}.binding-ready .scar-glow{opacity:.18}.binding-ready .scythe-effect{z-index:0}
.slash-pending .card,.slash-pending .steps,.slash-pending footer{opacity:0;pointer-events:none}.binding-ready .card{opacity:1;pointer-events:auto;animation:glass-reveal .45s .22s ease-out both}.binding-ready .steps{opacity:1;pointer-events:none}.binding-ready .steps span{animation:step-from-cut .4s ease-out both}.binding-ready .steps span:nth-child(2){animation-delay:.12s}.binding-ready .steps span:nth-child(3){animation-delay:.24s}
@keyframes scar-draw{0%{stroke-dashoffset:1;opacity:0}10%{opacity:1}75%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:.4}}@keyframes slash-hit{0%,100%{opacity:0}22%{opacity:.13}}@keyframes glass-reveal{from{opacity:0;transform:translateY(-10px);filter:blur(4px)}to{opacity:1;transform:translateY(0);filter:blur(0)}}@keyframes step-from-cut{from{opacity:0;transform:translate(-18px,-8px) rotate(var(--step-angle,0deg))}to{opacity:1;transform:translate(0,0) rotate(var(--step-angle,0deg))}}
@media(max-width:760px){.gray-action-scene img{object-position:57% center}.slash-trail .scar-core{stroke-width:2.2}}
@media(prefers-reduced-motion:reduce){.slash-flash{display:none}.gray-scene-dimmer{transition:none}.binding-ready .card,.binding-ready .steps span{animation:none!important;transform:none!important;filter:none!important}}
${compositionStyles}
`;

export const scytheMarkup = `<div class="scythe-effect" aria-hidden="true"><div class="gray-action-scene">${grayActionFrames.map((src,index)=>`<img id="gray-action-${index}" class="${index===0?'is-active':''}" src="${src}" alt="" decoding="async">`).join('')}</div><div class="gray-scene-dimmer"></div><svg class="slash-trail" viewBox="0 0 1280 800" preserveAspectRatio="none"><path class="blade-pass" pathLength="1" d="${cutPath}"/><path class="scar-glow" pathLength="1" d="${cutPath}"/><path class="scar-core" pathLength="1" d="${cutPath}"/><path class="scar-edge" pathLength="1" d="${cutPath}"/></svg><div class="slash-flash"></div></div>`;

export const scytheScript = String.raw`
document.body.classList.add('slash-pending');
const revealContent=document.getElementById('site-content');
const revealTaskEntry=document.documentElement?.classList.contains('task-entry')===true;
const revealReduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const actionFrames=Array.from(document.querySelectorAll('.gray-action-scene img'));
const actionDurations=${JSON.stringify(grayActionDurations)};
let revealStarted=false,revealFinished=false,revealObserver,actionIndex=0;
const revealTimers=[];
const actionReady=revealTaskEntry?Promise.resolve():Promise.all(actionFrames.map(frame=>Promise.resolve().then(()=>frame.decode?frame.decode():undefined).catch(()=>{})));
function setActionFrame(index){actionFrames[actionIndex]?.classList.remove('is-active');actionIndex=index;actionFrames[index]?.classList.add('is-active');}
function unlockBinding(){revealContent.inert=false;revealContent.removeAttribute('aria-hidden');document.body.classList.add('binding-interactive');}
function finishScytheReveal(){if(revealFinished)return;revealFinished=true;setActionFrame(actionFrames.length-1);document.body.classList.add('binding-ready');document.body.classList.remove('slash-pending','slash-playing','slash-impact','slash-scene-dark');revealTimers.push(setTimeout(unlockBinding,revealReduced||revealTaskEntry?0:680));}
function playGrayAction(){if(revealFinished)return;document.body.classList.remove('slash-scene-dark');document.body.classList.add('slash-playing');let elapsed=0;for(let index=0;index<actionFrames.length;index++){revealTimers.push(setTimeout(()=>{if(!revealFinished)setActionFrame(index);},elapsed));elapsed+=actionDurations[index]||80;}revealTimers.push(setTimeout(()=>{if(!revealFinished)document.body.classList.add('slash-impact');},${grayActionImpactTime}));revealTimers.push(setTimeout(finishScytheReveal,elapsed+250));}
function startScytheReveal(){if(revealStarted)return;revealStarted=true;revealObserver?.disconnect();revealContent.inert=true;revealContent.setAttribute('aria-hidden','true');if(revealReduced||revealTaskEntry){finishScytheReveal();return;}document.body.classList.add('slash-scene-dark');Promise.race([actionReady,new Promise(resolve=>setTimeout(resolve,1200))]).then(()=>{revealTimers.push(setTimeout(playGrayAction,750));});revealTimers.push(setTimeout(()=>{finishScytheReveal();unlockBinding();},Math.max(5000,actionDurations.reduce((a,b)=>a+b,0)+4000)));}
revealObserver=new MutationObserver(()=>{if(!document.body.classList.contains('booting'))startScytheReveal();});
revealObserver.observe(document.body,{attributes:true,attributeFilter:['class']});
if(!document.body.classList.contains('booting'))startScytheReveal();
`;
