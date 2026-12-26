import {questionStatus} from './start.js'
import {outURL, handoff, releaseSetup, approvedText} from './handoff.js'
import {state as S,acts,forms,$,$$,e,a,C,book,topic,icon,btn,ib,tag,field,sel,check,row,two,group,head,heading,empty,hint,notice,block,pbtn,go,modalForm,formFields,api,accountCall,notify,panel,close,setBusy,navigate,redraw,refresh,entry,asset,proof,product,item,thumb,mb,img,fd,playRange,names,active,terms,status,mode,printShot,token,link,copyText} from './desk.js'
let editing=null,receipt=null
const getTask=id=>S.data.jobs.find(x=>x.id===id)
const movie=id=>S.data.renders.find(x=>x.id===id)
const engines={rule:'按事实写稿',ai:'本机 AI 编导',own:'自写口播'}
const fieldMap={title:['标题',56],caption:['简介',280],tags:['话题',146],keywords:['搜索参考词',170]}
const exportUrl=(id,k,dl=false)=>outURL(movie(id),k,dl)
const clipsRefer=(q,i)=>`<button class="proof-pic" type="button" data-act="source" data-val="${q.id}" aria-label="查看第 ${i+1} 镜授权片段">${printShot(q.id,q.view,'')}<span>${icon('play',13)}${q.end?(q.end-q.start).toFixed(1)+'s':'图片'}</span></button>`
function strip(x){
 const t=topic(x)
 const w=S.visibleWeek
 const first=w&&w.pid===a().id&&w.first<=x.date&&w.last>=x.date?w.first:x.date
 return `<div class="subnav">${go('week/'+first,'返回计划','arrow-left','light')}${row(btn('history','版本与候选','history','small',x.id)+(x.status==='draft'?btn('change-entry','编辑选题','square-pen','small',x.id):''))}</div>
 <section class="box brief">
 <div class="between"><div><small>${e(x.date)}　${e(x.time)}　/　${e(t.label)}　/　v${x.version}</small><h1>${e(x.column)}</h1></div>${status(x)}</div>
 ${terms(x)}
 ${a().demo_key==='try-lesson'&&a().demo?notice('这里的图形、人物感受与同意记录全是练习设定。实拍时，感受需本人确认，透度需同条件对照。','soft','badge-info'):''}
 ${questionStatus(x)}
 <p>给${e(x.audience)}看 · ${e(names(x.products))}</p>
 ${x.brief?hint('创作要求　'+x.brief):''}
 ${x.status==='draft'&&x.coverage.points?.length?notice('这条需核对　'+x.coverage.points.join('、')+'。只按核准事实和对应口播核对，仍需人工看画面。','soft','list-checks'):''}
 ${x.planning_note?hint(x.planning_note):''}
 ${x.repeat_of&&x.status==='draft'?notice('当前三镜与 '+x.repeat_of+' 的选题相同。请核对是否另有新事实，避免重复出片。','warn'):''}
 ${x.no_pitch||x.sales_blocked?notice('这条内容已明确禁止销售引导。','soft','lock-keyhole'):''}
 ${x.ending_lock?notice(x.ending?'锁定末句　'+x.ending:'已指定不额外追加收尾。','soft','lock-keyhole'):''}
 ${x.reason?notice(x.reason,'soft','activity'):''}
 </section>`
}
function shots(x){
 const t=topic(x)
 const body=x.coverage.shots.map(r=>{
   const q=proof(r.proof),qty=r.choices.length
   const controls=btn('chooseFile',q?'再补一镜':'选择素材','image-plus','small',x.id+'/'+r.index)+(qty||r.locked?btn('match',r.locked?'更换 / 解锁':'选定此镜','settings-2','small',x.id+'/'+r.index):'')
   return `<section class="shotline">${q?clipsRefer(q,r.index):`<div class="blank-shot">${icon('camera',28)}<small>待拍</small></div>`}
   <div class="shotbody"><div class="between"><b>0${r.index+1}　${e(r.role)}</b>${q?tag(r.locked?'已选定':qty+' 段可用','ok'):tag('未就绪','warn')}</div>
   ${q?group(hint(q.view+' · '+C().sources[q.source])+`<div class="fact">${e(q.fact)}</div>`,'compact'):hint(r.locked?'原片段失效，请重新选择。':'需要本账号下的独立片段，先核对事实和许可。')}
   ${row(controls,'actions')}</div></section>`
 }).join('')
 return block('三镜拍摄单',hint(t.hint||'逐段核对画面和事实，按镜头顺序安排。')+body,tag(x.coverage.shots.filter(s=>s.proof).length+'/3'))
}
function invitation(x){
 const ready=x.coverage.ready
 let opt=(method,ic,desc,available=true)=>`<button type="button" class="engine" data-act="draft" data-val="${method}/${x.id}" ${ready&&available?'':'disabled'}>${icon(ic,21)}<span><strong>${engines[method]}</strong><small>${e(desc)}</small></span>${icon('chevron-right',18)}</button>`
 return block('写一版口播',group((!ready?notice(x.coverage.needs.join('。')+'。补齐后才能写稿。','warn','camera'):'')+
 (x.coverage.gaps?.length?hint('请按要点补充有依据的镜头，或调整不适用的常驻要求、选题要求。只改文件名或画面描述不会解除提示。')+row(go('profile','常驻要求','settings-2')+btn('change-entry','编辑选题','pencil-line','small',x.id)):'')+
 (x.candidate_id?pbtn('see-candidate','继续审稿','notebook-pen',x.candidate_id):'')+
 opt('rule','list-ordered','用核过的事实和结构生成初稿')+
 opt('ai','sparkles',S.home.vision?'按本周要求和账号风格起草':'模型未就绪，可用另两种方式',S.home.vision)+
 opt('own','pencil-line','自己写三段，不会另加销售话术')+
 (topic(x).goods>x.products.length?row(go('profile','商品档案','shirt')+btn('change-entry','选商品','tags','',x.id)):'')+
 hint('同一排期可生成多份候选。核对画面和口播并确认后，才会在本机制作。')))
}
export async function editPage(){
 let x=entry(S.id);editing=null
 if(!x)return empty('circle-alert','未找到选题','可能已经移出排期。',go('week','返回计划'))
 const task=getTask(x.current_job)
 if(x.status!=='draft'){
    const r=movie(x.render_id)
    return strip(x)+group((task?taskView(task):'')+(r?detail(r):'')+(!task||!active(task)?row(btn('revise','保留旧版并建修订','copy-plus','',x.id)+go('movies','查看全部成片','clapperboard')):''),'after')
 }
 return strip(x)+`<div id="draft" class="after split editor-layout">${shots(x)}<aside>${invitation(x)}</aside></div>`
}
acts.match=v=>{
 const [id,n]=v.split('/'),x=entry(id),s=x.coverage.shots[+n]
 panel('选择「'+s.role+'」',modalForm('match',`<input type="hidden" name="key" value="${id}/${n}">`+
 `<label class="tick"><input type="radio" name="proof" value="" ${s.locked&&s.proof?'':'checked'}><span>自动选出不重复的核准片段</span></label>`+
 s.choices.map(key=>{
   const q=proof(key),f=asset(q.asset)
   return `<label class="radio-card"><input type="radio" name="proof" value="${key}" ${s.locked&&s.proof===key?'checked':''}>${img(thumb(f.id,q.shot),q.view,'thumb')}<span>${e(q.fact)}<small>${e(f.name)} · ${q.start}–${q.end} 秒 · ${e(q.view)}</small></span></label>`
 }).join('')+hint('选定后不再自动调换。调整镜头需重新出稿。'),'保存选镜'))
}
forms.match=async data=>{
 const [id,n]=data.key.split('/'),x=entry(id)
 await accountCall('/entries/'+id,{version:x.version,selected:{...x.selected,[n]:data.proof}},'PUT')
 await redraw();notify('选镜已保存')
}
acts.draft=v=>{
 const [m,id]=v.split('/'),x=entry(id)
 if(m==='rule')return generate(x,m,{})
 const fields=m==='ai'?hint('当前资料、三镜事实、编导要求会送入已启动的本机模型。未起动时不静默替换为规则。')+field('brief','这次想强调的内容','','例如，用第一人称，从一个具体动作讲起。',300,'area3'):
 x.coverage.shots.map((s,i)=>group(hint('已核事实　'+proof(s.proof).fact)+field('l'+i,'第 '+(i+1)+' 镜 · '+s.role,'','写下这一镜要说的内容',72,'area2','required'),'compact')).join('')+
 (x.ending?notice('末句需要保留「'+x.ending+'」'):'')
 panel(engines[m],modalForm('write',`<input type="hidden" name="id" value="${id}"><input type="hidden" name="method" value="${m}">`+fields,m==='ai'?'请本机 AI 起草':'检查这三句'))
}
forms.write=async data=>generate(entry(data.id),data.method,data.method==='ai'?{brief:data.brief}:{lines:[data.l0,data.l1,data.l2]})
async function generate(x,method,raw){
 setBusy(true,method==='ai'?'本机 AI 正在按三镜证据起草…':'核对镜头和事实…')
 const d=await accountCall('/entries/'+x.id+'/draft',{version:x.version,method,...raw})
 if(!$('#draft')||S.id!==x.id)return
 close();install(x,d)
}
acts['see-candidate']=async id=>{
 const d=await accountCall('/candidates/'+id)
 close();install(entry(d.entry_id),d)
}
function choices(o){
 return group(two(sel('voice','声音',S.home.voices,o.voice)+sel('music','背景音乐',S.home.music,o.music))+
 two(sel('style','字幕',{plain:'简洁白字',accent:'重点色块',none:'不叠加字幕'},o.style)+sel('resolution','成片尺寸',{720:'720 × 1280',1080:'1080 × 1920'},o.resolution))+
 two(sel('fit','画幅',{fit:'保留全画面',crop:'裁切铺满'},o.fit)+sel('speed','旁白语速',{'0.8':'0.8 倍','0.9':'0.9 倍','1':'正常','1.1':'1.1 倍','1.2':'1.2 倍','1.3':'1.3 倍'},String(o.speed)))+
 field('volume','音乐音量（0–50）',o.volume,'',0,'number','min="0" max="50" required')+
 hint('较长的旁白可能导致尾帧停留。启用现场原声前，请听完三段原声并确认可用。'))
}
function install(x,d,scroll=true){
 if(!x||!$('#draft')||S.id!==x.id)return
 editing=d;receipt=token();S.dirty=false
 const host=$('#draft')
 host.className='after'
 const lines=d.proofs.map((id,i)=>{
   const q=proof(id)
   return `<div class="shotline">${clipsRefer(q,i)}<div class="shotbody">
   <b>0${i+1}　${e(topic(x).roles[i])}</b>
   ${hint('画面　'+q.view+'　·　'+C().sources[q.source])}
   <div class="fact">${e(q.fact)}</div>
   ${field('l'+i,'口播 / 字幕',d.lines[i],'',72,'area2','required')}</div></div>`
 }).join('')
 const fields=Object.entries(fieldMap).map(([k,[lab,limit]])=>`<div class="copyfield">${field(k,lab,d.fields[k],'',limit,k==='caption'?'area3':'text',k==='title'?'required':'')}
 ${check('lock_'+k,'保留手写'+lab,d.locked.includes(k))}</div>`).join('')
 host.innerHTML=`<form data-form="candidate" autocomplete="off" class="stack">
 <div class="between">${row(heading('核对候选稿')+tag(engines[d.method])+tag('稿件 v'+d.version))}
 ${btn('reopen','返回选镜','arrow-left','small')}</div>
 <div class="split editor-layout"><div class="stack">
 ${d.no_pitch?hint('非销售稿。请同时检查原声、画内字和所有发布材料。'):''}
 ${d.ai?.repair?notice(d.ai.repair,'soft','list-checks'):''}
 ${block('画面与口播',hint('点击缩略图查看核准片段。逐镜检查口播是否超出了所给事实。')+lines+
 (d.ai?.literal?.length?hint('模型初稿第 '+d.ai.literal.join('、')+' 镜沿用了事实原文。请核对口语表达。'):'')+
 (d.ai?`<details><summary>查看模型原稿和依据</summary>${hint([d.ai.model,d.ai.mode].filter(Boolean).join(' · '))}<p>${e(d.ai.raw.title)}</p><ol>${d.ai.raw.lines.map(t=>'<li>'+e(t)+'</li>').join('')}</ol><pre>${e(d.ai.prompt)}</pre></details>`:''))}
 ${block('制作选项',choices(d.options))}
 </div>
 <div class="stack">
 ${block('发布材料',hint('手动修改会锁定字段，取消保留并保存即可恢复自动内容。简介会跟随已保存的口播更新。')+fields+
 (d.locked.includes('keywords')?hint('搜索词采用手写版本。核对后再确认。'):d.search_sources?'<details class="kw-source"><summary>搜索词从哪里来</summary>'+hint('门店取地区，另列栏目与账号或商品。下列词同时出现在已保存口播和同一镜的核准事实里。没有查询平台热度。')+hint(d.search_sources.map(m=>m.term+'（第 '+m.shot+' 镜）').join('、')||'暂无可直接摘取的词，可手工填写。')+'</details>':'')+
 check('review_fields','已重新核对手写材料与当前口播、选镜一致')+row('<button class="btn full" type="submit">'+icon('save',17)+'保存修改并检查</button>','after'))}
 <div class="box stack approval">
 ${heading('确认制作') }<div id="needs-save" hidden>${notice('有未保存修改。请先保存，再核对最新的字幕和发布材料。','warn')}</div>
 ${d.block.length?notice(d.block.join('　'),'warn','triangle-alert'):notice('已通过本机规则检查，仍需逐镜人工确认。','soft','circle-check')}
 ${check('source_review','已看过三镜、原字幕和原声，核准出镜人、素材权利、动作与款色。',false,false,'data-review')}
 ${check('copy_review','已核对每句事实、末句、封面标题、简介、话题和搜索词，不含额外营销或隐私。',false,false,'data-review')}
 ${d.method==='ai'?check('accept_ai','采纳这份本机 AI 候选及我的改动。',false,false,'data-review'):''}
 ${btn('confirm','确认并在本机出片','clapperboard','primary full big',d.id,'disabled')}
 ${hint('不会登录平台或自动投稿。已确认后可在「成片与任务」查看。')}
 </div></div></div></form>`
 const f=$('[data-form="candidate"]')
 const sync=()=>{f.querySelector('[data-act="confirm"]').disabled=d.block.length>0||S.dirty||$$('[data-review]',f).some(el=>!el.checked)}
 f.addEventListener('input',ev=>{
   if(ev.target.hasAttribute('data-review')){ev.stopPropagation();sync();return}
   const k=ev.target.name
   if(k in fieldMap)f.elements['lock_'+k].checked=true
   S.dirty=true;$('#needs-save').hidden=false
   for(const b of $$('[data-review]',f))b.checked=false
   if(k!=='review_fields')f.elements.review_fields.checked=false
   sync()
 })
 if(scroll)host.scrollIntoView({behavior:'smooth',block:'start'})
}
acts.reopen=()=>{
 if(S.dirty&&!confirm('返回选镜会放弃未保存的改动，继续吗？'))return
 return redraw()
}
forms.candidate=async data=>{
 const d=editing;let fields={},locked=[]
 for(const k of Object.keys(fieldMap)){
   if(data['lock_'+k]){locked.push(k);fields[k]=data[k]}
 }
 const options=Object.fromEntries(Object.keys(d.options).map(k=>[k,data[k]]))
 const doc=await accountCall('/candidates/'+d.id,{version:d.version,lines:[data.l0,data.l1,data.l2],fields,locked,review_fields:!!data.review_fields,options},'PUT')
 await refresh()
 const x=entry(doc.entry_id)
 if(!x||S.id!==x.id)return
 $('#main').innerHTML=strip(x)+'<div id="draft"></div>'
 install(x,doc,false);notify(doc.block.length?'已保存，请处理提示':'已保存，可以确认制作',doc.block.length>0)
}
acts.confirm=async id=>{
 const d=editing
 if(!d||id!==d.id||S.dirty||d.block.length)throw Error('请先保存或重新打开候选稿。')
 const f=$('[data-form="candidate"]')
 if($$('[data-review]',f).some(b=>!b.checked))throw Error('请完成所有核对。')
 const body={version:d.version,confirm_id:receipt,confirmed:true,source_review:true,copy_review:true,accept_ai:d.method==='ai',proofs:d.proofs}
 const task=await accountCall('/candidates/'+id+'/confirm',body)
 await redraw('movies',task.retried_by||task.id);notify('已提交本机制作')
}
function taskView(j){
 const wait=active(j),retry=['error','cancelled'].includes(j.status)&&!j.retried_by&&S.data.entries.some(x=>x.current_job===j.id)
 const labels={queued:'排队中',running:'制作中',done:'已完成',error:'未完成',cancelled:'已取消',deleted:'已移除'}
 const r=j.result?.render&&movie(j.result.render)
 return `<article class="box task"><div class="between">${row(tag(labels[j.status]||j.status,wait?'info':retry?'bad':'')+'<b>'+e(j.name)+'</b>')}
 ${row((j.status==='queued'?btn('cancel-task','取消排队','x','small',j.id):'')+(retry?btn('retry-task','重试本次制作','refresh-cw','small',j.id):'')+(r?go('movies/'+r.id,'查看成片','play','small'):'')+(j.retried_by?go('movies/'+j.retried_by,'查看重试','arrow-right','small'):''))}</div>
 <small data-task="${j.id}">${e(j.message)}${wait?' · '+j.progress+'%':''}</small>${wait?`<progress max="100" value="${+j.progress}"></progress>`:''}</article>`
}
function detail(r){
 releaseSetup(r,async()=>{await redraw();notify(r.handoff.demo?'已保存这版演练记录':'已保存成片核准')})
 const p=r.plan,x=entry(p.account.entry_id),id=r.id
 const risk=r.stale?notice(r.handoff?.stale||'来源或文件有变化，当前停止交付。请核对授权与商品档案，建立修订再审稿。','warn','triangle-alert'):''
 const links=Object.entries({movie:'成片 MP4',sub:'字幕 SRT',cover:'封面 JPG',copy:'文案 TXT',timeline:'分镜 JSON',audio:'混音 WAV'}).map(([k,lab])=>link(exportUrl(id,k,true),lab,'download','small')).join('')
 return `<section class="box movie-detail"><div class="screen">${r.stale?icon('lock-keyhole',36):`<video playsinline controls controlslist="nodownload" preload="metadata" poster="${exportUrl(id,'cover')}" src="${exportUrl(id,'movie')}"></video>`}</div>
 <div class="stack compact"><div class="between">${tag(p.account.column,'info')}${tag('计划 v'+p.version)}</div>
 ${heading(r.title)}${hint(r.width+' × '+r.height+' · '+r.duration.toFixed(2)+' 秒 · '+mb(r.bytes)+' · '+p.engine)}
 ${risk}${r.notes?.length?notice(r.notes.join(' '),'warn'):''}
 ${handoff(r)}
 ${r.stale||!r.handoff?.allowed?'':row(link(exportUrl(id,'package',true),'下载发布包','file-down','primary')+btn('check-movie','校验交付文件','badge-check','',id)+btn('copy-movie','复制文案','copy','',id))}
 <p class="prose">${e(p.caption)}</p><p class="muted">${e(p.tags)}</p>
 ${hint('搜索参考　'+p.keywords)}
 ${r.stale||!r.handoff?.allowed?'':row(links,'links')}
 <details><summary>逐镜来源与版本</summary>${p.clips.map((c,i)=>`<button class="ref" type="button" data-act="source" data-val="${c.proof_id}">${printShot(c.proof_id,c.text,'thumb')}<span>${e(c.role)}<small>${e(c.text)}</small></span></button>`).join('')}${hint('本机成片号 '+r.id)}</details>
 ${row((x?go('edit/'+x.id,'回到选题','notebook-pen','small'):'')+(r.stale||!r.handoff?.allowed?'':go('journal/'+id,'发布登记','chart-column','small'))+btn('remove-movie','移除成片','trash-2','quiet-red small',id))}
 </div></section>`
}
export function moviesPage(){
 const list=S.data.renders,jobs=S.data.jobs,j=getTask(S.id)
 const featured=S.id?(movie(S.id)||movie(j?.result?.render)):list[0]
 const tasks=jobs.filter(x=>active(x)||x.id===j?.id||(['error','cancelled'].includes(x.status)&&!x.retried_by&&S.data.entries.some(e=>e.current_job===x.id)))
 return head('成片与任务','文件在本机生成。发布包包含视频、封面、字幕、文案、分镜和混音。',go('journal','查看复盘','chart-column'))+
 group(tasks.map(taskView).join('')+
 (featured?detail(featured):S.id&&!j?notice('当前账号找不到这版成片，可能已移除。请重新选择。','warn'):'')+
 (list.length?heading('全部版本',list.length)+`<div class="moviegrid">${list.map(r=>`<button class="movie-tile" data-act="go" data-val="movies/${r.id}"><span class="poster">${r.stale?icon('lock-keyhole',30):img(exportUrl(r.id,'cover'),r.title)}<span>${r.stale?'待复核':r.duration.toFixed(1)+'s'}</span></span><strong>${e(r.title)}</strong><small>${e(r.plan.date)} · ${e(r.plan.engine)}</small></button>`).join('')}</div>`:
 !tasks.length?empty('film','还没有成片','选择一条已补齐镜头的计划，确认口播和素材后开始剪辑。',go('week','查看计划','calendar-days','primary')):'')+
 (jobs.length?`<details class="box"><summary>全部制作任务 · ${jobs.length}</summary>${jobs.map(taskView).join('')}</details>`:''))
}
acts['cancel-task']=async id=>{await api('/api/jobs/'+id+'/cancel',{});await redraw()}
acts['retry-task']=async id=>{
 if(!confirm('用同一份确认资料重试失败的任务？'))return
 const task=await api('/api/jobs/'+id+'/retry',{confirmed:true})
 await redraw('movies',task.id)
}
acts['check-movie']=async id=>{
 const v=await accountCall('/renders/'+id+'/verify',{})
 notify('来源与 '+v.files.length+' 项交付文件摘要相符')
}
acts['copy-movie']=async id=>{
 const r=movie(id)
 const t=await approvedText(r)
 if(movie(id)?.handoff?.seal!==r.handoff.seal)throw Error('页面已切换，请重新核对。')
 await copyText(t)
}
acts['remove-movie']=async id=>{
 if(!confirm('移除本机成片和发布包？登记历史保留，已下载文件不变，原始素材不受影响。'))return
 await accountCall('/renders/'+id+'/remove',{confirmed:true})
 await redraw('movies','');notify('本机成片已移除')
}

