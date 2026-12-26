import { $, $$, S, data, proj, shop, modeName, allModes, actions, pages, changes, inputs, e, icon, btn, ib, link, go, pill, head, section, empty, notice, opts, field, sel, formFields, foot, submit, pad, dur, mb, shortDate, weekday, after, img, clipImg, asset, visuals, planOf, renderOf, planned, active, sleep, uploader, fd, api, toast, modal, close, copy, confirmLeave, fetchState, draw, sync, urlFor, navigate, perform } from './ui.js';

import {productFolder} from './views.js';
import {stopPreview} from './craft.js';
import './movies.js';
import './review.js';
import './dual.js';

const railOff=()=>document.body.classList.remove('openRail');
const statuses={deleted:'成片已移除',done:'已完成',queued:'排队中',running:'处理中',error:'未完成',cancelled:'已取消'};
let jobTimer=0,req=false;
function resultButton(j){
 if(['error','cancelled'].includes(j.status)&&j.legacy_confirm)return btn('retryOne','重试这一支','refresh-cw','small',j.id);
 if(j.status==='queued')return btn('cancelJob','取消排队','','small',j.id);
 if(j.status!=='done')return '';
 if(j.result?.render)return btn('taskResult','查看成片','circle-play','soft small',j.id);
 if(j.type==='director')return btn('taskResult','打开新稿','file-text','soft small',j.id);
 if(j.type==='screenshot')return btn('taskResult','核对数字','list-checks','soft small',j.id);
 if(j.type==='vision')return btn('taskResult','查看标签','eye','soft small',j.id);
 return '';
}
function jobCard(j){
 return `<div class="jobCard">
   <div class="row space"><b>${e(j.name)}</b>${pill(statuses[j.status],j.status==='error'?'red':active(j)||j.status==='done'?'green':'')}</div>
   ${active(j)?`<progress value="${j.progress}" max="100"></progress>`:''}
   <div class="jobMessage">${e(j.message)}${active(j)?' · '+j.progress+'%':''}${j.result?.elapsed?' · 制作用时 '+j.result.elapsed+' 秒':''}</div>
   <div class="row space"><small>${e(j.created?.replace('T',' '))}</small>${resultButton(j)}</div></div>`;
}
function jobBody(){
 const jobs=data().jobs;
 return jobs.length?jobs.map(jobCard).join(''):empty('list-checks','当前没有任务','识别、编导和合成视频的进度会出现在这里。');
}
async function jump(j){
 if(!j||j.status!=='done')throw new Error('任务尚未完成。');
 const res=j.result||{};
 if(j.type==='screenshot'){
   if(res.mode!==S.mode)await navigate('review',S.pid,res.mode);
   return actions.ocrFields(res.fields);
 }
 if(j.type==='vision'){
   if(!asset(res.asset))throw new Error('对应素材已删除。');
   return actions.asset(res.asset);
 }
 const target=j.type==='director'?'edit/'+res.plan:'movie/'+res.render;
 let mode=j.mode||S.mode;
 if(!j.mode&&!(j.type==='director'?planOf(res.plan):renderOf(res.render)))mode=shop()?'store':'shop';
 return await navigate(target,S.pid,mode);
}
actions.taskResult=async id=>{
 const j=data().jobs.find(x=>x.id===id)||await api('jobs/'+id);
 await jump(j);
};
actions.jobs=async()=>{
  await sync(false);
  modal('jobs','任务中心',`<div id="jobList">${jobBody()}</div>`,'tasksDialog',proj().name+' · 显示两种模式最近 80 个任务和所有进行中的任务。关掉面板也会继续处理。');
  actions.jobBadge();
};
actions.cancelJob=async id=>{
 await api('jobs/'+id+'/cancel',{});await sync(false);actions.jobBadge();
 if($('#jobList'))$('#jobList').innerHTML=jobBody();
 if($('#watchBox'))$('#watchBox').innerHTML=jobCard(data().jobs.find(x=>x.id===id));
};
actions.watch=j=>{
 if(!data().jobs.some(x=>x.id===j.id))data().jobs.unshift(j);
 S.watch=j.id;stopPreview();
 modal('watch',j.type==='render'?'正在本机出片':j.type==='director'?'正在编写分镜':j.type==='screenshot'?'正在读取单条作品指标':'正在标注素材',`<div id="watchBox">${jobCard(j)}</div><p class="hint">可以关闭此面板，之后在任务中心查看结果。处理期间请保持电脑唤醒。</p>${foot(btn('close','在后台继续','arrow-right','soft'))}`,'compactDialog');
 actions.jobBadge();
};
actions.jobBadge=()=>{
 const n=data()?.jobs.filter(active).length||0,badge=$('#taskBadge');
 if(badge){badge.hidden=!n;badge.textContent=n}
 clearTimeout(jobTimer);
 if(n||S.modal==='jobs'||data()?.phone)jobTimer=setTimeout(poll,n?1150:4500);
};
async function poll(){
 if(req||!S.data){actions.jobBadge();return}
 req=true;
 try{
   const pid=S.pid,mode=S.mode;
   const ids=new Set(data().jobs.filter(active).map(x=>x.id));
   const fresh=await api('state?project='+pid+'&mode='+mode);
   if(S.pid!==pid||S.mode!==mode)return;
   const phoneClosed=!!data().phone&&!fresh.phone;
   const changed=fresh.jobs.some(j=>ids.has(j.id)&&!active(j))||data().assets.length!==fresh.assets.length;
   S.data=fresh;
   if($('#jobList'))$('#jobList').innerHTML=jobBody();
   if(S.modal==='watch'&&$('#watchBox')){
     const j=fresh.jobs.find(x=>x.id===S.watch)||await api('jobs/'+S.watch);
     if($('#watchBox'))$('#watchBox').innerHTML=jobCard(j);
     if(j.status==='done'&&S.modal==='watch'&&j.id===S.watch){
       close();S.watch=null;await jump(j);return;
     }else if(!active(j)&&$('#modal .mfoot'))$('#modal .mfoot').innerHTML=btn('close','关闭','x');
   }
   if((changed||phoneClosed)&&!S.dirty&&!['movie','edit','profile'].includes(S.page)&&!S.importing){
     if(!$('#assetSearch:focus'))draw();
   }else if(phoneClosed)actions.chrome();
 }catch(err){console.warn('更新任务时暂时无法连接',err.message)}
 finally{req=false;actions.jobBadge()}
}
actions.help=()=>modal('help','衣映使用指南',`
 <div class="helpBody"><div class="startSteps">
 ${[
 ['01','每一款单独建档','用右上角「新建商品」，填商品名、已知事实和尺码。门店和电商共享同款素材，计划、成片与复盘相互独立。'],
 ['02','拍稳三段，核对标签','先拍完整试穿，再拍转身，最后拍一处细节。每段留 5–8 秒。打开素材卡可修改镜头标签并锁定。'],
 ['03','选创作方式','点击「一款做两版」同时预览门店与电商脚本。单条可用模板、文案、AI 编导或参考跟剪。七天计划一次给出七个角度。'],
 ['04','审阅分镜，生成视频','换镜头、确认起点与字幕，选声音和画幅。档案里填“ M 码肩宽 42cm；L 码肩宽 44cm ”这类实测数据后，单条分镜中可以直接引用。预演只检查顺序，旁白会调整实际时长。'],
 ['05','下载并在官方端发布','下载 MP4 或含封面、字幕、文案、混音和分镜的发布包。核对授权和 AI 标识，在平台手动发出后标记已发布。'],
 ['06','在相同观察窗口复盘','按 48 小时或自己固定的口径，记录有效咨询与到店、商品点击与订单。留空表示未知。数据足够时，下一轮七天计划会采用复盘建议。']
 ].map(([n,title,body])=>`<article><span>${n}</span><div><h3>${title}</h3><p>${body}</p></div></article>`).join('')}
 </div>
 ${notice('雾蓝衬衫是 AI 生成图片，只用于练习。请在新商品中导入真实货品、已获授权的人像和音乐，再制作对外内容。')}
 </div>${foot(btn('about','本机信息','monitor','textbtn')+btn('close','知道了','check','primary'))}`);
actions.about=async()=>{
 const h=await api('health');
 modal('about','本机信息',`<div class="localInfo">
 <div><b>衣映 · 本地工作台</b>${pill('单用户','green')}</div>
 <div>Qwen3-VL 4B · 看图、编导、指标识别${pill(h.vision?'已就绪':'离线',h.vision?'green':'')}</div>
 <div>Qwen3-TTS · 自然女声${pill(h.tts?'检测到本地资源':'不可用',h.tts?'green':'')}</div>
 <div>FFmpeg · 视频合成${pill(h.ffmpeg?'可用':'未找到',h.ffmpeg?'green':'')}</div>
 <div>工作文件${pill(h.space+' GB 可用')}</div><code>Mac  ~/Library/Application Support/YiyingStudioV4 · Windows  %LOCALAPPDATA%/YiyingStudioV4</code>
 <p>默认只监听本机。素材、模型与复盘记录保存在本地。只有你主动开启手机接收时，临时上传页才对同一局域网开放。关闭浏览器后后台仍可出片，在 Mac 菜单栏点「衣映 → 停止并退出衣映」，或在 Windows 解压目录双击「2-停止衣映.cmd」。</p>
 </div>${foot(btn('about','重新检查','refresh-cw')+btn('close','完成','check','primary'))}`,'compactDialog');
};
actions.retry=()=>location.reload();
actions.retryOne=async id=>{
 if(!confirm('仅按原确认重试这一个任务？'))return;
 await api('jobs/'+id+'/retry',{confirmed:true});await sync();toast('已提交重试，请查看任务进度');
};
function leavePage(){
  if(S.dirty||S.importing||S.saving)return true;
  return false;
}
function route(){
  const bits=location.hash.slice(1).split('/');
  const [saved,sMode]=(localStorage.getItem('yy-last')||'').split('/');
  const pid=/^[a-zA-Z0-9_-]{1,45}$/.test(bits[0])?bits[0]:saved||'';
  const mode=['store','shop'].includes(bits[1])?bits[1]:sMode==='shop'?'shop':'store';
  return {pid,mode,dest:bits.slice(2).join('/')||'home'};
}
window.addEventListener('popstate',async()=>{
 const {pid,mode,dest}=route();
 if(!await navigate(dest,pid,mode,true))history.replaceState({},'',urlFor(S.page+(S.id?'/'+S.id:'')));
});
window.addEventListener('beforeunload',evt=>{if(leavePage()){evt.preventDefault();evt.returnValue=''}});
$('#veil').addEventListener('click',railOff);
$('#modal').addEventListener('cancel',evt=>{evt.preventDefault();close()});
$('#modal').addEventListener('click',evt=>{
 if(evt.target!==$('#modal'))return;
 const rect=$('#modal').getBoundingClientRect();
 if(evt.clientX<rect.left||evt.clientX>rect.right||evt.clientY<rect.top||evt.clientY>rect.bottom)close();
});
document.addEventListener('keydown',evt=>{
 if(evt.key==='Escape')railOff();
 if((evt.metaKey||evt.ctrlKey)&&evt.key.toLowerCase()==='s'&&!S.modal&&$('#editor')){
   evt.preventDefault();perform(()=>actions.save());
 }
});
document.addEventListener('click',evt=>{
 const el=evt.target.closest('[data-act]');if(!el)return;
 let fn=actions[el.dataset.act];
 if(!fn){console.error('没有找到操作',el.dataset.act);return}
 if(el.closest('#rail')&&!['menu'].includes(el.dataset.act))railOff();
 if(S.playing&&['go','switch','mode','create','jobs'].includes(el.dataset.act))stopPreview();
 perform(()=>fn(el.dataset.val||'',el,evt),el);
});
document.addEventListener('submit',evt=>{
 evt.preventDefault();const form=evt.target,fn=actions[form.dataset.submit];
 if(fn)perform(()=>fn(form),form);
});
for(const [name,handlers] of [['input',inputs],['change',changes]]){
 document.addEventListener(name,evt=>{
  const el=evt.target,key=el.id,form=el.form?.id;
  const fn=handlers[key]||handlers[form];
  if(fn)perform(()=>fn(el,evt));
  if(form==='profileForm')S.dirty=true;
 });
}
document.addEventListener('focusin',evt=>{
 const el=evt.target;
 if(S.page==='edit'&&el.dataset.index!=null&&S.focus!==Number(el.dataset.index))actions.focusClip(el.dataset.index);
});
for(const name of ['dragenter','dragover','dragleave','drop']){
 document.addEventListener(name,evt=>{
   if(!evt.dataTransfer?.types.includes('Files'))return;
   evt.preventDefault();
   if(S.modal||S.page!=='library'||proj().sample)return;
   $('#drop')?.classList.toggle('drag',name==='dragenter'||name==='dragover');
   if(name==='drop')perform(()=>productFolder(evt.dataTransfer));
 });
}
async function init(){
 const {dest,pid,mode}=route();
 try{
   try{await navigate(dest,pid,mode,true)}
   catch(ex){if(!pid)throw ex;await navigate('home','',mode,true)}
 }catch(ex){
   console.error(ex);
   $('#main').innerHTML=empty('cloud-off','本地工作台暂时未连接',ex.message,btn('retry','重新打开','refresh-cw','primary'));
 }
}
init();
