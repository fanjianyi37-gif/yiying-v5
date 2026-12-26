import {quick,openPending,nextStart} from './start.js'
import {state as S,acts,forms,$,$$,e,a,C,icon,btn,ib,tag,field,sel,check,row,two,group,head,heading,empty,hint,notice,block,pbtn,go,shortDate,after,modalForm,formFields,api,accountCall,notify,requestClose,close,panel,setBusy,navigate,path,redraw,refresh,profileName,mode,active,terms,entry,product,item} from './desk.js'
import {stories} from './stories.js'
import {weekPage} from './schedule.js'
import {libraryPage} from './footage.js'
import {editPage,moviesPage} from './editor.js'
import {mount} from './journal.js'
const views=[['week','calendar-days','运营计划'],['library','images','素材与授权'],['movies','clapperboard','成片与任务'],['journal','chart-column','发布与复盘'],['profile','settings-2','账号资料']]
const device=()=>`<span class="network"><i class="dot ${S.home.vision?'on':''}"></i>${S.home.vision?'本机模型已就绪':'本机规则模式'}</span>`
const productLink=()=>`<a class="btn light" href="/details">${icon('focus',17)}细节片场${icon('arrow-up-right',14)}</a><a class="btn light" href="/products">${icon('shirt',17)}单品工作台${icon('arrow-up-right',14)}</a>`
const logo=()=>`<a class="brand" href="/"><img src="/static/logo.svg" width="36" height="36" alt="">衣映 <small>店主工作台</small></a>`
const openAccounts=(w=true)=>`<div class="account-list">${S.home.accounts.map(p=>`<button type="button" class="choose" data-act="switch" data-val="${e(p.id)}"><span class="avatar ${p.industry}">${e([...p.name][0])}</span><span><strong>${e(p.name)} ${p.demo?tag('演示','warn'):''}</strong><small>${e(C().industries[p.industry])} · ${p.n_entries} 条计划 · ${p.n_renders} 个历史版本 · ${e(p.id.slice(-4))}</small></span>${icon(S.data?.account.id===p.id?'circle-check':'chevron-right',18)}</button>`).join('')}${w?btn('new-account','新建账号','plus','dashed'):''}</div>`
function home(){
 const has=S.home.accounts.length>0
 return `<div class="home"><header class="lobby between">${logo()}${row(device()+productLink())}</header>
 <main id="main" class="wrapper landing">
 <div class="intro"><div><span class="eyebrow">服饰内容工作台</span>
 <h1>今天想做什么？</h1>
 <p>选一个方向，看看要拍哪些画面。第一次用可以从下方的演示开始。</p></div>
 ${pbtn('new-account','新建账号','plus','','big')}</div>
 ${quick(true)}
 ${has?`<section class="shelf">${heading('我的账号',S.home.accounts.length)}${openAccounts(false)}</section>`:''}
 <div class="between samplesTitle">${heading('用演示素材试一遍')}<span class="muted">独立演示空间 · 不计入真实数据</span></div>
 <div class="trio">${Object.entries(stories).map(([k,v])=>`<button class="story ${k}" data-act="sample" data-val="${k}"><span class="scene">${v.illustration}<small>${e(C().industries[k])}</small></span>
 <span class="story-body"><span><strong>${v.name}</strong><small>${v.desc}</small></span><b>${icon('arrow-right',20)}</b></span></button>`).join('')}</div>
 <button class="lesson-go" data-act="lesson"><span class="starter-ico">${icon('scan-eye',20)}</span><span><strong>试穿练习室</strong><small>跟着三道题出片，再看一条缺什么依据。使用虚构图示。</small></span>${icon('arrow-right',18)}</button>
 <div class="landing-foot">${icon('hard-drive',16)}资料保存在本机。演示使用绘制的示意画面和虚构经历，工作台不会自动发到平台。</div>
 </main></div>`
}
function frame(){
 let p=a(),current=S.page==='edit'?'week':S.page
 let nav=views.map(([key,ic,text])=>`<a href="${path(p.id,key)}" class="navitem ${current===key?'current':''}" ${current===key?'aria-current="page"':''}>${icon(ic,20)}<span>${text}</span>${key==='movies'&&S.data.jobs.some(active)?'<i class="dot on"></i>':''}</a>`).join('')
 return `<div class="workspace"><aside id="rail">
 ${logo()}
 <button class="choose workspace-pick" data-act="pick-account" aria-label="切换账号"><span class="avatar ${p.industry}">${e([...p.name][0])}</span><span><strong>${e(p.name)}</strong><small>${e(C().industries[p.industry])} · ${p.demo?'演示':'本地'} · ${e(p.id.slice(-4))}</small></span>${icon('chevrons-up-down',16)}</button>
 <nav aria-label="主功能">${nav}</nav>
 <div class="rail-end">${productLink()}${btn('help','使用说明','circle-help','light')}${device()}</div>
 </aside>
 <div class="stage"><header class="appbar between"><div class="crumb">${icon('layers',16)}<a href="#home">全部账号</a>${icon('chevron-right',13)}<b>${e(p.name)}</b>${p.demo?tag('演示','warn'):''}</div>
 ${row(ib('reload','refresh-cw','刷新资料')+btn('new-entry','添加选题','plus','small'))}</header>
 <main id="main" tabindex="-1" class="wrapper"></main></div></div>`
}
function profileForm(p={}){
 const creating=!p.id
 return group(two(sel('industry','所属行业',C().industries,p.industry||'apparel',creating?'required':'disabled')+
 field('name','账号或门店名称',p.name,'例如，木合工作室',32,'text','required'))+
 two(field('city','城市 / 地区',p.city,'用于本地搜索参考',26)+field('time','默认安排时刻',p.time||'19:30','',0,'time','required'))+
 field('identity','我是谁，为什么做这个账号',p.identity,'我的经历和想长期记录的事',180,'area2')+
 field('audience','主要写给谁看',p.audience,'例如，第一次到店、关心活动量的顾客',75)+
 field('facts','账号事实备忘',p.facts,'例如，开业经过、服务范围。引用时还需填写到当镜依据。',520,'area2')+
 field('style','表达风格',p.style,'例如，第一人称、短句、少用形容词',100)+
 field('avoid','禁用词',p.avoid,'多项用逗号分开，适用于口播与发布文字',240)+
 field('instructions','常驻创作要求',p.instructions,'例如，先讲亲身经历，再讲今天的进展。不许编造客人评价。',500,'area3')+
 check('ban_sales','整个账号禁止销售引导，包括试穿和商品细节。',p.ban_sales)+
 hint('常驻要求会建议优先题材。部分要点如开店原因、收工、客流记录方式，会在对应题材下查证。请核对补拍单，其他要求由编导参考。禁销建议直接勾选。')+
 (creating?check('demo','新建空白演示空间。可用模拟数据，以后不能转为正式账号。'):hint('行业固定。名称、地区、背景、事实和禁用词改变后，旧作品需重新核对。')),'compact')
}
function shirtLinks(p,goods){
 if(p.industry!=='apparel')return ''
 const previous=(S.data.studies||[]).map(c=>`<a class="minirow" href="/details?pid=${e(c.id)}"><span><b>${e(c.name)}</b>${hint(e(c.sku)+' · '+e(c.changed.slice(5,16).replace('T',' ')))}</span>${icon('arrow-up-right',17)}</a>`).join('')
 const choices=goods.map(g=>`<a class="btn light" href="/details?from=${e(p.id)}&item=${e(g.id)}">${icon('plus',16)}${e(g.sku)} · ${e(g.color)}</a>`).join('')
 return block('衬衫细节片',hint('先选一件有领尖、下摆或袖扣的衬衫，核对后导入两段竖屏原片。只关联款色资料，不沿用镜头授权。')+
 (choices?row(choices):hint('在上方添加款色后可从这里开始。'))+previous)
}
function profilePage(){
 const p=a(),goods=S.data.products
 return head('账号资料','内容账号用于整理本机资料。平台账号另在发布时登记。')+
 `<div class="split"><form data-form="profile" class="box stack" autocomplete="off">${row(heading('基本信息')+tag('第 '+p.version+' 版'),'between')}${profileForm(p)}
 ${row('<span class="muted">'+e(p.id)+'</span>'+'<button class="btn primary" type="submit">保存账号</button>','between')}</form>
 <aside class="stack">
 ${p.industry==='apparel'?block('商品档案',hint('人物、日常等内容可以没有商品。试穿选一款，整套搭配选两款。')+(goods.length?goods.map(g=>`<div class="minirow"><div><strong>${e(item(g))}</strong>${hint([g.price,g.sizes].filter(Boolean).join(' · ')||'无价格与尺码依据')}</div>${ib('product','pencil-line','编辑款色',g.id)}</div>`).join(''):btn('product','添加第一款','plus','dashed')),goods.length?btn('product','添加','plus','small'):''):''}
 ${block('本地保存',hint(p.demo?'当前为演示空间。虚构设定、素材与复盘只用于练习。':'人物授权和可公开事实需要按镜头确认。本机操作不具备多人权限管理功能。')+btn('pick-account','切换账号','layers'))}
 ${shirtLinks(p,goods)}
 ${block('单品剪辑',hint('试穿和电商双剪、手机传片等功能也可从单品工作台开始。单品工作台另存资料。')+productLink())}
 </aside></div>`
}
acts.product=(id='',el)=>{
 const g=product(id)||{}
 S.nextProduct=el?.dataset.back||''
 panel(g.id?'编辑商品档案':'添加款色',modalForm('product',
 `<input type="hidden" name="id" value="${e(g.id)}">`+
 field('name','名称',g.name,'例如，衬衫',32,'text','required')+two(field('sku','款号',g.sku,'例如，A01',32,'text','required')+field('color','颜色或色号',g.color,'例如，浅蓝',20,'text','required'))+
 field('price','已确认价格',g.price,'例如，199元',70)+two(sel('price_channel','报价渠道',{both:'门店和电商',store:'门店',shop:'电商'},g.price_channel||'both')+sel('price_scope','价格条件',{单件:'单件',券后:'券后',会员:'会员',门店:'门店',电商:'电商'},g.price_scope||'单件'))+
 two(field('valid_from','价格生效日',g.valid_from,'',0,'date')+field('valid_until','价格截止日',g.valid_until,'',0,'date'))+
 field('sizes','尺码与部位实测',g.sizes,'例如，M码袖长60厘米，L码袖长62厘米',300,'area2')+
 field('facts','已核对的款色事实',g.facts,'请给出能核对的实物、标签信息，存疑留空。',360,'area3')+
 (g.id?hint('有关联核准时，身份字段不可更换。改价或尺寸后需要重新审稿。'):''),'保存款色'))
}
forms.product=async (data)=>{
 const g=product(data.id)
 if(g)data.version=g.version
 delete data.id
 await accountCall('/products'+(g?'/'+g.id:''),data,g?'PUT':'POST')
 await redraw();notify('款色已保存')
}
forms.profile=async(data)=>{
 await accountCall('',{...data,ban_sales:!!data.ban_sales,version:a().version},'PUT');await redraw();notify('账号资料已保存')
}
acts['new-account']=()=>panel('新建内容账号',modalForm('create',profileForm(),'创建账号'))
forms.create=async (data,form)=>{
 if(form.dataset.guided)data.industry='apparel'
 const url=data.demo?'/api/accounts/practice':'/api/accounts';delete data.demo;data.ban_sales=!!data.ban_sales
 const p=await api(url,data);if(form.dataset.guided)nextStart(form.dataset.guided);navigate('week','',p.id,true)
}
acts.lesson=async()=>{
 setBusy(true,'正在准备试穿练习…')
 const p=await api('/api/accounts/examples/apparel',{key:'try-lesson'})
 await navigate('week','',p.id,true)
}
acts.sample=async key=>{
 setBusy(true,'正在准备本地演示素材和七天计划…')
 const p=await api('/api/accounts/examples/'+key,{})
 navigate('week','',p.id,true)
}
acts['pick-account']=()=>panel('切换内容账号',openAccounts()+row(go('home','全部账号与演示','layers','light')+productLink()))
acts['switch']=id=>navigate('week','',id)
acts.help=()=>panel('从选题到复盘',group([
 ['运营计划','先建空白账号或载入行业演示。选创建七天计划，设置目标配比和优先题材。也可以只加一条选题。'],
 ['拍摄与核准','选择一条计划，查看三镜缺口。按题材和镜位导入文件，核对时段、款色、事实和许可。视频可查看开头、中间和结尾。AI 只提供观察建议，动作和颜色需看原片确认。'],
 ['编导与出片','从规则、本机 AI 和自写中选择一种。手改材料会锁定旧字，复核后再制作。仅制作单条，不自动批量发布。'],
 ['发布与复盘','演示空间可下载练习包。正式片要看听本版视频、逐镜记下秒点，经核准后下载，再由本人在平台发布。按发布版本登记作品号和 24 或 72 小时数据。'],
 ['下一周','同口径且有凭据才比较。两栏各三组只提示复测。各四组以上，去一组也不反转或打平，才有机会人工调整一条未来草稿。不会自己换货。']
 ].map(([k,v],i)=>`<div class="step"><b>0${i+1}</b><div>${heading(k)}${hint(v)}</div></div>`).join('')+productLink()))
acts.reload=()=>{if(!S.dirty||confirm('重新读取本机资料将放弃未保存的修改，继续吗？'))return S.render(true)}
acts.close=requestClose
acts.go=v=>{let [p,id]=v.split('/');return navigate(p,id,p==='home'?'':a().id)}
let lastHash='',poll=0
function watch(serial){
 clearInterval(poll)
 if(!S.data?.jobs.some(active))return
 poll=setInterval(async()=>{
   if(serial!==S.serial||S.busy||$('#panel').open||S.dirty)return
   try{
    const now=await Promise.all(S.data.jobs.filter(active).map(j=>api('/api/jobs/'+j.id)))
    if(serial!==S.serial||S.dirty||$('#panel').open)return
    for(const j of now){
      const target=$(`[data-task="${j.id}"]`)
      if(target){target.textContent=j.message+' · '+j.progress+'%';const b=target.closest('.task')?.querySelector('progress');if(b)b.value=j.progress}
    }
    if(now.some(x=>!active(x))){
      clearInterval(poll)
      if(['week','movies','edit'].includes(S.page))await S.render(true)
      else notify('制作状态已更新，在成片与任务中查看')
    }
   }catch{clearInterval(poll)}
 },1100)
}
async function render(keep=false){
 const serial=++S.serial
 clearInterval(poll);close();S.dirty=false;lastHash=location.hash
 try{
   const [pid,page,id,...extra]=location.hash.slice(1).split('/').map(x=>x?decodeURIComponent(x):'')
   const list=await api('/api/accounts')
   if(S.serial!==serial)return
   S.home=list
   const user=list.accounts.find(x=>x.id===pid)
   if(!user){
     S.data=null;S.page='home';S.id='';$('#root').innerHTML=home();document.title='衣映 · 账号工作台';return
   }
   const data=await api('/api/accounts/'+pid)
   if(S.serial!==serial)return
   S.data=data;S.id=id||''
   S.page=views.some(x=>x[0]===page)||page==='edit'?page:'week'
   $('#root').innerHTML=frame()
   document.title=user.name+' · 衣映'
   const main=$('#main')
   const routes={week:weekPage,library:libraryPage,movies:moviesPage,profile:profilePage,edit:editPage}
   if(S.page==='journal'){
     main.innerHTML=head('发布与复盘','先登记再录入，正式比较前补作品号和隐去隐私的凭据。演示只作练习。')+'<div id="jr"></div>'
     const renderId=[S.id,...extra].join('/')
     await mount($('#jr'),{account:a(),renders:data.renders,renderId,api,notify})
   }else main.innerHTML=await routes[S.page]()
   openPending();watch(serial)
 }catch(err){
   $('#root').innerHTML='<main class="splash">'+empty('circle-alert','暂时无法打开',err.message,btn('reload','重新连接','refresh-cw')+'<a href="#home" class="btn">返回账号</a>')+'</main>';console.error(err)
 }finally{if(!keep)window.scrollTo(0,0)}
}
S.render=render
async function run(fn,msg){
 if(S.busy)return
 try{
   let value=fn()
   if(value instanceof Promise){
      if(!S.busy)setBusy(true,msg||'正在保存…')
      await value
   }
 }catch(err){notify(err.message||'操作失败',true)}
 finally{setBusy(false)}
}
document.addEventListener('click',ev=>{
 const b=ev.target.closest('[data-act]')
 if(!b||!acts[b.dataset.act]||b.disabled)return
 ev.preventDefault()
 if(S.busy&&b.dataset.act!=='close')return
 run(()=>acts[b.dataset.act](b.dataset.val||'',b))
})
document.addEventListener('submit',ev=>{
 const f=ev.target
 if(!f.dataset.form)return
 ev.preventDefault();run(()=>forms[f.dataset.form](formFields(f),f))
})
document.addEventListener('input',ev=>{
 if(ev.target.closest('#panel form'))S.modalDirty=true
 else if(ev.target.closest('[data-form="profile"],[data-form="candidate"]'))S.dirty=true
})
$('#panel').addEventListener('cancel',ev=>{ev.preventDefault();requestClose()})
window.addEventListener('beforeunload',ev=>{if(S.dirty||S.modalDirty){ev.preventDefault();ev.returnValue=''}})
window.addEventListener('hashchange',()=>{
 if((S.dirty||S.modalDirty)&&!confirm('还有未保存的修改，确定离开？')){history.replaceState(null,'',lastHash||'#home');return}
 render()
})
render()

