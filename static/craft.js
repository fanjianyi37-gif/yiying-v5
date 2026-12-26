import { $, $$, S, data, proj, shop, modeName, allModes, actions, pages, changes, inputs, e, icon, btn, ib, link, go, pill, head, section, empty, notice, opts, field, sel, formFields, foot, submit, pad, dur, mb, shortDate, weekday, after, img, clipImg, asset, visuals, planOf, renderOf, planned, active, sleep, uploader, fd, api, toast, modal, close, copy, confirmLeave, fetchState, draw, sync, urlFor, navigate, perform } from './ui.js';

import {planRows} from './views.js';
const kit={week:['七天计划','calendar-days'],template:['模板快剪','panels-top-left'],copy:['文案成片','file-text'],director:['AI 编导','sparkles'],reference:['参考跟剪','scissors']};
const hints={
  week:'按顾客常问的问题安排七个角度，每条都可单独编辑和出片。',
  template:'选一个内容方向，按镜头标签和画面质量搭配分镜。',
  copy:'粘贴可以使用的文案。按句号、问号或换行拆分，逐句匹配本款素材。',
  director:'在本机读取已选镜头的描述，结合商品档案起草标题、简介和逐镜口播。',
  reference:'只分析转场间隔。画面使用当前商品的素材，不保留参考视频或原声。'
};
function nextDay(week){
  const d=data(),now=new Date();
  let start=after(d.today,proj().time<=pad(now.getHours())+':'+pad(now.getMinutes())?1:0);
  if(week){
    const end=planned().at(-1)?.date;
    if(end&&end>=start)start=after(end,1);
  }
  return start;
}
function formBody(kind){
  let d=data(),week=kind==='week',vs=[...visuals()].reverse();
  const tags=d.angles.map(([topic,name],i)=>[i,topic+' · '+name]);
  const selected=S.selection.size>0;
  const locked=kind==='director'&&!d.vision;
  const busy=d.jobs.some(x=>x.type==='vision'&&active(x));
  let extra='';
  if(kind==='copy')extra=field('copy','口播文案 *','','如　试衬衫别忘了抬手。\n看一眼袖口停在哪儿。\n再对照你常穿的尺码。',450,'area5','required')+'<p class="hint">最多 12 镜。使用本地自然女声时，总口播请控制在 128 字内。</p>';
  if(kind==='director')extra=field('brief','这条视频怎么拍？','',shop()?'例　先展示领口，再对比侧面下摆。结尾给一个选码建议。':'例　给上班族看。开头直接问试穿时怎么判断肩线，结尾邀请到店。',500,'area3')+
    (locked?notice('当前本地模型未就绪。可以先用模板出稿。','warn'):'');
  if(kind==='reference')extra=`<label class="field"><span>选择有权使用的本地参考片</span><input type="file" id="refFile" accept="video/*,.mov,.mkv,.avi" required></label><div id="rhythm" class="hint">2 秒至 3 分钟 · 最大 300 MB · 分析前 36 秒，最多 8 镜。单镜超过 12 秒会提示调整。</div>`;
  if(week)extra=`<div class="sequence">${d.angles.map(([t],i)=>`<span><small>${pad(i+1)}</small>${e(t)}</span>`).join('')}</div>${notice(d.feedback.reason,'','lightbulb')}`;
  return `<form data-submit="createPlan" id="build" data-kind="${kind}">
    <div class="methodBar">${Object.entries(kit).map(([k,[label,ic]])=>btn('create',label,ic,'filter '+(k===kind?'current':''),k)).join('')}</div>
    <p class="intro">${hints[kind]}</p>
    ${week||kind==='copy'?'':sel('angle','内容方向',Object.fromEntries(tags),0)}
    ${extra}
    <div class="formgrid">${field('date',week?'第一天':'排期日期',nextDay(week),'',0,'date','required')+field('time','计划时刻',proj().time,'',0,'time','required')}</div>
    <div id="collision"></div>
    <details class="chosenAssets" ${selected?'open':''}><summary>取材范围 <small id="chosenNum">${selected?'已选 '+S.selection.size+' 份':'全部 '+vs.length+' 份画面'}</small></summary>
    <p class="hint">只勾选想用的素材。全部不选时自动使用可用画面。</p>
    <div class="assetChecks">${vs.map(a=>`<label><input type="checkbox" name="assets" value="${a.id}" ${S.selection.has(a.id)?'checked':''}>${img(a.thumbnail,a.name)}<span>${e(d.types[a.kind])}</span></label>`).join('')}</div></details>
    ${busy?notice('本地 AI 正在识别素材。等任务完成后再生成，镜头标签会更准确。','warn','clock-3'):''}
    ${foot(btn('close','取消')+`<button class="btn primary" type="submit" ${locked?'disabled':''}>${icon(kit[kind][1],17)}${week?'生成七天计划':kind==='director'?'生成 AI 分镜':'生成分镜'}</button>`,`<span class="hint">只出草稿，确认后再渲染</span>`)}
  </form>`;
}
function collision(){
 const form=$('#build');if(!form)return;
 const day=form.elements.date.value;if(!day)return;
 const end=after(day,form.dataset.kind==='week'?6:0);
 const overlap=data().plans.filter(x=>x.date>=day&&x.date<=end&&x.time===form.elements.time.value).length;
 $('#collision').innerHTML=overlap?notice('同一时刻已有 '+overlap+' 条排期。继续会追加，原计划会保留。','warn','calendar-clock'):'';
}
actions.create=async(kind)=>{
  if(!visuals().length)return modal('noSource','先准备画面素材',empty('images','这个商品还没有可用画面','照片和视频都能剪辑。选择后可手动标注或交给本地 AI。',go('library','进入素材库','images','primary')),'compactDialog');
  const prior=$('#build');
  if(!prior){S.builder={};S.rhythm=null;S.rhythmNote=''}
  else{
    const current=formFields(prior);
    S.builder={...S.builder,...current,assets:new FormData(prior).getAll('assets'),expanded:$('details.chosenAssets',prior).open};
    if($('#rhythm')&&S.rhythm)S.rhythmNote=$('#rhythm').innerHTML;
  }
  modal('create',kit[kind][0],formBody(kind),'createDialog',proj().name+'  /  '+modeName());
  const form=$('#build');
  for(const key of ['date','time','copy','brief','angle']){
    if(form.elements[key]&&Object.hasOwn(S.builder,key))form.elements[key].value=S.builder[key];
  }
  if(S.builder.assets){
    const checks=$$('[name=assets]',form);
    for(const el of checks)el.checked=S.builder.assets.includes(el.value);
    $('details.chosenAssets',form).open=S.builder.expanded;
    if(checks.length)changes.build(checks[0]);
  }
  if(kind==='reference'&&S.rhythm){
    $('#refFile').required=false;$('#rhythm').innerHTML=S.rhythmNote;
  }
  collision();
};
changes.build=(el)=>{
  if(el.name==='assets'){const n=$$('#build [name=assets]:checked').length;$('#chosenNum').textContent=n?'已选 '+n+' 份':'全部 '+visuals().length+' 份画面'}
  if(['date','time'].includes(el.name))collision();
};
changes.refFile=async input=>{
  S.rhythm=null;S.rhythmNote='';input.required=true;const file=input.files[0];if(!file)return;
  const out=$('#rhythm');out.textContent='正在本地分析参考节奏…';
  try{
    const info=await api('reference',fd(file));
    if(!out.isConnected||input.files[0]!==file)return;
    S.rhythm=info.intervals.map(x=>Math.min(x,12));
    out.innerHTML=`<div class="beatline">${S.rhythm.map((sec,i)=>`<span style="flex:${sec}" title="第 ${i+1} 镜">${+sec.toFixed(2)}s</span>`).join('')}</div>已分析前 ${info.observed} 秒，提取 ${info.intervals.length} 镜。默认关闭旁白以保留节奏，仍可在编辑器中调整。${info.intervals.some(x=>x>12)?'超过 12 秒的片段已缩到 12 秒。':''}`;
  }catch(err){out.textContent=err.message;input.value=''}
};
actions.createPlan=async form=>{
  let kind=form.dataset.kind;
  const args={...formFields(form),kind,assets:new FormData(form).getAll('assets')};
  if(kind==='reference'){
    if(!S.rhythm)throw new Error('请先选取参考片，等节奏分析完成。');
    args.intervals=S.rhythm;
  }
  const resp=await api(`plans/${S.pid}/${S.mode}`,args);
  if(resp.job)return actions.watch(resp.job);
  S.selection.clear();
  close();await sync(false);
  if(kind==='week'){
    await navigate('schedule');
    S.targetWeek=args.date;draw();
    toast('已新增 7 条排期，打开任意一天编辑');
  }else await navigate('edit/'+resp.ids[0]);
};
pages.schedule=()=>{
  const d=data(),rows=planned(),week=S.targetWeek||'';
  const filtered=week?rows.filter(p=>p.date>=week&&p.date<=after(week,6)):rows;
  const labels=[...new Set(rows.map(p=>p.date))];
  const start=week||labels.find(a=>a>=d.today)||labels[0]||d.today;
  const w=Array.from({length:7},(_,i)=>after(start,i));
  const buttons=(rows.length?link(`/api/calendar/${S.pid}/${S.mode}`,'导出日历','calendar-days'):'')+btn('create','单条创作','plus','','template')+btn('create','生成七天计划','calendar-plus-2','primary','week');
  return head('七天计划',modeName()+' · 按计划时刻排序。导出日历后可自行导入系统日历，发布由你确认。',buttons)+
  (rows.length?`<div class="weekRow">${w.map(day=>{
    const p=rows.find(a=>a.date===day);
    const n=rows.filter(a=>a.date===day).length;
    return `<button class="weekCard tile ${day===d.today?'today':''}" data-act="${p?'go':'scheduleDay'}" data-val="${p?'edit/'+p.id:day}"><small>${day===d.today?'今天':weekday(day)}</small><strong>${day.slice(8)}</strong>
    ${p?`<span class="weekArt">${img(clipImg(p.clips[0]),p.topic)}${n>1?`<i>+${n-1}</i>`:''}</span><b>${e(p.topic)}</b>`:`<span class="weekArt missing">${icon('plus',22)}</span><b>添加</b>`}</button>`;
  }).join('')}</div>
    ${notice(d.feedback.reason,'','lightbulb')}
    <section class="surface block">${section(week?'本周排期':'全部排期',`<div class="stepper">${ib('weekStep','chevron-left','前七天',after(start,-7))}<button type="button" data-act="weekStep" data-val="">${week?'显示全部':'全部'}</button>${ib('weekStep','chevron-right','后七天',after(start,7))}</div>`,filtered.length)}
    ${filtered.length?planRows(filtered):empty('calendar-days','这周还没有排期','可以回到全部排期，或从这周开始规划。',btn('weekStep','全部排期','rotate-ccw','',''))}</section>`:`<section class="surface">${empty('calendar-days','先把下一周排好','七个角度分别回答一个顾客问题。生成后可逐条调整。',btn('create','生成七天计划','calendar-plus-2','primary','week'))}</section>`);
};
actions.weekStep=v=>{S.targetWeek=v;draw()};
actions.scheduleDay=async v=>{await actions.create('template');if($('#build')){$('#build [name=date]').value=v;collision()}};
actions.removePlan=async id=>{
  if(!confirm('删除这条排期和分镜？已生成的视频会保留。'))return;
  await api('plan/'+id,{},'DELETE');await sync();toast('已删除排期');
};


const isTalking=p=>!['none','original'].includes(p.options.voice);
const total=p=>p.clips.reduce((sum,c)=>sum+Number(c.seconds||0),0);
const wordCount=p=>p.clips.reduce((sum,c)=>sum+c.text.trim().length,0);
function rough(){
 const p=S.edit,c=p.clips[S.focus],a=asset(c.asset),opt=p.options;
 let src=clipImg(c);
 const live=S.playing&&a?.type==='video';
 const body=live?`<video muted playsinline preload="auto" src="/media/${c.asset}/original#t=${c.start}" poster="${src}" id="previewClip"></video>`:img(src,'镜头参考画面');
 return `<div class="frame9 ${opt.fit==='crop'?'crop':''}" style="--thumb:url('${src}')">
    ${body}
    <span class="frameIndex">${pad(S.focus+1)} / ${pad(p.clips.length)}</span>
    <span class="frameLine ${opt.style}" id="captionText">${e(c.text)}</span>
  </div><div class="roughControls">${ib('step','chevron-left','上一镜','-1')+btn('rough',S.playing?'暂停':'预演',S.playing?'pause':'play','small soft')+ib('step','chevron-right','下一镜','1')}</div>
  <div class="hint centerText">画面预演 · 无声<br>实际字幕和配音时长以导出为准</div>`;
}
function clips(){
 const p=S.edit,d=data();
 return p.clips.map((c,i)=>{
   const a=asset(c.asset),s=a?.shots[c.shot],length=a?.duration||0;
   return `<section class="clipLine ${i===S.focus?'focused':''}" data-i="${i}">
     <div class="clipThumb"><button data-act="focusClip" data-val="${i}" type="button" aria-label="预览第 ${i+1} 镜">${img(clipImg(c),'')}<span>${pad(i+1)}</span></button>
       ${btn('swap','换镜头','','textbtn small',i)}${d.measures?.length?btn('measure','引用实测','','textbtn small',i):''}</div>
     <div class="clipMain"><div class="row space wrap">
       <div class="row wrap">${pill(i===0?'开场':i===p.clips.length-1?'收尾':d.types[s?.kind||'other'],'green')}<span class="hint">${e(d.types[s?.kind||'other'])===d.types[c.expected]&&i>0&&i<p.clips.length-1?'':e(d.types[s?.kind||'other'])}</span></div>
       <div class="row shift">${i>0?ib('move','chevron-up','上移',i+'/-1'):''}${i<p.clips.length-1?ib('move','chevron-down','下移',i+'/1'):''}${p.clips.length>1?ib('cut','trash-2','删除此镜',i,'dangerText'):''}</div>
     </div>
     <textarea name="line-${i}" data-key="text" data-index="${i}" rows="2" maxlength="72" aria-label="第 ${i+1} 镜台词" placeholder="本镜口播和字幕">${e(c.text)}</textarea>
     <div class="row clipTimes wrap">
       ${length?`<label>起点 <input type="number" data-index="${i}" data-key="start" aria-label="第 ${i+1} 镜起点" min="0" max="${Math.max(0,length-.1).toFixed(3)}" step="any" value="${c.start}" required>s</label>`:''}
       <label>时长 <input type="number" data-index="${i}" data-key="seconds" aria-label="第 ${i+1} 镜时长" min="1" max="12" step="any" value="${c.seconds}" required>s</label>
       <span title="${e(s?.description||a?.name)}">${e(s?.description||a?.name||'素材已移除')}</span>
     </div>
   </div></section>`;
 }).join('');
}
function optionsPanel(p){
 const d=data(),opt=p.options;
 const music={...d.music};
 for(const a of d.assets)if(a.type==='audio'&&a.enabled)music[a.id]=a.name;
 if(!(opt.music in music))music[opt.music]='已停用，请重新选择';
 const voices={...d.voice};if(!voices[opt.voice])voices[opt.voice]='不可用，请更换';
 return `<div class="surface choicePanel"><h2>声音与画面</h2>
 <div class="formgrid">
 ${sel('voice','旁白',voices,opt.voice)+sel('music','背景音乐',music,opt.music)}
 ${field('speed','语速倍数',opt.speed,'',0,'number','min=".8" max="1.3" step=".05" required')+field('volume','配乐音量（0–50）',opt.volume,'',0,'number','min="0" max="50" step="1" required')}
 ${sel('style','字幕样式',d.styles,opt.style)+sel('fit','横屏与方图',{fit:'保留全画面 · 虚化背景',crop:'居中裁成竖屏'},opt.fit)}
 ${sel('resolution','9∶16 画质',d.resolutions,opt.resolution)}
 <div class="hint" id="voiceHint"></div></div>
 </div>`;
}
function editHeader(p){
 return `<div class="editTop"><div><button type="button" class="linkText" data-act="go" data-val="schedule">${icon('arrow-left',14)} 返回计划</button><div class="row wrap"><h1>${e(p.topic||'编辑分镜')}</h1>${pill(p.engine)}<span id="dirtyFlag" class="hint">${S.dirty?'有未保存的修改':'版本 '+p.version}</span></div></div>
 <div class="row wrap">${data().vision?btn('rewrite','AI 改写','wand-sparkles'):''}${btn('save','保存','save')+btn('make','生成视频','clapperboard','primary')}</div></div>`;
}
pages.edit=()=>{
 const raw=planOf(S.id);if(!raw)return empty('file-text','没有找到这条脚本','这条排期可能已经删除，或属于另一创作模式。',go('schedule','返回排期','arrow-left'));
 if(!S.edit||S.edit.id!==raw.id)S.edit=structuredClone(raw);
 const p=S.edit;
 S.focus=Math.min(S.focus,p.clips.length-1);
 return `${editHeader(p)}<div class="editor"><aside class="previewBox surface"><div id="mock">${rough()}</div><hr><div class="row space"><span>基础时长</span><b id="baseLength">${dur(total(p))}</b></div><div class="row space"><span>口播字数</span><b id="wordCount">${wordCount(p)}</b></div>
 ${raw.render_id&&renderOf(raw.render_id)?btn('openMovie','查看已生成版本','circle-play','soft wide sectionFoot',raw.render_id):''}</aside>
 <form id="editor" data-submit="save" class="editorFlow">
 <section class="surface editBlock">
   ${section('分镜与口播',btn('addShot','添加镜头','plus','textbtn'),p.clips.length+' 镜')}
   <p class="hint">点图片预览。时长可填 1–12 秒，有旁白时自动延长以免切断语音。</p>
   ${p.editorial?.length?notice(p.editorial.join(' '),'','wand-sparkles'):''}
   <div class="clips">${clips()}</div>
   <button class="dashAdd" type="button" data-act="addShot">${icon('plus')} 添加镜头</button>
 </section>
 ${optionsPanel(p)}
 <section class="surface copyPanel"><h2>发布文案与排期</h2>
 ${field('title','标题与封面文字',p.title,'标题',64,'text','required')+field('caption','作品简介',p.caption,'',400,'area3')+field('tags','话题',p.tags,'#话题',200)+field('keywords','搜索词参考',p.keywords,'',220)}
 <div class="formgrid">${field('date','发布日期',p.date,'',0,'date','required')+field('time','计划时刻',p.time,'',0,'time','required')}</div>
 <details><summary>结构安排依据</summary><p>${e(p.reason)} ${e(p.brief)}</p></details>
 <div class="row sectionFoot wrap end">${btn('check','检查脚本','list-checks')+btn('save','保存修改','save')+btn('make','生成视频','clapperboard','primary')}</div></section>
 </form></div>`;
};
function mark(){
 S.dirty=true;
 if($('#dirtyFlag'))$('#dirtyFlag').textContent='有未保存的修改';
 editorHints();
}
function editorHints(){
 const p=S.edit;if(!p||!$('#editor'))return;
 $('#baseLength').textContent=dur(total(p));$('#wordCount').textContent=wordCount(p)+(p.options.voice==='qwen'?' / 128':'');
 $('#wordCount').className=p.options.voice==='qwen'&&wordCount(p)>128?'dangerText':'';
 $('#voiceHint').textContent=p.options.voice==='qwen'?'整段本地合成，最多 128 字。初次会稍慢。':isTalking(p)?'使用系统音色逐句配音。':'脚本仍用于字幕，不会转成语音。';
}
function repaintMock(){
 if(!$('#mock'))return;
 $('#mock').innerHTML=rough();
 $$('.clipLine').forEach((x,i)=>x.classList.toggle('focused',S.focus===i));
 const v=$('#previewClip'); if(v){v.muted=true;v.play().catch(()=>{})}
}
export function stopPreview(){
 clearTimeout(S.mockTimer);
 if(S.playing){S.playing=false;$('#previewClip')?.pause()}
}
function focusClip(i){
 stopPreview();S.focus=Math.max(0,Math.min(S.edit.clips.length-1,i));repaintMock();
}
actions.focusClip=v=>focusClip(Number(v));
actions.step=v=>focusClip((S.focus+Number(v)+S.edit.clips.length)%S.edit.clips.length);
actions.rough=()=>{
 if(S.playing){stopPreview();repaintMock();return}
 if(S.focus===S.edit.clips.length-1)S.focus=0;
 S.playing=true;
 const step=()=>{
   if(!S.playing||!$('#mock'))return;
   repaintMock();let ms=Math.max(1,Number(S.edit.clips[S.focus].seconds)||1)*1000;
   S.mockTimer=setTimeout(()=>{if(S.focus>=S.edit.clips.length-1){stopPreview();repaintMock()}else{S.focus++;step()}},ms);
 };step();
};
actions.afterDraw=()=>{if(S.page==='edit')editorHints()};
inputs.editor=el=>{
 const p=S.edit;if(!p)return;
 if(el.hasAttribute('data-index')){
   const i=Number(el.dataset.index),key=el.dataset.key;
   if(S.focus!==i||S.playing)focusClip(i);
   p.clips[i][key]=key==='text'?el.value:(el.value===''?'':Number(el.value));
   if(key==='text')$('#captionText').textContent=el.value;
 }else if(Object.hasOwn(p.options,el.name)){
   p.options[el.name]=['volume','speed'].includes(el.name)?Number(el.value):el.value;
   if(['fit','style'].includes(el.name))repaintMock();
 }else if(['title','tags','keywords','caption','date','time'].includes(el.name))p[el.name]=el.value;
 mark();
};
changes.editor=inputs.editor;
actions.move=v=>{
 const [i,n]=v.split('/').map(Number),c=S.edit.clips;
 [c[i],c[i+n]]=[c[i+n],c[i]];S.focus=i+n;stopPreview();mark();draw();
};
actions.cut=v=>{
 const c=S.edit.clips;if(c.length===1)return;
 const i=Number(v);if(c[i].text&&!confirm('删除第 '+(i+1)+' 镜和这句口播？原素材会保留。'))return;
 c.splice(i,1);S.focus=Math.min(c.length-1,i);stopPreview();mark();draw();
};
actions.measure=val=>{
  const i=Number(val),p=proj(),measures=data().measures||[];
  stopPreview();focusClip(i);
  modal('measure','引用本款实测值',`<div class="field"><span>商品档案原文</span><p class="measureRaw">${e(p.sizes)}</p></div>
    <div class="row wrap measureChoices">${measures.map((name,j)=>btn('insertMeasure',name,'plus','soft small',i+'/'+j)).join('')}</div>
    <p class="hint">点击把该项追加到第 ${i+1} 镜口播。请先核对上方档案原文、测量方法及尺码。平铺宽度和围度不能混用。</p>
    ${foot(btn('close','返回分镜'))}`,'compactDialog',p.name);
};
actions.insertMeasure=val=>{
  const [i,j]=val.split('/').map(Number),input=$('#editor [name="line-'+i+'"]');
  const token=data().measures?.[j];if(!token||!input)throw new Error('档案或镜头已更新，请重新核对。');
  const before=input.value.trimEnd();
  const next=before+(before&&!/[。？！，、：,.?!]$/.test(before)?'，':'')+token+'。';
  if(next.length>input.maxLength)throw new Error('本镜超过 72 字，请先精简口播。');
  close();input.value=next;inputs.editor(input);input.focus();
};
actions.addShot=()=>{
 if(S.edit.clips.length>=12)throw new Error('单条最多 12 镜，建议拆成两条。');
 actions.swap(String(S.edit.clips.length));
};
actions.swap=v=>{
 stopPreview();repaintMock();const index=Number(v),a=S.edit.clips[index];
 const choices=visuals().filter(m=>!S.edit.source_scope||S.edit.source_scope.includes(m.id)).flatMap(m=>m.shots.map((s,i)=>{
   const selected=a?.asset===m.id&&a.shot===i;
   return `<button class="choice ${selected?'current':''}" data-act="setShot" data-val="${index}/${m.id}/${i}">${img('/media/'+m.id+'/shot/'+i,m.name)}
    <b>${e(data().types[s.kind])}</b><small>${e(m.name)}</small><small>${m.duration?s.start.toFixed(1)+'–'+s.end.toFixed(1)+' 秒':'照片'}</small>${selected?`<span>${icon('circle-check',20)}</span>`:''}</button>`;
 })).join('');
 modal('swap',a?'更换第 '+(index+1)+' 镜':'添加新镜头',`<div class="choices">${choices}</div>`,'wideDialog','仅可选择建稿时允许的素材。换镜后请重新核对台词和动作。');
};
actions.setShot=v=>{
 const [idx,id,shot]=v.split('/'),i=Number(idx),j=Number(shot),a=asset(id),s=a.shots[j];
 if(S.edit.source_scope&&!S.edit.source_scope.includes(id))throw new Error('这份素材不在初选范围，请重新选材建稿。');
 const prev=S.edit.clips[i],seconds=prev?.seconds||3;
 const start=a.duration?Math.max(s.start,Math.min(s.end-seconds,s.at-seconds*.45)):0;
 S.edit.clips[i]={asset:id,shot:j,kind:s.kind,expected:prev?.expected||s.kind,description:s.description,text:prev?.text||'',seconds,start:+start.toFixed(3)};
 S.focus=i;close();mark();draw();
 $$('.clipLine')[i]?.scrollIntoView({block:'nearest'});
};
async function persist(before=false){
 stopPreview();repaintMock();
 if(!$('#editor').reportValidity())return;
 if(!S.dirty&&JSON.stringify(S.edit)===JSON.stringify(planOf(S.edit.id)))return S.edit;
 if(!S.dirty&&planOf(S.edit.id)?.version!==S.edit.version)throw new Error('脚本已经更新，请刷新后重新确认。');
 if(S.saving)throw new Error('请稍等，正在保存。');
 S.saving=true;
 try{
   const sent=structuredClone(S.edit);
   const p=await api('plan/'+sent.id,sent,'PUT');
   if(S.edit?.id!==p.id)return;
   data().plans[data().plans.findIndex(x=>x.id===p.id)]=p;
   if(JSON.stringify(S.edit)!==JSON.stringify(sent)){
     S.edit.version=p.version;throw new Error('保存时检测到新修改，请再保存一次。');
   }
   S.edit=structuredClone(p);S.dirty=false;
   draw();if(!before)toast('分镜已保存');return p;
 }finally{S.saving=false}
}
actions.save=()=>persist();
function checksList(x){
  return `<div class="checks">${x.block.map(t=>notice(t,'error','circle-x')).join('')}${x.warnings.map(t=>notice(t,'warn','triangle-alert')).join('')}${!x.block.length&&!x.warnings.length?notice('当前规则未发现异常，仍需核对商品事实、人物授权与画面。','','circle-check'):''}</div>`;
}
actions.check=async()=>{
 if(!$('#editor').reportValidity())return;
 const x=await api('check/'+S.edit.id,S.edit);
 modal('check','脚本检查',checksList(x)+foot(btn('close','返回编辑','check','primary')),'compactDialog');
};
export function reviewMedia(c,range){
 const a=asset(c.asset);
 if(!a||!range)return '';
 const detail=e([a.name,c.description].filter(Boolean).join(' · '));
 const [start,end]=range,video=a.type==='video';
 const time=video?'取用 '+Number(start.toFixed(3))+'–'+Number(end.toFixed(3))+' 秒'+(end-start<c.seconds-.01?' · 余下停帧':''):'照片 · '+c.seconds+' 秒';
 const src='/media/'+c.asset+'/original';
 return `<details style="margin:.3em 0 .8em;overflow-wrap:anywhere">
   <summary style="cursor:pointer;color:#346948">核对原片 · ${time}</summary>
   <small>${detail}</small>
   ${video?`<video controls playsinline preload="none" style="display:block;width:100%;max-height:320px;background:#121c17" src="${src}#t=${start},${end}"></video>`:
            `<img loading="lazy" style="display:block;width:100%;max-height:280px;object-fit:contain" src="${src}" alt="${detail}">`}
 </details>`;
}
function reviewText(p){
 return `<div class="hint">${e(p.caption)}<br>${e(p.tags)}<br>${e(p.keywords)}</div>`;
}
actions.ackTail=async()=>{
 const draft=S.edit;
 if(!draft||!confirm('确认把原来指定的结尾换为「'+draft.clips.at(-1).text+'」？'))return;
 S.edit=await api('plan/'+draft.id,{version:draft.version,replace_tail:true},'PUT');
 close();await sync();return actions.make();
};
actions.ackProduct=async()=>{
 const current=S.auditProduct;
 if(!current||current.id!==S.edit.id||current.version!==S.edit.version)throw new Error('请重新检查该稿。');
 const fresh=await api('plan/'+current.id,{version:current.version,ack_copy:true,ack_profile:true,profile_version:current.profile},'PUT');
 S.edit=structuredClone(fresh);
 close();await sync();return actions.make();
};
actions.make=async()=>{
 const p=await persist(true);if(!p)return;
 const x=await api('check/'+p.id,p);
 const title=x.block.length?'请先完成修改':'确认合成视频';
 const detail=`<div class="reviewStrip">${p.clips.map(c=>img(clipImg(c),'')).join('')}</div><h3>${e(p.title)}</h3>
 ${reviewText(p)}
 <p class="hint">${p.clips.length} 镜 · ${data().resolutions[p.options.resolution]} · ${e(data().voice[p.options.voice])} · ${e(data().styles[p.options.style])}</p>
 <p class="hint">逐镜确认属于同一款色，画面与台词、动作和区间一致，素材与人物已获授权，原声与画面文字可用。</p>
 <div class="linesReview">${p.clips.map((c,i)=>`<label class="checkLabel" style="display:flex; margin:.6em 0; align-items:flex-start; white-space:normal">
 ${x.block.length?'':'<input type="checkbox" data-review-shot="'+i+'">'}<span>${i+1}. ${e(c.text||'无台词')}<br><small>${e(c.description||asset(c.asset)?.name)}</small></span></label>${reviewMedia(c,x.ranges?.[i])}`).join('')}</div>`;
 let extra='',accept='';
 if(x.profile_stale||p.review_fields?.length){
   const d=await api('state?project='+S.pid+'&mode='+S.mode),q=d.project;
   S.auditProduct={id:p.id,version:p.version,profile:q.version||1};
   extra=notice([q.name,q.city,q.price,q.facts,q.sizes,q.avoid,q[p.mode+'_cta']].filter(Boolean).join(' · '),'warn');
   accept=btn('ackProduct','资料和手写文案已复核','check','primary');
 }
 if(x.tail_conflict)accept=btn('ackTail','确认替换指定结尾','check','primary');
 if(!x.block.length){
   S.renderApproval={id:p.id,version:p.version,confirm_id:crypto.randomUUID(),review:x.review};
   accept=btn('export',p.render_id?'确认重新生成':'确认并生成','clapperboard','primary',p.id+'/'+p.version);
 }
 modal('confirmRender',title,detail+checksList(x)+extra+(!x.block.length?`<p class="hint">只在本机生成，不会自动发布。点击确认后保存本版的逐镜复核记录。</p>`:'')+foot(btn('close','返回编辑')+accept));
};
actions.export=async v=>{
 const [id,ver]=v.split('/'),a=S.renderApproval;
 if(!a||a.id!==id||a.version!==Number(ver))throw new Error('请重新确认。');
 const shots=$$('#modal [data-review-shot]');
 if(shots.length!==a.review.length||shots.some(el=>!el.checked)){
   shots.find(el=>!el.checked)?.focus();
   throw new Error('请逐镜查看画面、授权和文案后勾选确认。');
 }
 const j=await api('render/'+id,{version:a.version,confirmed:true,confirm_id:a.confirm_id,review:a.review});
 actions.watch(j);
};
actions.rewrite=async()=>{
 const p=await persist(true);if(!p)return;
 modal('rewrite','让 AI 另写一版',`<form data-submit="rewriteDo">${field('brief','改写方向',p.brief,'例如　保留镜头，第一句更像顾客的提问，不超过 15 字。',500,'area4')}
 ${notice('沿用当前镜头和商品事实，新稿单独保存。原脚本和已有视频不变。')}
 ${foot(btn('close','取消')+submit('生成新稿','wand-sparkles'))}</form>`,'compactDialog');
};
actions.rewriteDo=async form=>actions.watch(await api('direct/'+S.edit.id,formFields(form)));

