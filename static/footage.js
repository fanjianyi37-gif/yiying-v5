import {state as S,acts,forms,$,$$,e,a,C,book,topic,icon,btn,ib,tag,field,sel,check,row,two,group,head,heading,empty,hint,notice,block,pbtn,go,modalForm,formFields,accountCall,notify,panel,close,setBusy,navigate,redraw,refresh,entry,asset,proof,product,item,thumb,mb,img,fd,playRange,names,api} from './desk.js'
import {folderInput,folderBusy,selectionGuard} from './folders.js'
import {goodsForm} from './schedule.js'
import {conditions,technical} from './conditions.js'
const formats='.jpg,.jpeg,.png,.webp,.heic,.heif,.avif,.bmp,.mp4,.mov,.m4v,.webm,.mkv,.avi'
const attached=f=>S.data.proofs.filter(q=>q.asset===f.id)
const label=q=>book()[q.topic].label+' · '+book()[q.topic].roles[q.role]
const assetMeta=f=>f.width+'×'+f.height+' · '+(f.type==='video'?f.duration.toFixed(2)+' 秒 · '+(f.audio?'有原声':'无原声'):'静态图片')+' · '+mb(f.size)+(f.black_ranges?.length?' · 已排除黑屏 '+f.black_ranges.map(([l,r])=>l+'–'+r+' 秒').join('、'):'')
const allowed=(f,q)=>f.enabled&&q.enabled&&q.rights&&q.asset_version===f.review_revision
const status=(f,qty)=>f.enabled?(qty?tag(qty+' 段已核','ok'):tag('未核准','warn')):tag('已停用','bad')
export function media(f,shot=0,range=null){
 const s=range||f.shots[shot]
 return f.type==='video'?`<video class="preview" controls playsinline preload="metadata" src="/media/${f.id}/original#t=${s.start},${s.end}" poster="${thumb(f.id,shot)}"></video>`:img('/media/'+f.id+'/original',f.name,'preview')
}
function assetCard(f,hit=null){
 const qs=attached(f).filter(q=>allowed(f,q)),q=hit||qs[0],alt=hit?hit.fact:q?.view||f.name
 const summary=hit?'片段 '+(hit.shot+1)+(hit.end?' · '+hit.start+'–'+hit.end+' 秒':''):q?label(q):'等待确认镜头与事实'
 return `<article class="asset-tile" data-file="${f.id}" data-hit="${hit?.id||''}" data-approved="${f.enabled?(qs.length?'yes':'no'):'off'}">
 <button class="asset-picture" data-act="${hit?'source':'asset'}" data-val="${hit?.id||f.id}">${img(thumb(f.id,hit?.shot??0),alt)}<span>${status(f,qs.length)}</span>
 <b>${f.type==='video'?icon('video',15)+' '+f.duration.toFixed(1)+'s':icon('image',15)}</b></button>
 <div class="asset-about"><div><b title="${e(alt)}"${hit?' style="white-space:normal;overflow-wrap:anywhere"':''}>${e(alt)}</b><small>${e(summary)}</small></div>
 ${f.enabled?ib('verify-shot','badge-check','核准片段',f.id):ib('asset','eye','查看素材',f.id)}</div></article>`
}
const uploadInput=()=>`<input hidden id="local-upload" type="file" accept="${formats}" multiple>`
export function libraryPage(){
 const data=S.data.assets
 return head('素材与授权','原件留在本机。核准后只用于指定账号、镜位、款色和用途。',btn('folder','选择文件夹','folder-open')+pbtn('upload','导入素材','upload'))+
 `<div class="file-drop" id="drop">${icon('image-plus',22)}<span>将图片、视频或文件夹拖到这里  <small>单份最多 750 MB</small></span>${uploadInput()}</div>`+
 (data.length?`<div class="between filters"><label>${icon('search',18)}<input type="search" id="search-files" aria-label="搜索素材" placeholder="款号、颜色、事件、镜头或事实"></label>
 ${row(`<small id="match-count">${data.length} 份</small><select id="filter-files" aria-label="筛选核准状态"><option value="">全部状态</option><option value="no">未核准</option><option value="yes">已有核准</option><option value="off">已停用</option></select>`)}</div>
 <div id="assets" class="tiles">${data.map(f=>assetCard(f)).join('')}</div>`:empty('camera','先想好要拍什么','没有素材也可以安排选题，工作台会列出三个需要的镜头。',go('week','查看运营计划','calendar-days')))
}
function filter(){
 let n=0,query=$('#search-files').value.trim().toLowerCase(),key=$('#filter-files').value
 const files=new Map(S.data.assets.map(f=>[f.id,f])),hits=new Map()
 if(query)for(const q of S.data.proofs){
   const f=files.get(q.asset)
   if(f&&allowed(f,q)&&!hits.has(f.id)&&[label(q),q.view,q.fact,q.reference,q.event,q.check?.take,q.check?.size,...q.products.map(id=>{const g=product(id);return g?[g.name,g.sku,g.color].join(' '):''})].filter(Boolean).some(s=>s.toLowerCase().includes(query)))hits.set(f.id,q)
 }
 for(const el of $$('.asset-tile')){
   const f=files.get(el.dataset.file),hit=hits.get(f.id)
   el.hidden=!!((key&&el.dataset.approved!==key)||(query&&!hit&&!f.name.toLowerCase().includes(query)))
   if(el.hidden)continue
   if(el.dataset.hit!==(hit?.id||''))el.outerHTML=assetCard(f,hit)
   n++
 }
 $('#match-count').textContent=n+' 份'
}
document.addEventListener('input',ev=>{if(['search-files','filter-files'].includes(ev.target.id))filter()})
for(const key of ['dragover','dragleave','drop'])document.addEventListener(key,ev=>{
 const box=ev.target.closest('#drop')
 if(!box)return
 ev.preventDefault();box.classList.toggle('over',key==='dragover')
 if(key==='drop'&&!S.busy&&!importing&&!$('#panel').open)accountFolder(ev.dataTransfer)
})
let importing=false
function accountSelection(){
 const id=a().id, serial=S.serial
 return selectionGuard(()=>S.data?.account?.id===id && S.serial===serial)
}
function accountFolder(dt){
 if(importing||S.page!=='library')return
 const valid=accountSelection(),id=a().id,state='/api/accounts/'+id
 folderInput({id,valid,label:a().name+' · 账号素材',audio:false,state,upload:state+'/import',
  ordinary:files=>loadFiles(files,'',valid),notify:message=>notify(message,true),
  refresh:async()=>{const current=await api(state);if(valid()){S.data=current;await redraw()}}
 },dt)
}
acts.folder=()=>accountFolder()
async function loadFiles(files,ctx,valid=accountSelection()){
 if(!valid()||importing||folderBusy()||!files?.length)return
 importing=true
 const results=[],errors=[],pid=a().id
 try{
 for(const [i,file] of files.entries()){
   if(!valid())break
   setBusy(true,'检查素材 '+(i+1)+' / '+files.length+' · '+file.name)
   try{
     if(file.size>750*1024*1024)throw Error('超过 750 MB')
     results.push(await api('/api/accounts/'+pid+'/import',fd(file)))
   }catch(err){errors.push(file.name+' · '+err.message)}
 }
 if(!valid())return
 const current=await api('/api/accounts/'+pid)
 if(!valid())return
 S.data=current
 if(ctx&&results.length){
    authorize(results[0].asset.id,...ctx.split('/'))
 }else await redraw()
 if(S.data?.account?.id!==pid)return
 if(errors.length)notify(errors.join('；'),true)
 if(results.length)notify('已读取 '+results.length+' 份，含已有素材 '+results.filter(r=>r.duplicate).length+' 份')
 }finally{importing=false;setBusy(false)}
}
acts.upload=ctx=>{
 if(folderBusy()||importing)return
 const valid=accountSelection()
 const input=document.createElement('input')
 input.type='file';input.accept=formats;input.multiple=!ctx
 input.onchange=()=>loadFiles([...input.files],ctx,valid).catch(e=>{if(valid())notify(e.message,true)})
 input.click()
}
function proofDetail(q,full=false){
 return `<div class="subbox">
 <div class="between"><b>${e(label(q))}</b>${q.enabled?tag('已核','ok'):tag('已撤销','bad')}</div>
 ${hint((q.end?q.start+' – '+q.end+' 秒 · ':'')+C().sources[q.source]+' · '+C().use[q.use]+' · '+C().people[q.person])}
 <p>${e(q.fact)}</p>${hint(names(q.products)+' · '+(q.reference||'无补充出处'))}
 ${q.enabled&&full?row(btn('withdraw','撤销这段核准','circle-x','quiet-red small',q.id),'right'):''}</div>`
}
acts.asset=id=>{
 const f=asset(id),qs=attached(f)
 panel('素材详情',`<div class="preview-layout"><div>${media(f,0,{start:0,end:f.duration})}</div><div class="stack compact">
 ${heading(f.name)}${hint(assetMeta(f))}${row((f.enabled?pbtn('verify-shot','核准新片段','plus',id):'')+btn('disable',f.enabled?'停用原件':'重新启用',f.enabled?'eye-off':'eye','',id))}
 ${qs.length?qs.map(q=>proofDetail(q,true)).join(''):hint('还没有核准记录。')}${hint('文件摘要 '+f.sha)}</div></div>`,{wide:true})
}
acts.source=id=>{
 const q=proof(id),f=asset(q.asset)
 panel('核对原镜头',`<div class="preview-layout"><div>${media(f,q.shot,q)}</div>${group(heading(q.view)+hint(f.name+' · '+assetMeta(f))+proofDetail(q,true)+btn('asset','查看整份原片','film','',f.id))}</div>`,{wide:true})
 playRange($('#panel video'),q.start,q.end)
}
acts.withdraw=async id=>{
 const q=proof(id)
 if(!confirm('这段及重叠时段的授权将失效，相关成片会停止交付。已导出的文件不会被收回。确定撤销？'))return
 const x=await accountCall('/proofs/'+q.id+'/withdraw',{version:q.version})
 await redraw();notify('已撤销 '+x.revoked.length+' 份核准')
}
acts.disable=async id=>{
 const f=asset(id)
 if(!confirm(f.enabled?'停用并撤销这份素材的所有核准？相关成片会停止交付。':'重新启用素材后，需要再次核对许可和事实。继续吗？'))return
 await accountCall('/assets/'+id+'/'+(f.enabled?'withdraw':'enable'),{confirmed:true})
 await redraw();notify(f.enabled?'原件已停用':'已启用，等待核准')
}
acts.chooseFile=ctx=>{
 const [eid,i]=ctx.split('/'),x=entry(eid)
 panel('补齐第 '+(+i+1)+' 镜',group(heading(topic(x).roles[i])+hint(topic(x).hint||'选择这一步能看清的图片或视频。')+
 pbtn('upload','导入一份新素材','upload',ctx)+heading('或选择本账号已有素材')+
 `<div class="picker">${S.data.assets.filter(f=>f.enabled).map(f=>`<button type="button" data-act="verify-shot" data-val="${f.id}/${ctx}">${img(thumb(f.id),f.name)}<span>${e(f.name)}</span></button>`).join('')}</div>`),{wide:true})
}
acts['verify-shot']=v=>authorize(...v.split('/'))
function authorize(aid,eid='',position='0'){
 const f=asset(aid),x=entry(eid),k=x?.topic||Object.keys(book())[0]
 const current=book()[k]
 const shots=f.shots.map((s,i)=>[i,'片段 '+(i+1)+(f.type==='video'?' · '+s.start+' – '+s.end+' 秒':'')])
 const roles=t=>sel('role','镜头位置',Object.fromEntries(t.roles.map((v,i)=>[i,(i+1)+' · '+v])),position)
 const proofConditions=(key,role)=>conditions(key,role,x)+(key==='light'&&role>0?hint('对准布料覆盖内搭的同一部位，避开敞开的衣襟。保持机位和曝光不变，分别拍顺光和逆光。写稿和出片时会抽查两段是否过于相似，光向与实际透度仍需你看原片核实。'):'')
 const items=(key,role)=>{
   let ids=x?.topic===key?x.products:[]
   if(key==='pair'&&role<2)ids=ids.slice(role,role+1)
   return goodsForm(key,ids,role)
 }
 const sources={...C().sources};if(!a().demo)delete sources.demo
 const t=f.shots[0],body=`<div class="preview-layout">
 <div class="sticky-preview"><div id="raw-preview">${media(f)}</div>${hint(f.name+' · '+assetMeta(f))}${f.type==='video'?btn('range','从所填起点播放','play','full'):''}</div>
 <div class="stack compact"><input type="hidden" name="asset" value="${f.id}"><input type="hidden" name="entry" value="${e(eid)}">
 ${sel('shot','检测片段',Object.fromEntries(shots),0)}
 ${f.type==='video'?two(field('start','起点 / 秒',t.start,'',0,'number','step="0.001" min="0" required')+field('end','终点 / 秒',t.end,'',0,'number','step="0.001" required')):''}
 ${sel('topic','允许使用的题材',Object.fromEntries(Object.values(book()).map(u=>[u.key,u.label])),k)}
 <div id="role">${roles(current)}</div><div id="goods">${items(k,+position)}</div>
 <div id="rolehint">${hint(current.hint)}</div>
 ${field('view','镜头里能看到什么','','只写看得见的物体、场景、颜色',86,'area2','required')}
 ${row(btn('frames',f.type==='video'?'看首中尾三帧':'查看取样','images','small',f.id)+(S.home.vision?btn('vision','本机 AI 观察','scan-eye','small',f.id):hint('未加载模型，可手填。')))}
 <div id="vision-suggestion" hidden></div><div id="conditions">${proofConditions(k,+position)}</div>
 ${field('fact','这一镜能说的事实','','例如，今天把木架移到了窗边。',62,'area2','required')}
 ${sel('source','事实来源',sources,a().demo?'demo':'visible')}
 ${field('reference','出处或许可记录','','可填写标签位置、授权记录编号等。不要填私密联系方式。',100)}
 ${sel('use','授权用途',C().use,x?.goal==='convert'?'commercial':'neutral')}
 ${sel('person','出镜情况',{'':'请确认出镜情况',...C().people},'','required')}
 ${check('consent','出镜者与来访者已同意使用画面、声音及相关经历')}
 ${f.type==='video'?check('motion','在这段时间内能清楚看到所述动作'):''}
 ${check('rights','已取得该段画面及声音在此用途下的许可',false,true)}
 ${check('verified','已查看此段，核准可说事实、动作、可见对象和商品款色',false,true)}
 </div></div>`
 panel('逐段核准',modalForm('proof',body,'保存片段核准'),{wide:true})
 const form=$('#panel form')
 form.addEventListener('change',ev=>{
   const raw=formFields(form)
   if(ev.target.name==='shot'){
     let r=f.shots[+raw.shot]
     if(f.type==='video'){form.elements.start.value=r.start;form.elements.end.value=r.end}
     $('#raw-preview').innerHTML=media(f,+raw.shot)
     $('#vision-suggestion').hidden=true;form.elements.view.value=''
   }
   if(ev.target.name==='topic'){
     $('#role').innerHTML=roles(book()[raw.topic]);$('#rolehint').innerHTML=hint(book()[raw.topic].hint)
   }
   if(['role','topic'].includes(ev.target.name))$('#goods').innerHTML=items(raw.topic,+form.elements.role.value)
   if(['role','topic','shot'].includes(ev.target.name))$('#conditions').innerHTML=proofConditions(raw.topic,+form.elements.role.value)
   if(['start','end','shot'].includes(ev.target.name))$('#vision-suggestion').hidden=true
   if(!['consent','rights','verified','motion'].includes(ev.target.name)){
     form.elements.verified.checked=false
     if(['shot','start','end','use','person','p1','p2','role','topic'].includes(ev.target.name))form.elements.rights.checked=false
   }
 })
}
acts.range=()=>{
 const raw=formFields($('#panel form')),f=asset(raw.asset)
 const start=+raw.start,end=+raw.end,s=f.shots[raw.shot]
 if(!(start>=s.start&&end<=s.end&&end>start))throw Error('请输入片段内的起止秒数')
 $('#raw-preview').innerHTML=media(f,+raw.shot,{start,end})
 let v=$('#raw-preview video')
 playRange(v,start,end);v.play().catch(()=>notify('请在画面中点击播放',true))
}
acts['use-vision']=s=>{const f=$('#panel form');f.elements.view.value=s.slice(0,86);f.elements.verified.checked=false;S.modalDirty=true;$('#vision-suggestion').hidden=true}
forms.proof=async data=>{
 const {p1,p2,entry:eid,...row}=technical(data)
 const ids=[p1,p2].filter(Boolean),f=asset(data.asset)
 for(const k of ['verified','rights','consent','motion'])row[k]=!!data[k]
 const q=await accountCall('/proofs',{...row,products:ids,product_versions:ids.map(id=>product(id).version),asset_version:f.review_revision})
 if(eid){
   const x=entry(eid)
   if(x.topic===q.topic){
     try{await accountCall('/entries/'+eid,{version:x.version,selected:{...x.selected,[q.role]:q.id}},'PUT')}
     catch(err){await redraw('edit',eid);notify('片段已核准。未能绑定到选题，'+err.message,true);return}
   }
 }
 await redraw();notify('片段已核准')
}

