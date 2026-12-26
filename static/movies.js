import {outURL, handoff, releaseSetup, approvedText} from './handoff.js'
import { $, $$, S, data, proj, shop, modeName, allModes, actions, pages, changes, inputs, e, icon, btn, ib, link, go, pill, head, section, empty, notice, opts, field, sel, formFields, foot, submit, pad, dur, mb, shortDate, weekday, after, img, clipImg, asset, visuals, planOf, renderOf, planned, active, sleep, uploader, fd, api, toast, modal, close, copy, confirmLeave, fetchState, draw, sync, urlFor, navigate, perform } from './ui.js';

const exp=(id,k,dl=false)=>outURL(renderOf(id),k,dl);
const download=(id,k,label,ic,cls)=>renderOf(id)?.handoff?.allowed?link(exp(id,k,true),label,ic,cls):'';
function tile(r){
 const published=r.status==='published';
 return `<article class="movieCard tile"><button data-act="openMovie" data-val="${r.id}" class="movieArt" aria-label="查看成片 ${e(r.title)}">
   ${r.stale?'':img(exp(r.id,'cover'),r.title)}<span>${icon(r.stale?'lock-keyhole':'circle-play',31)}</span><small>${r.stale?'资料已变':dur(r.duration)}</small>
   </button>
   <div class="movieMeta"><button data-act="openMovie" data-val="${r.id}" title="${e(r.title)}">${e(r.title)}</button>
   <div class="row space"><small>${shortDate(r.created)} · ${r.width}p</small>${pill(r.stale?'待复核':published?'已登记':r.handoff?.demo?'练习':!r.handoff?.allowed?'待核准':'待发布',published?'green':'')}</div>
   <div class="row space">${download(r.id,'movie','MP4','download','small')+btn('openMovie','查看详情','arrow-right','small textbtn tail',r.id)}</div></div></article>`;
}
pages.movies=()=>{
 const d=data(),f=S.filter||'';
 const list=d.renders.filter(r=>!f||(f==='verify'?r.stale||(!r.handoff?.allowed&&r.status!=='published'):f==='ready'?r.handoff?.allowed&&!r.handoff?.demo&&r.status==='ready':r.status===f));
 return head('成片库',proj().name+' · '+modeName()+' 的本地成片和发布包。每次出片都会保留独立版本。',go('schedule','从计划出片','clapperboard','primary'))+
 (d.renders.length?`<div class="toolbar"><div class="filters">${[['','全部'],['verify','待核准'],['ready','待发布'],['published','已登记']].map(([k,t])=>btn('filter',t,'','filter '+(k===f?'current':''),k)).join('')}</div><small>${list.length} 条成片</small></div>`:'')+
 (list.length?`<div class="movieGrid">${list.map(tile).join('')}</div>`:`<section class="surface">${empty('film',f?'暂时没有这类成片':'这里会保存每一次导出','先审阅分镜，生成后可以播放和打包下载。',f?btn('filter','查看全部','rotate-ccw'):go('schedule','查看排期','calendar-days','soft'))}</section>`);
};
pages.movie=()=>{
 const d=data(),r=renderOf(S.id);if(!r)return empty('film','没有找到这个版本','成片可能已经删除，或不在当前渠道。',go('movies','回到成片库','arrow-left'));
 releaseSetup(r,async()=>{await sync();toast("已保存本版核对记录")});
 const p=r.plan,id=r.id,sample=proj().sample,pub=r.status==='published';
 if(r.stale)return head('这版需要复核',r.title,go('movies','成片库','arrow-left',''))+notice(r.handoff.stale+' 已停止该版的交接。','warn')+`<section class="surface"><h2>${e(r.title)}</h2><p class="text">本机版本 · ${e(r.id)}</p><p class="hint">如果商品或授权变了，请从资料页核对。保留原稿记录，重新做一版。</p><div class="row wrap">${go('profile','查看商品档案','shirt')+go('schedule','查看计划','calendar-days')}</div></section>`;
 return `<div class="movieHeader"><div class="row wrap">${go('movies','成片库','arrow-left','textbtn muted')+pill(sample?'流程示例':(pub?'已登记':r.handoff?.allowed?'待发布':'待核准'),'green')}</div>
    <div class="row wrap">${btn('clone','另存分镜重剪','copy-plus','',id)}${download(id,'package','下载发布包','download','primary')}</div>
  </div><div class="movieLayout">
    <div class="watchBox"><video id="viewer" poster="${exp(id,'cover')}" src="${exp(id,'movie')}" controls controlslist="nodownload" playsinline preload="metadata"></video>
    <div class="row space"><span>${r.width} × ${r.height} · ${dur(r.duration)} · ${mb(r.bytes)}</span>${download(id,'movie','MP4','download','small glass')}</div></div>
    <div class="movieDetail">
    ${handoff(r)}
    <section class="surface posted"><div class="row space wrap"><h2>发布文案</h2>${!r.handoff?.allowed?'':btn('caption','复制整段','copy','textbtn',id)}</div>
      <h1>${e(p.title)}</h1><p class="text">${e(p.caption)}</p><p class="hashtags">${e(p.tags)}</p><div class="hint"><b>搜索词参考</b>　${e(p.keywords)}</div>
      <hr><div class="row space wrap"><div class="row">${icon('calendar-clock',17)}计划 ${p.date}　${p.time}</div>
      ${sample||(!pub&&!r.handoff?.allowed)?'':btn('mark',pub?'撤销发布标记':'标记已发布',pub?'undo-2':'check-check','small soft',id)}</div>
      ${sample?notice('演示画面仅用于试剪。正式带货前请换成自有商品实拍和获授权素材。','warn'):notice(pub?'已手动记录发布。还可补充作品实际效果。':'请在平台官方端核对授权、口播、价格和 AI 标识后自行发布。工作台不会代发。')}
      ${pub?btn('newMetric','记录这条的表现','chart-column','wide primary',id):''}
    </section>
    <section class="surface"><h2>文件与分镜</h2><div class="row wrap files">${[['cover','封面 JPG','image'],['sub','字幕 SRT','captions'],['audio','混音 WAV','audio-lines'],['timeline','分镜 JSON','list-video'],['copy','文案 TXT','file-text']].map(([k,name,ic])=>download(id,k,name,ic,'small')).join('')}</div>
    <div class="hint">点击任意一句跳到对应时间。${e(d.voice[p.options.voice]||'本地 AI 旁白')} · ${e(d.music[p.options.music]||'导入配乐')}</div>
    <div class="cueList">${r.segments.map((c,i)=>`<button data-act="seek" data-val="${c.start_sec}"><strong>${pad(i+1)}</strong><small>${dur(Math.floor(c.start_sec))}</small><span>${e(c.text||c.source)}</span>${icon('play',13)}</button>`).join('')}</div>
    ${r.notes.map(n=>notice(n,'warn')).join('')}
    <div class="row space wrap"><small>${r.created.replace('T',' ')} 生成</small>${btn('removeMovie','移除此版本','trash-2','textbtn dangerText small',id)}</div></section>
   </div></div>`;
};
actions.openMovie=id=>navigate('movie/'+id);
actions.play=async id=>{
 await navigate('movie/'+id);
 const v=$('#viewer');if(v)await v.play().catch(()=>toast('请点击播放器开始预览。'));
};
actions.seek=async val=>{let v=$('#viewer');v.currentTime=Number(val);await v.play();if(window.innerWidth<780)v.scrollIntoView({block:'center'})};
actions.clone=async id=>{
 const p=await api('renders/'+id+'/clone',{});await sync(false);
 await navigate('edit/'+p.id);toast('已另存为新稿，原片保留');
};
actions.caption=async id=>{
 const r=renderOf(id),t=await approvedText(r)
 if(renderOf(id)?.handoff?.seal!==r.handoff.seal)throw Error('请在当前商品重新核对。')
 return copy(t);
};
actions.mark=async id=>{
 const r=renderOf(id);
 if(r.status==='published'){
   if(!confirm('仅撤销本地发布记录？不会改动任何平台内容。'))return;
   await api('renders/'+id+'/status',{status:'ready',version:r.mark_version||0});await sync();toast('已撤销本地标记');return;
 }
 modal('mark','记录已发布',`<form data-submit="markDone" data-version="${r.mark_version||0}" data-id="${id}">${field('platform_id','平台作品编号（选填）',r.platform_id||'','用于后续关联复盘数据',100,'text',r.platform_id?'readonly':'')}
 ${notice('只登记本机状态。补号沿用原复盘记录，不能改绑另一条平台作品。')}
 ${foot(btn('close','取消')+submit('已在官方平台发布','check'))}</form>`,'compactDialog',r.title);
};
actions.markDone=async form=>{
 await api('renders/'+form.dataset.id+'/status',{status:'published',version:Number(form.dataset.version),...formFields(form)});
 close();await sync();toast('已记录手工发布');
};
actions.removeMovie=async id=>{
 if(!confirm('从本地成片库移除本次导出的文件？脚本和导入素材将保留。'))return;
 await api('renders/'+id,{},'DELETE');await sync(false);await navigate('movies',S.pid,S.mode,true);toast('已移除该版本');
};

