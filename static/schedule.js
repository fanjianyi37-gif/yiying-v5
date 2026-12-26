import {collect,summary} from './callsheet.js'
import {quick} from './start.js'
import {state as S,acts,forms,$,$$,e,a,C,book,topic,icon,btn,ib,tag,field,sel,check,row,two,group,head,heading,empty,hint,notice,block,pbtn,go,shortDate,weekday,after,modalForm,formFields,accountCall,notify,panel,close,navigate,path,redraw,refresh,terms,entry,product,item,goal,status,mode,iso,printShot,proof,names} from './desk.js'
const topicOpts=()=>Object.fromEntries(Object.values(book()).map(x=>[x.key,x.label]))
export const goodsOpts=()=>Object.fromEntries(S.data.products.map(g=>[g.id,item(g)]))
export function goodsForm(key,ids=[],role=null,main=''){
 const t=book()[key]
 if(!t.goods&&t.key!=='care')return ''
 const n=(t.key==='pair'&&role!==null&&role!==2)?1:(t.goods||1)
 const emptyOption=t.key==='care'?'不关联商品':role!==null?'请选择款色':'先排题，稍后关联'
 const options={'':emptyOption,...goodsOpts()}
 const pick=(k,label,id)=>sel(k,label,options,id||'',role!==null&&t.key!=='care'?'required':'')
 const parts=n===2?two(pick('p1','上衣',ids[0])+pick('p2','下装',ids[1])):pick('p1',t.key==='pair'?(role===0?'上衣':'下装'):'关联款色',ids[0])
 return group(parts+(n===2&&role===null?check('pair_ok','这两款允许在同一条视频里展示',ids.length===2)+sel('main_product','主推商品',{'':'暂不指定',...Object.fromEntries(ids.map(id=>[id,item(product(id))]))},main):'')+
 (!S.data.products.length?hint('请到账号资料添加款色。可以先创建计划，再选择商品。'):''),'compact')
}
function rangeLabel(first,last){return shortDate(first)+' — '+shortDate(last)}
export function weekPage(){
 const all=S.data.entries
 const first=/^\d{4}-\d{2}-\d{2}$/.test(S.id)&&!isNaN(Date.parse(S.id))?S.id:(a().demo_key==='try-lesson'?all[0]?.date:null)||all.find(x=>x.date>=iso())?.date||all.at(-1)?.date||iso()
 const last=after(first,6)
 S.visibleWeek={first,last,pid:a().id}
 const days=Array.from({length:7},(_,i)=>after(first,i))
 const list=all.filter(x=>x.date>=first&&x.date<=last)
 const goalCounts=Object.keys(C().goals).map(k=>[k,list.filter(x=>x.goal===k).length])
 function breakdown(label,values){
   const map=new Map()
   for(const value of values)map.set(value,(map.get(value)||0)+1)
   return '<details class="week-counts"><summary>'+e(label)+' · '+map.size+' 类</summary>'+Array.from(map,([key,n])=>'<div class="between count"><span>'+e(key)+'</span><strong>'+n+'</strong></div>').join('')+'</details>'
 }
 const repeats=list.filter(x=>x.repeat_of&&x.status==='draft')
 const ready=list.filter(x=>x.status==='draft'&&x.coverage.ready),done=list.filter(x=>x.status==='ready'&&!x.delivery_stale),stale=list.filter(x=>x.delivery_stale)
 const missing=list.filter(x=>x.status==='draft'&&!x.coverage.ready)
 const pending=collect(missing,book(),proof)
 const count=summary(pending)
 const batch=pending.length?hint(count.shoot?`${count.shoot} 组画面待找或待拍${count.shared?'，其中 '+count.shared+' 组涉及多个选题':''}。其余先选款、核实或回剪。`:'暂时不用急着拍，先核对下面的问题。')+
 pending.slice(0,3).map(g=>`<button class="need" data-act="calls" data-val="${first}/${g.kind}"><b>${e(g.label)} · ${e(g.title)}</b><small>${e(scope(g.rows[0].x))} · ${g.rows.length} 条选题</small></button>`).join('')+
 group(btn('calls','按画面查看','list-checks','full',first)+btn('export-tasks','保存补拍单','download','full',first),'compact'):hint(list.length?'这周暂无缺镜。画面和事实仍需要你核准。':'先安排选题，再按题目准备镜头。')
 const li=x=>{
   const cov=x.coverage
   let ph=cov.shots.find(r=>r.proof)?.proof,task=S.data.jobs.find(j=>j.id===x.current_job)
   const lines=x.status==='draft'&&!cov.ready?cov.needs.join(' · '):x.audience
   return `<div class="agenda-row ${x.date===iso()?'today':''}"><button class="row-link" data-act="go" data-val="edit/${x.id}">
   <span class="day"><strong>${e(weekday(x.date))}</strong><small>${e(x.date.slice(5).replace('-','/'))}</small></span>${printShot(ph,x.column,'thumb')}
   <span class="row-brief"><strong>${e(x.question||x.column)}</strong><small>${e(lines)}</small></span>
   <span class="badgepair">${goal(x)}${task&&['error','cancelled'].includes(task.status)?tag('待处理','warn'):status(x)}</span>
   <span class="at">${e(x.time)}${icon('chevron-right',15)}</span></button></div>`
 }
 const grid=days.map(d=>{
   const rows=list.filter(x=>x.date===d)
   return rows.length?rows.map(li).join(''):`<button class="idle-slot" data-act="new-entry" data-val="${d}"><span class="day"><strong>${weekday(d)}</strong><small>${d.slice(5).replace('-','/')}</small></span>${icon('plus',16)}添加选题</button>`
 }).join('')
 const side=`<aside class="stack week-aside">
 <div class="week-summary"><div class="between">${heading('本周目标')}${tag(list.length+' 条')}</div>
 <div class="goalbar">${goalCounts.map(([k,num])=>num?`<i class="${k}" style="flex:${num}"></i>`:'').join('')}</div>
 ${goalCounts.map(([k,num])=>`<div class="between count"><span><i class="dot ${k}"></i>${C().goals[k]}</span><strong>${num}</strong></div>`).join('')}
 ${list.length?breakdown('主要受众',list.map(x=>x.audience))+breakdown('呈现形式',list.map(x=>C().forms[x.form])):''}
 <hr><div class="between">${hint('已出片 '+done.length+' 条')}${hint('可写稿 '+ready.length+' 条')}</div></div>
 ${a().editorial?.ban_sales?notice('账号已禁止销售引导。选题、稿件和交付都要遵守。','soft','lock-keyhole'):''}
 ${repeats.length?notice(repeats.length+' 条计划复用了相同三镜。若要回答新问题，检查这段画面是否另有依据。','warn'):''}
 ${stale.length?notice(stale.length+' 条旧成片已停止交付。打开“待复核”选题，核对来源并建立修订。','warn'):''}
 ${block('补拍清单',batch,tag(missing.length+' 条',missing.length?'warn':'ok'))}
 ${a().demo?notice('演示空间只用本地示意素材和模拟数据，成片不用于真实发布。','soft','badge-info'):''}
 </aside>`
 const range=`<div class="between schedule-control"><div class="range">${ib('go','chevron-left','上七天','week/'+after(first,-7))}<input type="date" id="first-date" value="${first}" aria-label="计划起日" title="从指定日期查看七天"><b>${rangeLabel(first,last)}</b>${ib('go','chevron-right','下七天','week/'+after(first,7))}</div>${row(go('week/'+iso(),'今天','','small light')+btn('all-plans','全部计划','list-checks','small',first))}</div>`
 return head('运营计划','按账号排期。一个时刻保留一个有效选题，成片后仍可建立修订。',pbtn('week','创建七天计划','calendar-plus-2',first))+
 (a().demo_key==='try-lesson'&&a().demo?`<p class="quick-hint lesson-call"><b>练习路线</b>　按日期打开问题，点「按事实写稿」。前两题用同一段图示，分别看动作和感受。第三题有两种光线。第四题故意只选了试穿图示，看看为什么需要改选题材。图示、试穿者和回答均属虚构。</p>`:a().industry==='apparel'?quick():'')+
 (!all.length?`<section class="empty-plan">${icon('calendar-days',34)}<div>${heading('从第一周开始')}${hint('不用先上传素材。先决定给谁看、想讲什么，工作台会列出需要拍的三个镜头。')}</div>${btn('new-entry','先做一条','plus')}</section>`:'')+
 `<div class="split week-layout"><section class="box agenda">${range}${grid}</section>${side}</div>`
}
document.addEventListener('change',event=>{
 if(event.target.id==='first-date'&&event.target.value)navigate('week',event.target.value)
})
acts['all-plans']=()=>panel('全部计划',group(S.data.entries.map(x=>`<button class="minirow plain-btn" data-act="go" data-val="edit/${x.id}"><span>${e(x.date+' '+x.time)} · ${e(x.column)}</span>${status(x)}</button>`).join('')||hint('还没有计划')))
const scope=x=>x.products.length?names(x.products):topic(x).goods?'未选定具体款色':'不关联商品'
const grouped=first=>collect(S.data.entries.filter(x=>x.date>=first&&x.date<=after(first,6)),book(),proof)
const caption=r=>r.x.date.slice(5)+' '+r.x.time+' · '+mode(r.x)+' · '+(r.x.question||r.x.column)
const rule='同组只表示拍摄要求接近。先找原片，缺了再拍。每条单独核准用途、人物许可和事实。重复使用同一答案不算新内容。'
acts.calls=value=>{
 const [first,k]=value.split('/'),groups=grouped(first),s=summary(groups)
 const body=groups.map((g,i)=>`<article class="call-group" data-calls="${g.kind}"><div class="between"><b>${e(g.title)}</b>${tag(g.label+' · '+g.rows.length+' 条选题',g.kind==='shoot'?'info':'warn')}</div>
 ${hint(scope(g.rows[0].x))}
 ${g.rows.every(r=>r.why===g.rows[0].why)?hint(g.rows[0].why):''}
 ${g.rows.map(r=>`<div class="call-line"><span>${e(caption(r))}${g.rows.every(v=>v.why===g.rows[0].why)?'':`<small>${e(r.why)}</small>`}</span>${row(btn('go','看选题','arrow-up-right','small','edit/'+r.x.id)+(r.part==null?'':btn('chooseFile','选素材','image-plus','small',r.x.id+'/'+r.part)))}</div>`).join('')}</article>`).join('')
 panel('本周补拍清单',group(heading(s.n+' 条选题 · '+s.shoot+' 组待找画面')+hint(rule)+row(btn('export-tasks','保存清单','download','primary',first))+body),{wide:true})
 if(k&&groups.some(g=>g.kind===k))$('#panel [data-calls="'+k+'"]')?.scrollIntoView({block:'center'})
}
acts['export-tasks']=first=>{
 const lines=[a().name+' · 七天补拍清单',first+' — '+after(first,6),'']
 lines.push('按画面准备',rule,'')
 for(const g of grouped(first)){
   lines.push('['+g.label+'] '+g.title+'　'+scope(g.rows[0].x)+'　涉及 '+g.rows.length+' 条选题')
   for(const r of g.rows)lines.push('  □ '+caption(r)+'　'+r.why)
   lines.push('')
 }
 lines.push('逐条核对','')
 for(const x of S.data.entries.filter(x=>x.date>=first&&x.date<=after(first,6)&&x.status==='draft'&&!x.coverage.ready)){
   lines.push(x.date+' '+x.time+'  '+x.column+'  '+x.audience,names(x.products))
   for(const s of x.coverage.shots){
     const q=proof(s.proof);lines.push('  '+(q?'[片段已核] ':'[待选或待拍] ')+(s.index+1)+' '+s.role+(q?' · '+q.view:''))
   }
   if(x.question)lines.push('原问题　'+x.question)
   if(x.coverage.inquiry?.advice)lines.push('优先处理　'+x.coverage.inquiry.advice)
   if(x.coverage.points?.length)lines.push('本题要点　'+x.coverage.points.join('、'))
   for(const point of x.coverage.gaps||[])lines.push('  [待核] '+point)
   if(x.sales_blocked||x.no_pitch||x.goal!=='convert')lines.push('禁止销售引导。原声和画面中的文字也请核对。')
   lines.push(topic(x).hint,x.brief,'')
 }
 const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\n')],{type:'text/plain'}))
 const link=document.createElement('a');link.href=url;link.download='补拍清单-'+first+'.txt';link.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
}
acts.week=first=>{
 let start=first||iso(),conflicts=S.data.entries.filter(x=>x.time===a().time).map(x=>x.date)
 while(conflicts.some(d=>d>=start&&d<=after(start,6)))start=after(start,1)
 const pref=a().editorial||{},target=book()[pref.focus]
 const proposal=target?notice('常驻要求建议'+(pref.exclusive?'整周只讲':'第一条优先讲')+'「'+target.label+'」。'+(pref.exclusive?'请为每天准备不同的故事或镜头。':'可在下方调整。')):pref.ambiguous?hint('常驻要求涉及多个题材，请手动选择本周重点。'):''
 panel('创建七天计划',modalForm('week',
 proposal+(pref.exclusive?check('mix','仅这周改用其他题材和配比，仍遵守账号禁销要求。'):'')+
 two(field('start','第一天',start,'',0,'date','required')+field('time','每日安排时刻',a().time,'',0,'time','required'))+
 `<div class="subbox stack compact"><div class="between"><b>目标配比</b><span id="total">合计 7 条</span></div><div class="g3">${Object.entries(C().goals).map(([k,v])=>field(k,v,pref.exclusive?(k===target.goal?7:0):k==='life'?3:2,'',0,'number','min="0" max="7" required')).join('')}</div></div>`+
 sel('focus','第一条优先做',{'':'按行业顺序',...topicOpts()},pref.focus||'')+
 (a().industry==='apparel'?sel('channel','渠道',{'':'按题材选择',store:'实体门店',shop:'服饰电商'},''):'')+
 field('audience','这周主要写给谁',a().audience,'留空采用各题材默认受众',75)+field('brief','本周创作要求','','例如，留意镜头中的手部动作，不报价格。',300,'area2')+
 (pref.ban_sales?notice('整个账号禁止销售引导。此限制也适用于商业题材。','soft','lock-keyhole'):check('no_pitch','本周所有选题禁止销售引导，包括试穿和商品细节。'))+
 hint('目标配比决定选题。自由文字传给 AI 编导，规则稿以已核事实为准。生成后可逐条改题、调时间和选商品。'),'创建七条选题'))
 $('#panel form').addEventListener('input',ev=>{
   const f=ev.currentTarget
   if(ev.target.name==='mix'){
     const mixed=f.elements.mix.checked
     for(const k of ['life','learn','convert'])f.elements[k].value=mixed?(k==='life'?3:2):(k===target.goal?7:0)
     f.elements.focus.value=mixed?'':pref.focus
   }
   const counts=formFields(f)
   const sum=['life','learn','convert'].reduce((m,k)=>m+Number(counts[k]),0)
   $('#total').textContent=sum===7?'合计 7 条':'合计 '+sum+' 条，应为 7 条'
   $('#total').className=sum===7?'':'red'
 })
}
forms.week=async data=>{
 const {life,learn,convert,...spec}=data
 const made=await accountCall('/week',{...spec,mix:!!spec.mix,no_pitch:!!spec.no_pitch,version:a().version,counts:{life,learn,convert}})
 await redraw('week',made[0].date);notify('已创建七天计划')
}
function goalFields(t,x={}){
 let goals=t.goal==='convert'?C().goals:{life:C().goals.life,learn:C().goals.learn}
 return two(sel('goal','创作目标',goals,x.goal||t.goal)+'<div id="metrics">'+metricSelect(x.goal||t.goal,x.metric||t.metric)+'</div>')
}
function metricSelect(k,v){
 return sel('metric','主指标',Object.fromEntries(C().valid_metrics[k].map(m=>[m,C().metrics[m]])),v)
}
function topicFields(t,x={}){
 return group(field('column','栏目名',x.column||t.label,'同题材下自定义栏目名',32)+
 (x.id?check('new_column','把新名称作为另一个栏目统计。未选时只改名，延续原栏目。'):'')+
 goalFields(t,x)+two(sel('form','呈现形式',C().forms,x.form||t.form)+(a().industry==='apparel'?sel('channel','经营渠道',{store:'实体门店',shop:'服饰电商'},x.channel||(t.key==='details'?'shop':'store')):field('channel','经营渠道','本地','',0,'text','disabled')))+
 field('audience','主要受众',x.audience||a().audience||t.who,'',75)+goodsForm(t.key,x.products,null,x.main_product)+
 hint('所需镜头 · '+t.roles.join('  /  ')))
}
function showEntry(x,date){
 const t=x?topic(x):book()[a().editorial?.focus]||Object.values(book())[0]
 const req=(x?.manual?.locked?.length||x?.selected&&Object.keys(x.selected).length)?notice('换题时会解绑旧镜头和旧标题锁，旧稿可在版本里查看。','warn'):''
 panel(x?'编辑选题':'添加选题',modalForm('entry',
 `<input type="hidden" name="id" value="${e(x?.id)}">`+
 two(field('date','日期',x?.date||date||iso(),'',0,'date','required')+field('time','时刻',x?.time||a().time,'',0,'time','required'))+
 sel('topic','内容题材',topicOpts(),t.key)+`<div id="topic-data">${topicFields(t,x||{})}</div>`+
 (a().industry==='apparel'?field('question','这条想回答的问题（选填）',x?.question,'例如，抬手后袖口到哪里？一次只问一件事。',180,'area2'):'')+
 field('brief','编导要求',x?.brief,'例如，必讲「侧缝旁的洗标」',330,'area2')+
 hint('用 必讲「短语」 指定最多 24 字。该短语要在同一镜的事实和口播中出现。其他要求请逐句核对。')+
 check('no_pitch','此条禁止销售引导，连同标题、简介、话题和搜索词一起检查。',x?.no_pitch)+
 hint('记录生活和分享经验默认禁用销售引导。勾选后，商业转化题也会禁用。')+
 field('ending','指定最后一句',x?.ending,'填写后，末句一字不改',46)+
 check('ending_lock','不额外追加结尾。指定末句留空时，不会自动添加营销话术。',x?.ending_lock)+req,'保存选题',x?btn('drop','移除草稿','trash-2','quiet-red',x.id):''))
 $('#panel form').addEventListener('change',ev=>{
   const el=ev.target
   if(el.name==='topic')$('#topic-data').innerHTML=topicFields(book()[el.value],x?.topic===el.value?x:{})
   if(el.name==='goal')$('#metrics').innerHTML=metricSelect(el.value)
   if(['p1','p2'].includes(el.name)&&$('#panel [name="pair_ok"]')){
     const f=el.form;f.elements.pair_ok.checked=false
     f.elements.main_product.innerHTML='<option value="">暂不指定</option>'+[f.elements.p1.value,f.elements.p2.value].filter(Boolean).map(id=>'<option value="'+e(id)+'">'+e(item(product(id)))+'</option>').join('')
   }
 })
}
acts['new-entry']=d=>showEntry(null,d)
acts['change-entry']=id=>showEntry(entry(id))
forms.entry=async raw=>{
 let {id,p1,p2,pair_ok,ending_lock,new_column,...data}=raw
 const x=entry(id);let diff=x&&x.topic!==data.topic
 if(diff&&x.manual&&Object.keys(x.manual).length&&!confirm('换题会解绑手写字段和镜头。旧版仍会保留，确定换题？'))return
 const out=await accountCall('/entries'+(id?'/'+id:''),{...data,no_pitch:!!data.no_pitch,products:[p1,p2].filter(Boolean),pair_ok:!!pair_ok,ending_lock:!!ending_lock,new_column:!!new_column,reset_manual:!!diff,version:x?.version},x?'PUT':'POST')
 await redraw('edit',out.id);notify('选题已保存')
}
acts.drop=async id=>{
 let x=entry(id)
 if(!confirm('移除「'+x.column+'」？只移出草稿排期，素材和旧成片保留。'))return
 await accountCall('/entries/'+id,{version:x.version,confirmed:true},'DELETE')
 await redraw('week',x.date)
}
acts.revise=async id=>{
 let x=entry(id)
 if(!confirm('保留已制作的版本，并把这个时段重新打开为草稿？'))return
 let d=await accountCall('/entries/'+id+'/revision',{version:x.version})
 await redraw('edit',d.id);notify('已建修订版')
}
acts.history=async id=>{
 const h=await accountCall('/entries/'+id+'/history'),x=entry(id)
 panel('版本与候选',group(heading('改动记录',h.versions.length)+
 (h.versions.map(z=>`<div class="subbox"><b>第 ${z.previous.version} 版 · ${e(z.previous.column)}</b>${z.previous.question?`<p>${e(z.previous.question)}</p>`:''}${hint(z.reason+' · '+z.created)}${terms(z.previous)}${hint(z.previous.brief||z.previous.audience)}</div>`).join('')||hint('还没有改动记录。'))+
 heading('候选稿',h.candidates.length)+h.candidates.map(d=>`<div class="subbox"><div class="between"><b>${e(d.fields.title)}</b>${tag({ai:'本机 AI',rule:'规则',own:'自写'}[d.method])}</div>${hint('选题 v'+d.entry_version+' · 稿件 v'+d.version+' · '+d.updated)}<p>${e(d.lines.join(' / '))}</p>
 ${d.entry_version===x.version&&x.status==='draft'?btn('see-candidate','打开候选','arrow-right','small',d.id):''}</div>`).join('')))
}

