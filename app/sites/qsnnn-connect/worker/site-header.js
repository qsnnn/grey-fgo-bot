import { greyMarkMarkup } from './slash-composition.js';

export const siteHeaderStyles = String.raw`
.site-nav{position:fixed;inset:0 0 auto;height:92px;z-index:20;display:flex;align-items:center;gap:32px;padding:0 5.5vw;background:#070b1266;backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border-bottom:1px solid #ffffff24;color:#f5f0e8;opacity:1;transition:opacity .4s}.site-nav a{color:inherit;text-decoration:none}.site-nav .brand-link{margin-right:auto;display:block;min-width:155px}.site-nav .grey-mark{position:static;opacity:1}.site-nav .grey-word{font-size:58px}.nav-links{display:flex;align-items:center;gap:32px;height:100%}.nav-links>a,.admin-entry{display:flex;align-items:center;gap:8px;padding:12px 0;font:400 .95rem/1.5 'Segoe UI','Microsoft YaHei',sans-serif;white-space:nowrap;position:relative}.nav-links>a[aria-current=page]:after{content:'';position:absolute;bottom:2px;left:0;right:0;height:1px;background:#f5e6d2}.nav-links>a:hover,.admin-entry:hover{color:white;text-shadow:0 0 14px #fff8}.nav-soon{font-size:.65rem;color:#d3c5b2;border:1px solid #ffffff30;border-radius:4px;padding:2px 5px}.admin-entry{border-left:1px solid #ffffff30;padding-left:28px;color:#d3d8e2!important}.site-nav a:focus-visible{outline:2px solid #f5e6d2;outline-offset:6px;border-radius:3px}.booting .site-nav,.slash-pending .site-nav{opacity:0;visibility:hidden;pointer-events:none}
.card{top:120px;max-height:calc(100svh - 335px)}
@media(max-width:1050px) and (min-width:761px){.site-nav{padding:0 4vw}.card{top:112px;max-height:calc(100svh - 325px)}}
@media(max-width:760px){.site-nav{height:76px;padding:0 18px;gap:14px}.site-nav .brand-link{min-width:86px}.site-nav .grey-word{font-size:34px}.nav-links{gap:18px}.nav-links>a,.admin-entry{font-size:.78rem}.nav-soon{display:none}.admin-entry{padding-left:12px}.card{top:98px;max-height:calc(100svh - 252px)}}
@media(max-width:360px){.site-nav{padding:0 12px;gap:10px}.nav-links{gap:12px}.site-nav .brand-link{min-width:72px}.site-nav .grey-word{font-size:30px}.admin-entry{padding-left:9px}}
@media(prefers-reduced-motion:reduce){.site-nav{transition:none}}
.task-entry .binding-ready .card,.task-entry .binding-ready .steps span,.task-entry .binding-ready .fire-letter{animation:none!important;opacity:1;clip-path:none;filter:none}.task-entry .letter-flame,.task-entry .burn-front,.task-entry .slash-flash{display:none!important}.task-entry .boot-leaving,.task-entry .site-nav{transition:none}
`;

export function siteHeaderMarkup(active='connect') {
  return `<header class="site-nav"><a class="brand-link" href="/connect" aria-label="Grey · 账号绑定">${greyMarkMarkup}</a><nav class="nav-links" aria-label="主导航"><a href="/connect"${active==='connect'?' aria-current="page"':''}>账号绑定</a><a href="/friends">好友档案</a><a href="/strength/">强度分析</a></nav></header>`;
}
