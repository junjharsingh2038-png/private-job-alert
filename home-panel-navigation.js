(function(){
'use strict';
if(window.__PJAHomePanelsReady)return;window.__PJAHomePanelsReady=true;
let panel=null,frame=null,title=null,opening=false;
function closePanel(fromPop){
 if(!panel)return;
 panel.remove();panel=null;frame=null;title=null;document.body.style.overflow='';
 if(!fromPop&&location.hash==='#home-panel')history.back();
}
function openPanel(kind,url,label){
 if(panel)closePanel(true);
 panel=document.createElement('div');panel.className='pja-home-panel-overlay';panel.setAttribute('role','dialog');panel.setAttribute('aria-modal','true');panel.setAttribute('aria-label',label);
 panel.innerHTML='<section class="pja-home-panel-window"><header class="pja-home-panel-head"><button type="button" class="pja-home-panel-back">← Back</button><strong></strong><button type="button" class="pja-home-panel-close" aria-label="Close">×</button></header><iframe title=""></iframe></section>';
 frame=panel.querySelector('iframe');title=panel.querySelector('strong');title.textContent=label;frame.title=label;frame.src=url;
 panel.querySelector('.pja-home-panel-back').onclick=()=>closePanel(false);
 panel.querySelector('.pja-home-panel-close').onclick=()=>closePanel(false);
 panel.addEventListener('click',e=>{if(e.target===panel)closePanel(false)});
 document.body.appendChild(panel);document.body.style.overflow='hidden';
 if(location.hash!=='#home-panel')history.pushState({pjaHomePanel:kind},'',location.pathname+location.search+'#home-panel');
}
window.addEventListener('popstate',()=>{if(panel)closePanel(true)});
document.addEventListener('click',e=>{
 const a=e.target.closest('a[href]');if(!a||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
 let u;try{u=new URL(a.href,location.href)}catch(_){return}
 if(u.origin!==location.origin)return;
 const p=u.pathname.replace(/\/+$/,'/');
 let kind='',src='',label='';
 if(/\/(?:seeker|job-seeker)(?:\.html)?\/?$/i.test(p)||/unified-dashboard\.html$/i.test(p)){
  kind='seeker';src='/unified-dashboard.html?role=employee&section=viewprofile';label='Job Seeker Dashboard';
 }else if(/\/categories\/?$/i.test(p)){
  kind='categories';src='/categories/?panel=1';label='Job Categories';
 }else return;
 e.preventDefault();e.stopPropagation();openPanel(kind,src,label);
},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&panel)closePanel(false)});
const requested=new URLSearchParams(location.search).get('openPanel');if(requested==='categories'){history.replaceState(history.state,'',location.pathname+location.hash);openPanel('categories','/categories/?panel=1','Job Categories');}
const style=document.createElement('style');style.textContent=`
.pja-home-panel-overlay{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;padding:clamp(4px,1vw,14px);background:rgba(5,18,35,.68);backdrop-filter:blur(3px);box-sizing:border-box}
.pja-home-panel-window{display:flex;flex-direction:column;width:min(1500px,100%);height:min(98dvh,1200px);max-height:98dvh;min-height:0;background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 18px 70px #00152d55}
.pja-home-panel-head{display:flex;align-items:center;gap:14px;flex:0 0 auto;min-height:54px;padding:7px 12px;background:#f7faff;border-bottom:1px solid #dce6f1}
.pja-home-panel-head strong{flex:1;min-width:0;color:#153b65;font-size:15px}
.pja-home-panel-back,.pja-home-panel-close{min-height:38px;padding:7px 14px;border:1px solid #d5e0ec;border-radius:9px;background:#fff;color:#16385e;font-weight:800;cursor:pointer}
.pja-home-panel-close{font-size:23px;line-height:1;padding:4px 12px}
.pja-home-panel-window iframe{display:block;flex:1 1 auto;width:100%;height:100%;min-height:0;border:0;background:#f5f8fc}
@media(max-width:650px){.pja-home-panel-overlay{padding:0}.pja-home-panel-window{width:100%;height:100dvh;max-height:100dvh;border-radius:0}.pja-home-panel-head{min-height:48px;padding:5px 9px;gap:8px}.pja-home-panel-back{padding:7px 10px}.pja-home-panel-head strong{font-size:13px}}
`;document.head.appendChild(style);
})();