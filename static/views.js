import { $, $$, S, data, proj, shop, modeName, allModes, actions, pages, changes, inputs, e, icon, btn, ib, link, go, pill, head, section, empty, notice, opts, field, sel, formFields, foot, submit, pad, dur, mb, shortDate, weekday, after, img, clipImg, asset, visuals, planOf, renderOf, planned, active, sleep, uploader, fd, api, toast, modal, close, copy, confirmLeave, fetchState, draw, sync, urlFor, navigate, perform } from './ui.js';

import {folderInput,folderBusy,selectionGuard} from './folders.js';
const navigation={
  home:['工作台','layout-dashboard'],
  library:['素材库','images'],
  schedule:['七天计划','calendar-days'],
  movies:['成片库','clapperboard'],
  review:['数据复盘','chart-no-axes-combined'],
  profile:['商品档案','shirt']
};
const titles={...Object.fromEntries(Object.entries(navigation).map(([k,v])=>[k,v[0]])),edit:'分镜编辑',movie:'审阅成片'};
function chrome(){
  const d=data(), p=proj(), title=titles[S.page]||'工作台';
  const group={edit:'schedule',movie:'movies'}[S.page]||S.page;
  const current=d.projects.find(x=>x.id===S.pid);
  document.title=title+' · '+p.name+' · 衣映';
  const nav=k=>`<button class="navlink ${group===k?'on':''}" data-act="go" data-val="${k}" ${group===k?'aria-current="page"':''}>${icon(navigation[k][1],19)}${navigation[k][0]}</button>`;
  $('#rail').innerHTML=`
    <button class="brand" data-act="go" data-val="home"><img width="36" height="36" alt="" src="/static/logo.svg"><b>衣映</b><span>STUDIO</span></button>
    <button class="switcher" data-act="choose" title="切换商品">
      ${img(current?.thumb,p.name,'switchPic')}
      <div><strong>${e(p.name)}</strong><small>${p.sample?'示例商品':'切换商品'}</small></div>${icon('chevrons-up-down',15)}
    </button>
    <nav><div class="navlabel">创作空间</div>${['home','library','schedule','movies'].map(nav).join('')}
    <div class="navlabel">运营管理</div>${['review','profile'].map(nav).join('')}</nav>
    <div class="railBottom"><a class="btn wide" href="/">${icon('layers',16)}回到今天卖哪件</a>${d.phone?btn('phone','手机接收中','smartphone','tint wide'):''}
    <a class="navlink help" href="/accounts">${icon("arrow-left",18)}旧的账号工作台</a>
    <button class="navlink help" data-act="help">${icon('circle-help',18)}使用指南</button>
    <button class="local" data-act="about"><span class="dot ${d.vision?'':'off'}"></span><span>${d.vision?'本地模型已就绪':'本地模板可用'}</span>${icon('chevron-right',14)}</button></div>`;
  $('#top').innerHTML=`<div class="topInside">
    <div class="row topTitle">${ib('menu','menu','展开侧栏','','hamburger')}<strong>${title}</strong>
      <span class="line"></span><button class="tinyProduct" data-act="choose">${e(p.name)} ${icon('chevron-down',14)}</button>
      <div class="modes">${Object.entries(allModes).map(([k,v])=>`<button data-act="mode" data-val="${k}" aria-pressed="${S.mode===k}" class="${S.mode===k?'active':''}">${icon(k==='store'?'store':'shopping-bag',16)}${v}</button>`).join('')}</div></div>
    <div class="row topActions"><button data-act="jobs" class="jobbtn" title="任务中心">${icon('list-checks',19)}<span>任务中心</span><i id="taskBadge" hidden></i></button><span class="line"></span>
    ${btn('newProduct','新建商品','plus','primary addProduct')}</div></div>`;
  actions.jobBadge?.();
}
const methods=[
  ['template','模板快剪','选个主题，自动配镜头','panels-top-left','mint'],
  ['copy','文案成片','贴入口播，逐句匹配','file-text','blue'],
  ['director','AI 编导','按商品与要求写分镜','sparkles','lilac'],
  ['reference','参考跟剪','提取参考片的剪辑节奏','scissors','peach']
];
function creation(){
  return `<div class="toolGrid">${methods.map(([k,t,desc,ic,tone])=>`<button class="tool tile" data-act="create" data-val="${k}"><span class="tone ${tone}">${icon(ic,23)}</span><div><b>${t}</b><p>${desc}</p></div>${icon('arrow-up-right',17,'corner')}</button>`).join('')}</div>`;
}
function hero(){
  const d=data(),p=proj(), r=d.renders[0], shots=visuals(), plan=r?.plan||planned()[0];
  const card=d.projects.find(x=>x.id===S.pid);
  const featured=(p.id==='shirt'?shots.find(a=>a.kind===(shop()?'side':'front')):shots.find(a=>a.kind==='look'))||shots.find(a=>a.kind==='front')||shots[0];
  const accent=shots.find(a=>a.kind===(shop()?'detail':'cuff')&&a.id!==featured?.id)||shots.find(a=>a.id!==featured?.id);
  const alt=d.projects.find(x=>x.sample&&x.id!==p.id);
  const primary=r?`<button data-act="play" data-val="${r.id}" class="btn primary heroPlay"><svg width="12" height="14" viewBox="0 0 12 14" fill="currentColor"><path d="M1 2q0-2 1.8-.9l8 4.9q1.5 1 0 2l-8 4.9Q1 14 1 12Z"/></svg>${p.sample?'播放样片':'播放成片'}<span>${dur(r.duration)}</span></button>`:(!featured?btn('upload','导入素材','upload','primary'):btn('create','生成七天计划','calendar-plus-2','primary','week'));
  const secondary=(r&&planOf(r.plan_id))?go('edit/'+r.plan_id,'查看分镜','list-video','glass'):(r?btn('clone','重新剪辑','scissors','glass',r.id):plan?go('edit/'+plan.id,'继续编辑','pencil-line','glass'):go('profile','完善档案','shirt','glass'));
  const title=r?r.title:(plan?.title||(featured?'为'+p.name+'安排拍摄':'从第一组素材开始'));
  const tag=r?(p.sample?'示例成片':'最近成片'):(plan?'待编辑':'新建商品');
  const desc=r?(p.sample?(shop()?'聚焦商品细节，帮顾客判断款式和尺码':'用上身对比和试穿动作，引导顾客到店咨询'):r.plan.topic+' · '+r.plan.clips.length+' 个镜头 · '+r.width+' × '+r.height):featured?'本款已有 '+shots.length+' 份画面素材，选择创作方式开始吧。':'先拍一段试穿、一段侧面和一段细节，再让衣映排出分镜。';
  return `<section class="hero ${e(p.id==='jacket'?'jacket':!featured?'blankHero':'')}">
    ${featured?`<div class="heroArt"><img class="heroMain" src="${featured.type==='image'?'/media/'+featured.id+'/original':featured.thumbnail}" alt="${e(featured.description)}" fetchpriority="high"></div>`:`<div class="ghostIcon">${icon('shirt',186)}</div>`}
    ${accent?`<button class="polaroid" data-act="asset" data-val="${accent.id}" title="查看细节素材">${img(accent.thumbnail,'服装细节')}</button>`:''}
    <div class="heroCopy"><div class="eyeline"><span class="heroLabel">${icon('film',14)}${tag}</span><span>${shop()?'商品带货':'到店试穿'}</span></div>
      <h1 class="${title.length>19?'smaller':''}">${e(title)}</h1>
      <p>${e(desc)}</p><div class="row wrap">${primary}${secondary}</div>
    </div>
    ${p.sample&&alt?`<button class="otherSample" data-act="switch" data-val="${alt.id}" title="切换到另一款示例">${icon('layers',15)}${e(alt.name)}${icon('chevron-right',13)}</button>`:''}
  </section>`;
}
export function planRows(rows,compact=false){
  return `<div class="planRows ${compact?'compact':''}">${rows.map(p=>{
    const r=renderOf(p.render_id);
    const src=clipImg(p.clips[0]);
    return `<div class="planLine">
      <button data-act="go" data-val="edit/${p.id}" class="planOpen">
      <div class="when"><strong>${shortDate(p.date)}</strong><small>${p.date===data().today?'今天':weekday(p.date)} · ${p.time}</small></div>
      ${img(src,'','pThumb')}<div class="pTitle"><b>${e(p.title)}</b><small>${e(p.topic)}<i>·</i>${p.clips.length} 镜${compact?'':`<i>·</i>${e(p.engine)}`}</small></div>
      </button>
      ${r?btn('openMovie',r.status==='published'?'已发布':'已出片','circle-play','small flatGreen',r.id):btn('go','待编辑','','small flatGray','edit/'+p.id)}
      ${compact?ib('go','chevron-right','编辑分镜','edit/'+p.id):`<div class="row">${ib('go','pencil-line','编辑分镜','edit/'+p.id)}${ib('removePlan','trash-2','删除排期',p.id,'dangerText')}</div>`}
    </div>`;
  }).join('')}</div>`;
}
pages.home=()=>{
  const d=data(), all=planned(), coming=all.filter(x=>x.date>=d.today),list=(coming.length?coming:all).slice(0,3);
  const media=visuals(),pics=[...media].reverse();
  const selected=['front','detail','side'].map(k=>pics.find(a=>a.kind===k)).filter(Boolean);
  const highlights=[...new Set([...selected,...pics])].slice(0,3);
  return `${hero()}<section class="block">
    ${section('开始创作',(d.guide?btn('dual','一款做两版','copy-plus','textbtn pairCta'):'')+btn('create','生成七天计划','calendar-plus-2','textbtn','week'))}
    ${creation()}
    </section><div class="homePair">
    <section class="surface planSummary">
      ${section('近期排期',go('schedule','查看计划','chevron-right','tail textbtn muted'),all.length)}
      ${list.length?planRows(list,true):empty('calendar-days','还没有排期','用已导入的素材安排下一周。',btn('create','规划七天','calendar-plus-2','soft','week'))}
    </section>
    <section class="surface libSummary">
      ${section('本款素材',go('library','全部素材','chevron-right','tail textbtn muted'),d.assets.length)}
      ${media.length?`<div class="highlights">${highlights.map(a=>`<button data-act="asset" data-val="${a.id}">${img(a.thumbnail,a.name)}<span>${e(d.types[a.kind].split(' / ')[0])}</span></button>`).join('')}</div><div class="row space hint"><span>${media.filter(x=>x.type==='video').length} 段视频 · ${media.filter(x=>x.type==='image').length} 张图片</span>${btn('upload',proj().sample?'用自己的素材':'继续导入','plus','textbtn small')}</div>`:empty('images','添加这款的素材','选择照片、短视频或配乐。',btn('upload','导入素材','upload','soft'))}
    </section></div>`;
};
actions.chrome=chrome;
actions.menu=()=>document.body.classList.toggle('openRail');
actions.mode=async v=>{if(S.mode!==v)await navigate(({edit:'schedule',movie:'movies'})[S.page]||S.page,S.pid,v)};
actions.switch=v=>navigate('home',v,S.mode);
actions.choose=()=>modal('choose','切换商品',`<div class="products">${data().projects.map(p=>`<button class="productRow ${p.id===S.pid?'chosen':''}" data-act="switch" data-val="${p.id}">${img(p.thumb,p.name)}<div><b>${e(p.name)} ${p.sample?pill('示例'):''}</b><small>${e(p.brand||'未填品牌')} · ${p.count} 份素材</small></div>${p.id===S.pid?icon('check'):icon('chevron-right')}</button>`).join('')}</div>${foot(btn('newProduct','新建商品','plus','primary'))}`,'compactDialog','每款独立存放素材、脚本和数据。');


function boundFields(b={}){
  return `<details class="sale-bind full" ${b.sku?'open':''}><summary>正式销售用 · 绑定款号和颜色</summary>
    <p class="hint">只填商品名也能内部试剪。交接时要确认款色、渠道、有效期。改价后需要重新核准。</p>
    <div class="formgrid">${field('bind_sku','款号',b.sku,'例如 A01',40)}${field('bind_color','颜色或色号',b.color,'例如 浅蓝',24)}
    ${sel('bind_channel','报价渠道',{both:'门店和电商',store:'门店',shop:'电商'},b.price_channel||'both')}
    ${sel('bind_scope','价格条件',{单件:'单件',券后:'券后',会员:'会员',门店:'门店',电商:'电商'},b.price_scope||'单件')}
    ${field('bind_from','有效起日',b.valid_from,'',0,'date')}${field('bind_until','截止日',b.valid_until,'',0,'date')}</div>
    <label class="checkLabel"><input type="checkbox" name="bind_ok">已核对上方售价、尺码、款色和销售条件</label>
    ${b.sku?'<label class="checkLabel"><input type="checkbox" name="unbind">取消这项绑定，旧片停止交接</label>':''}</details>`
}
function savedFields(form){
  const f=formFields(form),raw={...f}
  for(const k in raw)if(k.startsWith('bind_')||k==='unbind')delete raw[k]
  if(f.unbind&&f.bind_ok)throw Error('不能同时绑定和取消，请只选一项。')
  if(f.unbind){if(!confirm('原有成片将停止交接，确认取消绑定？'))throw Error('已保留原绑定。');raw.sale_binding=null}
  else if(f.bind_ok)raw.sale_binding={sku:f.bind_sku,color:f.bind_color,valid_from:f.bind_from,valid_until:f.bind_until,price_scope:f.bind_scope,price_channel:f.bind_channel,confirmed:true}
  else if(f.bind_sku||f.bind_color||f.bind_from||f.bind_until)throw Error('请展开正式销售用一栏，核对后勾选确认。')
  return raw
}
function productFields(p={},full=false){
  const ro=p.sample?'disabled':'';
  return `<div class="formgrid">
    ${field('name','商品名 / 款号 *',p.name,'例　春季短款夹克 K02',32,'text','required '+ro)}
    ${field('brand','品牌 / 门店',p.brand,'例　湖畔衣舍',32,'text',ro)}
    ${field('city','所在区域',p.city,'例　杭州滨江',24,'text',ro)}
    ${field('time','常用发布时刻',p.time||'19:30','',0,'time','required '+ro)}
    ${data().categories?'<div class="full">'+sel('category','服饰品类',data().categories,p.category||'auto',ro)+'</div>':''}
    <div class="full">${field('facts','已核实的商品事实',p.facts,'如款式、颜色、口袋和衣标成分。不要填写没确认的卖点。',300,'area2',ro)}</div>
    ${field('price','售价与活动条件',p.price,'例　329元，未确定可留空',60,'text',ro)}
    ${field('sizes','实测尺寸 · 多码用分号隔开',p.sizes,'例　M 码肩宽 42cm；L 码肩宽 44cm',150,'text',ro)}
    <div class="full">${field('audience','目标顾客',p.audience,'例　想找一件通勤外套，担心坐下时紧绷的顾客',120,'text',ro)}</div>
    </div>
    ${p.sample?'':boundFields(p.sale_binding)}
    ${full?`<hr><div class="secHead"><h2>写作与限制</h2>${p.sample?'':btn('preset','填入服饰写作建议','wand-sparkles','textbtn')}</div>
    <div class="formgrid">
    ${field('store_cta','门店结尾',p.store_cta,'例　想试这件，来店前问我试穿安排。',72,'area2',ro)}
    ${field('shop_cta','电商结尾',p.shop_cta,'例　拿常穿的那件，对照商品页尺寸。',72,'area2',ro)}
    ${field('style','说话风格',p.style,'像店员和顾客自然交流',80,'text',ro)}
    ${field('avoid','禁用词 · 用逗号分隔',p.avoid,'例　显瘦，零风险，清仓',180,'text',ro)}
    <div class="full">${field('instructions','给 AI 编导的长期要求',p.instructions,'例　每条只解决一个选码问题，先问再展示，结尾只留一个动作。',600,'area4',ro)}</div>
    </div>`:''}`;
}
actions.newProduct=async()=>{
  modal('newProduct','新建商品',`<form id="newProduct" data-submit="saveNew">${productFields()}${foot(btn('close','取消')+submit('创建并添加素材','arrow-right'))}</form>`,'','建议同一款式、同一颜色单独建档。只填商品名也可以先试剪。');
  $('#newProduct [name=name]').focus();
};
actions.saveNew=async(form)=>{
  if(S.dirty&&!window.confirm('创建后将离开当前页面，放弃未保存的修改吗？'))return;
  const p=await api('projects',savedFields(form));
  S.dirty=false;
  await navigate('library',p.id,S.mode);toast('已建档，可以拖入素材了');
};
actions.updateProduct=async form=>{
  const fields=savedFields(form);
  fields.version=Number(form.dataset.version);
  await api('projects/'+S.pid,fields,'PUT');S.dirty=false;
  await sync();toast('档案已保存。新脚本会使用刚才的设置');
};
actions.preset=()=>{
  const form=$('#profileForm');
  const values={
    store_cta:'到店前先问问尺码，带上常穿的单品来试搭。',
    shop_cta:'选码前，用常穿的那件对照商品页的实测尺寸。',
    style:'像店员在试衣镜前解释，具体、简短，不喊口号。',
    avoid:'秒瘦，最低价，清仓，闭眼入，绝对不起球，永不掉色',
    instructions:'每条只回答一个购买问题。第一句直接说顾客的疑问，每个镜头只说一个看得见的细节。门店用日常动作展示版型，再邀请试穿。电商先看局部做工，再用上身镜头帮助对照。没有吊牌不推测纤维成分，没有实测值不推荐具体尺码。不要评价身材，不虚构客人反馈。'
  };
  let n=0;
  for(const [k,v] of Object.entries(values))if(!form.elements[k].value.trim()){form.elements[k].value=v;n++}
  if(n)S.dirty=true;
  toast(n?'已填入空白项，请核对后保存':'这些设置已有内容，已保留原文');
};
actions.deleteProduct=()=>modal('purge','移除本地商品',`<form data-submit="purge">
  ${notice('将删除当前商品的工作副本、脚本、复盘数据和历次成片。无法撤销。不会改动你导入前的原文件。','warn','triangle-alert')}
  ${field('confirm','输入「'+proj().name+'」确认','','完整商品名称',32,'text','required autocomplete="off"')}
  ${foot(btn('close','取消')+submit('确认删除','trash-2','danger'))}</form>`,'compactDialog');
actions.purge=async form=>{
  await api('projects/'+S.pid,formFields(form),'DELETE');S.dirty=false;
  await navigate('home','shirt',S.mode,true); toast('已移除这件商品的工作副本');
};
pages.profile=()=>{
  const d=data(),p=proj(),a=d.profile;
  return head('商品档案','同一款的两个渠道共用商品事实，经营目标和结尾文案可以分开设置。',p.sample?btn('newProduct','建立我的档案','plus','primary'):'')+
    `<div class="profileGrid"><form class="surface" id="profileForm" data-version="${p.version||1}" data-submit="updateProduct">
    ${section('基础信息',p.sample?pill('示例 · 只读'):'')}
    ${productFields(p,true)}
    ${p.sample?'':`<div class="row space sectionFoot">${btn('deleteProduct','移除商品','trash-2','textbtn dangerText')+submit('保存档案','save')}</div>`}
    </form><aside class="lens surface"><span class="tone mint">${icon('scan-eye',22)}</span><h2>${modeName()}顾客画像</h2>
    <h4>核心人群</h4><p>${e(a.target)}</p><h4>本期目标</h4><p>${e(a.objective)}</p>
    ${d.guide?`<h4>${e(d.guide.label)} · 补拍建议</h4><p>${e(d.guide.shot)}</p><p>选码前先核对${e(d.guide.measure)}。</p><h4>品类限制</h4><p>${e(d.guide.rule)}</p>`:''}
    <h4>顾客可能会问</h4><ul>${a.questions.map(v=>`<li>${e(v)}</li>`).join('')}</ul><p class="hint">${e(a.basis)}</p><hr>
    ${d.measures?.length?'<h4>可引用到分镜的实测值</h4><div class="row wrap">'+d.measures.map(t=>pill(t,'green')).join('')+'</div><p class="hint">按已保存的档案提取，请对照原文核实。</p>':''}
    <h4>需要你把关</h4><p>导出前会检查禁用词和部分价格、成分与尺寸写法。请对照实物与吊牌，确认所有口播事实。</p>
    ${go('library','前往素材库','arrow-right','tail soft wide')}</aside></div>`;
};

const accepts='image/*,audio/*,video/*,.heic,.heif,.mov,.m4a,.mkv,.avi,.flac';
function assetCard(a){
 const selected=S.selection.has(a.id),off=!a.enabled;
 return `<article class="asset tile ${selected?'picked':''} ${off?'disabled':''}">
   <button class="mediaFrame" data-act="asset" data-val="${a.id}">${a.type==='audio'?`<span class="soundArt">${icon('audio-lines',52)}</span>`:img(a.thumbnail,a.name)}
     <span class="mediaType">${icon({video:'video',audio:'music-2',image:'image'}[a.type],14)}${a.duration?dur(a.duration):'照片'}</span>
     ${a.shots.length>1?`<span class="pieces">${a.shots.length} 段</span>`:''}
   </button>
   ${a.type!=='audio'&&!off?`<button class="pick ${selected?'yes':''}" data-act="pick" data-val="${a.id}" aria-label="选择 ${e(a.name)}" aria-pressed="${selected}">${selected?icon('check',16):''}</button>`:''}
   <button class="assetText" data-act="asset" data-val="${a.id}">
      <b title="${e(a.name)}">${e(a.name)}</b>
      <span class="row space">${pill(off?'已停用':a.type==='audio'?'音乐':data().types[a.kind],off?'':a.kind==='other'?'amber':'green')}<small>${a.similar?'近似素材':a.type==='audio'?mb(a.size):e(a.method)}</small></span>
   </button></article>`;
}
function gallery(){
  const d=data();
  const grid=d.assets.filter(a=>(!S.filter||S.filter===a.type||S.filter==='other'&&a.shots.some(s=>s.kind==='other')||S.filter==='disabled'&&!a.enabled)&&
    (!S.q||[a.name,a.description,d.types[a.kind],...a.shots.map(x=>x.description)].join(' ').toLowerCase().includes(S.q.toLowerCase())));
  return grid.length?`<div class="gallery">${grid.map(assetCard).join('')}</div>`:empty('search','没有匹配的素材','换个关键词或查看全部。',btn('filter','查看全部','rotate-ccw','soft',''));
}
function selectBar(){
  const n=S.selection.size;
  return `<div class="selCount">${n?`<b>已选 ${n} 份</b> ${btn('resetPick','清空','','textbtn muted small')}`:`<span>可勾选素材，限定本次取材范围</span>`}</div>
    <div class="row">${(data().guide?btn('dual','一款做两版','copy-plus','small'):'')+btn('create','七天计划','calendar-plus-2','small libWeek','week')+btn('create',n?'用所选快剪':'开始快剪','scissors','primary small','template')}</div>`;
}
function needs(d){
  const kinds=new Set(visuals().flatMap(x=>x.shots.map(s=>s.kind)));
  const list=shop()?[['detail','领口或走线特写'],['cuff','袖口或开合动作'],['side','侧后方轮廓'],['look','整身搭配']]:[['front','正面试穿'],['side','侧身与后背'],['cuff','抬臂或走动'],['display','门店陈列']];
  return `<div class="needs"><strong>${icon('camera',17)}建议镜头</strong>${list.map(([k,t])=>`<span class="${kinds.has(k)?'has':''}">${icon(kinds.has(k)?'circle-check':'circle-dot',14)}${t}</span>`).join('')}</div>`;
}
pages.library=()=>{
  const d=data(),sample=proj().sample;
  return head('素材库',sample?'这是示例商品。新建商品后，导入自己的视频、图片和配乐。':'支持拖入文件夹、视频、图片或配乐。素材只保存在这台电脑。',sample?btn('newProduct','用自己的素材','plus','primary'):btn('phone','手机传输','smartphone')+btn('folder','选择文件夹','folder-open')+btn('upload','导入素材','upload','primary'))+
    `${d.guide?`<details class="guideTips"><summary>${e(d.guide.label)} · 看拍摄建议</summary><p>${e(d.guide.shot)} ${e(d.guide.rule)}</p></details>`:''}
    <div id="drop" class="${sample?'demo':''}">
      ${!sample?`<button type="button" class="dropbox" data-act="upload">${icon('cloud-upload',28)}<span><b>${d.assets.length?'拖到这里继续导入':'拖入素材，或点击选择文件'}</b><small>单份不超过 750 MB · 最长 10 分钟 · 支持 MOV、MP4、HEIC、JPG、PNG、MP3 等</small></span></button>
      <div class="row space libIntro"><label class="checkLabel"><input id="analyze" type="checkbox" ${d.vision&&S.autoVision!==false?'checked':''} ${d.vision?'':'disabled'}> 导入后用本地 AI 识别镜头</label><span class="hint">${d.vision?'识别期间可以继续操作，点进素材可纠正标签。':'本地模型离线，可以手动标签。'}</span></div>`:''}
      ${needs(d)}
      ${d.assets.length?`<div class="toolbar"><div class="filters">${Object.entries({'':'全部',video:'视频',image:'图片',audio:'配乐',other:'待分类',disabled:'已停用'}).map(([k,t])=>btn('filter',t,'','filter '+(k===(S.filter||'')?'current':''),k)).join('')}</div>
       <div class="searchbox">${icon('search',16)}<input aria-label="搜索素材" placeholder="搜索素材或描述" value="${e(S.q)}" id="assetSearch"></div></div><div id="gallery">${gallery()}</div><div id="selection" class="surface">${selectBar()}</div>`:`<div class="guideMini"><b>拍三段就可以试剪</b><p>同一款、同一色，分别拍全身、侧面转身和局部特写。每段拍稳 5 秒，尽量使用竖屏。</p></div>`}
    </div>`;
};
actions.filter=v=>{S.filter=v;S.q='';draw()};
inputs.assetSearch=el=>{S.q=el.value.trim();$('#gallery').innerHTML=gallery()};
changes.analyze=el=>{S.autoVision=el.checked};
actions.pick=v=>{
  if(S.selection.has(v))S.selection.delete(v);else S.selection.add(v);
  $('#gallery').innerHTML=gallery();$('#selection').innerHTML=selectBar();
};
actions.resetPick=()=>{S.selection.clear();draw()};
function productSelection(){
 const pid=S.pid, mode=S.mode, analyze=!!(S.autoVision!==false&&data().vision)
 const valid=selectionGuard(()=>S.pid===pid&&S.mode===mode&&!proj().sample)
 return {pid,mode,analyze,valid}
}
actions.upload=async()=>{
 if(proj().sample)return actions.newProduct();
 if(S.importing||folderBusy())return
 const target=productSelection()
 await importFiles(await uploader(accepts,true),target)
}
export function productFolder(dt){
 if(S.importing||S.modal||proj().sample||S.page!=='library')return
 const target=productSelection(),{pid,mode,valid,analyze}=target
 const state='state?project='+encodeURIComponent(pid)+'&mode='+mode
 folderInput({id:pid,label:proj().name+' · '+modeName(),valid,analyze,audio:true,
  state:'/api/'+state,upload:'/api/import/'+encodeURIComponent(pid),
  ordinary:files=>importFiles(files,target),notify:message=>toast(message,'bad'),
  refresh:async()=>{const current=await api(state);if(valid()){S.data=current;draw()}}
 },dt)
}
actions.folder=()=>productFolder()
export async function importFiles(files,{pid,mode,analyze,valid}=productSelection()){
 if(!valid()||!files.length||S.importing||folderBusy())return;
 S.importing=true;
 modal('uploading','正在导入',`<div id="fileProgress"></div><div id="fileResults"></div><div class="hint">请保留此标签页，关闭面板不影响导入。原文件不会被移动。</div>`,'compactDialog');
 const results=[];
 try{
   for(const [i,f] of files.entries()){
     if(!valid())return;
     if($('#fileProgress'))$('#fileProgress').innerHTML=`<b>${i+1} / ${files.length}　${e(f.name)}</b><progress value="${i}" max="${files.length}"></progress>`;
     let message,ok=true;
     try{
       const r=await api('import/'+pid,fd(f,{analyze}));
       message=r.duplicate?'已在素材库，跳过':r.job?'已导入 · 等待识别':'已导入';
     }catch(ex){message=ex.message;ok=false}
     if(!valid())return;
     results.push(`<div class="fResult ${ok?'':'bad'}">${icon(ok?'check':'circle-x',15)}<span>${e(f.name)}</span><b>${e(message)}</b></div>`);
     if($('#fileResults'))$('#fileResults').innerHTML=results.join('');
   }
   if(!valid())return;
   const current=await api('state?project='+encodeURIComponent(pid)+'&mode='+mode);
   if(!valid())return;
   S.data=current;if(!S.dirty)draw();
   if(S.modal==='uploading')modal('imported','导入结果',results.join('')+foot(btn('jobs','查看任务','list-checks')+btn('close','完成','check','primary')),'compactDialog');
   else toast('导入处理结束，请查看素材库。');
 }finally{S.importing=false}
}


actions.asset=(v)=>{
  const [id,idx]=v.split('/'),a=asset(id),i=Number(idx||0),s=a?.shots[i],d=data(),sample=proj().sample;
  if(!a)throw new Error('这份素材已经移除，请刷新。');
  const shotNav=a.shots.length>1?`<div class="shotPicker">${a.shots.map((x,j)=>`<button type="button" class="${j===i?'current':''}" data-act="asset" data-val="${a.id}/${j}">${img('/media/'+a.id+'/shot/'+j,'片段 '+(j+1))}<small>${x.at.toFixed(1)}s</small></button>`).join('')}</div>`:'';
  const preview=a.type==='audio'?`<div class="audioPreview">${icon('audio-lines',60)}<audio controls src="/media/${id}/original"></audio></div>`:a.type==='image'?img('/media/'+id+'/original',a.name):`<video src="/media/${id}/original#t=${s.start}" poster="/media/${id}/shot/${i}" controls playsinline preload="metadata"></video>`;
  modal('asset',a.name,`<div class="assetLayout">
  <div><div class="rawPreview">${preview}</div>${shotNav}</div>
  <div>
    <div class="row wrap">${pill(a.type==='video'?'原视频':a.type==='audio'?'配乐':'照片','green')+pill(a.width?a.width+' × '+a.height:dur(a.duration))+pill(mb(a.size))}${a.hdr?pill('HDR'):''}</div>
    ${a.similar?notice('与「'+a.similar+'」构图相近，可考虑替换。','warn'):''}
    ${a.black_ranges?.length?notice('自动选段已排除黑屏 '+a.black_ranges.map(([l,r])=>l+'–'+r+' 秒').join('、')+'。原片保留完整。','warn'):''}
    ${s?`<div class="sectionFoot hint">${e(a.method)} · ${a.duration?`${s.start.toFixed(2)}–${s.end.toFixed(2)} 秒 · `:''}画质参考分 ${s.score}/100</div>
      <form data-submit="saveShot" data-id="${id}" data-index="${i}">
       ${sel('kind','镜头标签',d.types,s.kind,sample?'disabled':'')}
       ${field('description','画面描述',s.description,'只描述实际可见的内容',150,'area3',sample?'disabled':'')}
       ${sample?'':`<div class="hint">保存后锁定该片段，AI 再识别会跳过人工标签。</div><div class="row wrap sectionFoot">${submit('保存标签','check')}${d.vision?btn('classify','AI 识别未锁定片段','scan-eye','small',id):''}${s.locked?btn('unlock','解锁','lock-keyhole','small',id+'/'+i):''}</div>`}
      </form>`:`<h3 class="sectionFoot">自带配乐</h3><p>已启用的音乐可在分镜编辑页选择，仅使用你拥有相应权利的音乐。</p>`}
     ${sample?notice((a.source||'本地示例')+'。仅供试剪。新建自己的商品后，可让 AI 看图和手动校正。'):''}
  </div></div>${foot(sample?btn('close','完成','check','primary'):btn('toggleAsset',a.enabled?'停用素材':'重新启用',a.enabled?'eye-off':'eye','',id),sample?'':btn('deleteAsset','删除','trash-2','textbtn dangerText',id))}`,'wideDialog');
};
actions.saveShot=async form=>{
  const {id,index}=form.dataset;
  await api('assets/'+id,{...formFields(form),index:Number(index)},'PUT');
  await sync(!S.dirty);actions.asset(id+'/'+index);toast('该片段已保存并锁定');
};
actions.unlock=async v=>{
  const [id,index]=v.split('/');
  await api('assets/'+id,{unlock:Number(index)},'PUT');await sync(!S.dirty);actions.asset(v);toast('已解锁，可以重新识别');
};
actions.classify=async v=>{const t=await api('vision/'+v,{});actions.watch(t)};
actions.toggleAsset=async v=>{
  await api('assets/'+v,{enabled:!asset(v).enabled},'PUT');S.selection.delete(v);close();await sync();toast('已更新可用状态');
};
actions.deleteAsset=async v=>{
  if(!confirm('移除这份素材的工作副本？不会改动原文件。'))return;
  await api('assets/'+v,{},'DELETE');S.selection.delete(v);close();await sync();toast('已移除');
};
actions.phone=async()=>{
  if(proj().sample&&!data().phone)return actions.newProduct();
  await sync(false);const item=data().phone;
  if(!item)return modal('phone','从手机传到电脑',`<div class="phoneIntro"><span class="tone mint">${icon('smartphone',26)}</span><h3>将素材传到「${e(proj().name)}」</h3><p>电脑和手机需连接同一个可信 Wi-Fi。开启后，仅临时接收素材，不允许查看后台或已有文件。</p></div>
  ${notice('手机传输使用局域网 HTTP。二维码持有人可往此款上传文件。请勿在公共网络中开启或分享二维码。','warn','lock-keyhole')}
  ${foot(btn('close','取消')+btn('startPhone','开启 15 分钟','qr-code','primary'))}`,'compactDialog');
  const name=data().projects.find(p=>p.id===item.project)?.name;
  const time=new Date(item.expires*1000).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
  modal('phone','手机扫码传素材',`<div class="phoneIntro"><h3>接收到「${e(name)}」</h3><img class="qr" src="${item.qr}" alt="手机上传入口二维码"><p>同一 Wi-Fi 下用相机扫码，${e(time)} 自动关闭。<br>最多 25 份文件，上传后自动识别画面。</p>${btn('copyPhone','复制局域网地址','copy','textbtn')}</div>
  ${foot(btn('stopPhone','停止接收','x')+btn('refreshPhone','刷新素材库','refresh-cw','primary'))}`,'compactDialog');
};
actions.startPhone=async()=>{await api('phone/'+S.pid,{});await actions.phone();actions.chrome()};
actions.stopPhone=async()=>{await api('phone',{},'DELETE');close();await sync();toast('手机接收已关闭')};
actions.copyPhone=()=>copy(data().phone.url);
actions.refreshPhone=async()=>{let p=data().phone?.project;close();await navigate('library',p||S.pid);await sync()};

