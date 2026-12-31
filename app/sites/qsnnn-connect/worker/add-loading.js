import { addArt } from './add-art.js';

export const addLoadingStyles = String.raw`
.boot-panel{--add-progress:0%}.boot-add{position:absolute;left:var(--add-progress);bottom:3px;width:52px;height:60px;transform:translateX(-50%);transition:left .35s ease;pointer-events:none;opacity:0}.boot-art-ready .boot-add{opacity:1}.boot-add img{display:block;width:100%;height:100%;object-fit:contain;transform-origin:50% 100%;filter:drop-shadow(0 3px 3px #07192e55);animation:add-hop .48s ease-in-out infinite;animation-play-state:paused}.boot-art-ready .boot-add img{animation-play-state:running}
.boot-add-mirror{width:100%;height:100%;transform:scaleX(-1)}
@keyframes add-hop{0%,100%{transform:translateY(0) rotate(-6deg) scale(1.04,.96)}45%{transform:translateY(-17px) rotate(11deg) scale(.98,1.02)}75%{transform:translateY(-7px) rotate(1deg) scale(1,1)}}
@media(max-width:600px){.boot-add{width:44px;height:51px}}
@media(prefers-reduced-motion:reduce){.boot-add{transition:none!important}.boot-add img{animation:none!important}}
`;

export const addLoadingMarkup = `<div class="boot-add" aria-hidden="true"><div class="boot-add-mirror"><img id="boot-add-image" src="${addArt}" alt="" decoding="async"></div></div>`;
