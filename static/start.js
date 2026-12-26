import {state as S,acts,forms,$,e,a,book,icon,btn,field,sel,check,row,two,hint,modalForm,accountCall,api,notify,panel,navigate,redraw,item,entry,iso,after} from './desk.js'
const sky={
    consult:['回答试穿问题','袖口到哪、是否勒手、逆光透度','scan-eye'],
    story:['讲店里的一件事','店主、来访、日常和经营记录','notebook-pen'],
    show:['展示一件衣服','款色、细节或门店试穿','shirt']
}
export const quick=(home=false)=>`<div class="quick-start ${home?'start-home':''}" aria-label="选择创作方式">${Object.entries(sky).map(([k,[t,desc,i]])=>`<button class="starter" data-act="${home?'home-route':'guided'}" data-val="${k}"><span class="starter-ico">${icon(i,22)}</span><span><b>${t}</b><small>${desc}</small></span>${icon('chevron-right',15)}</button>`).join('')}</div>`
const topics={
    consult:[['try','抬手后袖口到哪里？'],['try','抬手时会不会勒手？'],['light','逆光时能看见里面的背心吗？']],
    story:[['founder','主理人介绍'],['history','创业故事'],['routine','门店日常'],['customer','来访故事'],['care','洗护知识'],['record','经营记录']],
    show:[['details','讲解商品细节'],['try','展示试穿动作']]
}
let pending=''
acts['home-route']=kind=>{
 const shops=S.home.accounts.filter(v=>v.industry==='apparel')
 panel('选择服装店',`<div class="stack compact"><h2>${sky[kind][0]}</h2>
 ${shops.map(p=>btn('choose-start',p.name+(p.demo?' · 演示':'')+'　'+p.id.slice(-4),'shirt','',kind+'/'+p.id)).join('')}
 ${shops.some(p=>p.demo_key==='apparel')?'':btn('choose-start','用南桥试衣间练习','sparkles','primary',kind+'/demo')}
 ${kind==='consult'?btn('lesson','打开试穿练习室 · 四道题','scan-eye','',''):''}
 ${btn('create-start','新建服装店','plus','light',kind)}${hint('每个账号独立保存。演示画面只能用于练习。')}</div>`)
}
acts['choose-start']=async val=>{
 const [kind,pid]=val.split('/')
 const p=pid==='demo'?await api('/api/accounts/examples/apparel',{}):{id:pid}
 pending=kind
 await navigate('week','',p.id,true)
}
acts['create-start']=kind=>{
 acts['new-account']()
 const form=$('#panel form')
 form.dataset.guided=kind
 const industry=form.elements.industry
 if(industry){industry.value='apparel';industry.disabled=true}
}
export function nextStart(kind){pending=kind}
export function openPending(){
 if(!pending)return
 const k=pending;pending=''
 if(S.data?.account.industry==='apparel'&&S.page==='week')acts.guided(k)
}
function slot(){
 const busy=new Set(S.data.entries.filter(x=>x.date===iso()).map(x=>x.time))
 const [h,m]=a().time.split(':').map(Number)
 for(let i=0;i<1440;i++){
   const n=(h*60+m+i*30+Math.floor(i/48))%1440
   const v=String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')
   if(!busy.has(v))return v
 }
 return '19:30'
}
const tips={
  sleeve:'先看同一件试穿的正面，再看手腕和袖口全程，最后看细节。动作完成后多留两秒。',
  comfort:'这次穿的人怎么说？需要本人确认的原话和抬手画面，不能从视频猜感受。',
  light:'同一内搭和试穿尺码，机位不动并锁定曝光。各拍一段顺光和逆光。',
  story:'只讲确有其事的一个细节。不要求选商品，也不自动帮你推销。',
  show:'先选款色再找素材。想做同一款的两种版本，也可从单品工作台开始。'
}
acts.guided=val=>{
 const [kind,ref,preferred]=val.split('/')
 const origin=ref?entry(ref):null
 if(!topics[kind]||ref&&!origin)throw Error('找不到原问题，请回到计划。')
 const list=topics[kind].filter(([key])=>book()[key])
 const choice=kind==='consult'?'顾客想判断什么':'想做哪一种'
 const idx=Math.max(0,list.findIndex(t=>t[0]===preferred))
 const id=origin?.products?.[0]||''
 const goods={'':'先列拍摄单，稍后选款',...Object.fromEntries(S.data.products.map(x=>[x.id,item(x)]))}
 panel(sky[kind][0],modalForm('guided',
 `<input type="hidden" name="kind" value="${kind}"><input type="hidden" name="origin" value="${esc(ref)}">`+
 (origin?`<div class="need-note">原题「${e(origin.question||origin.column)}」仍然保留。新题单独排期，不计入原题完成。</div>`:'')+
 sel('pick',choice,Object.fromEntries(list.map((t,i)=>[i,t[1]])),String(idx))+
 (kind==='consult'?field('question','用自己的话提问',list[idx][1],'请一次只问一件事',180,'area2','required'):field('brief',kind==='story'?'今天想讲的事（选填）':'这件衣服要看哪里（选填）','','一句话就行，事实和画面在下一步核准。',156,'area2'))+
 '<p class="quick-hint" id="qTip"></p>'+
 (kind==='story'?'':two(sel('product','关联款色',goods,id)+sel('channel','用在哪儿',{store:'线下门店',shop:'服饰电商'},kind==='show'||list[idx][0]==='light'?'shop':'store')))+
 two(field('date','排期日期',iso(),'',0,'date','required')+field('time','时间',slot(),'',0,'time','required'))+
 (origin?check('change_ok','同意另建这条内容，原题留在计划中',false,true):'')+hint('这里只安排内容，不会发布。'),'查看三镜拍摄单'))
 const f=$('#panel form')
 const update=(changed=false)=>{
    const j=Number(f.elements.pick.value)
    if(kind==='consult'&&changed){f.elements.question.value=list[j][1];f.elements.channel.value=j===2?'shop':'store'}
    $('#qTip').textContent=tips[kind==='consult'?['sleeve','comfort','light'][j]:kind]
 }
 f.elements.pick.onchange=()=>update(true);update()
}
function esc(s){return e(s||'')}
forms.guided=async data=>{
 const kind=data.kind,t=topics[kind].filter(([key])=>book()[key])[Number(data.pick)]
 let key=t[0]
 if(kind==='consult'&&/逆光|顺光|透度|透不透|内搭|透光|会不会透/.test(data.question))key='light'
 const origin=data.origin?entry(data.origin):null
 if(data.origin&&!origin)throw Error('原题已变更，请刷新。')
 const body={date:data.date,time:data.time,topic:key,products:data.product?[data.product]:[],channel:data.channel||'store',question:data.question||'',brief:data.brief||''}
 if(kind==='story')body.no_pitch=true
 if(origin)Object.assign(body,{origin_id:origin.id,origin_version:origin.version,change_ok:!!data.change_ok})
 const result=await accountCall('/entries',body)
 await redraw('edit',result.id);notify('拍摄单已保存')
}
export function questionStatus(x){
 const p=x.coverage.inquiry
 if(!p||a().industry!=='apparel')return ''
 const msg=p.advice||p.answer
 const title=({ready:'已有依据',reshoot:'需要补拍',trim:'请先回剪',verify:'待核事实',repeat:'本周已有相同内容'})[p.action]||'待确认'
 const head=x.question||p.question
 if(!msg&&!head)return ''
 const primary=p.action==='ready'
 return `<div class="ask-card ${primary?'ok':''}"><strong>${e(title)}　${e(head||p.label)}</strong><p>${e(msg||'逐段检查画面和事实。')}</p>
 ${x.origin_id?btn('original','回看原题','arrow-left','small light',x.id):''}
 ${!primary&&x.status==='draft'&&x.products.length?row((p.kind==='light'&&x.topic!=='light'?btn('guided','另排光线对照','plus','small','consult/'+x.id+'/light'):'')+btn('guided','另做普通展示','shirt','small','show/'+x.id)+btn('guided','另讲一件店里的事','notebook-pen','small','story/'+x.id)):''}</div>`
}


acts.original=async id=>{
 const x=entry(id),source=entry(x.origin_id)
 if(source&&source.version===x.origin_version)return navigate('edit',source.id)
 let frozen=x.origin_summary
 if(!frozen&&source){
    const history=await accountCall('/entries/'+source.id+'/history')
    frozen=history.versions.find(v=>v.previous.version===x.origin_version)?.previous
 }
 const prev=frozen?`<h2>${e(frozen.question||frozen.column)}</h2><p>${e(frozen.brief||'')}</p>${hint(frozen.date+' '+frozen.time+'  ·  '+frozen.column+'  ·  v'+x.origin_version)}`:hint('原题的这一版无法查看。')
 panel('另排时的原题',`<div class="stack">${prev}${source?hint('原题后来有改动。当前版本与这里的记录分开保留。')+btn('go','查看现在的版本','arrow-up-right','small','edit/'+source.id):hint('原题已移出排期。此处仅保留当时的问题，不能代替原来的授权。')}</div>`)
}
