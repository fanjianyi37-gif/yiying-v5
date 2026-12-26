import icons from './icons.js'
const initialURL=new URLSearchParams(location.search)
const $=s=>document.querySelector(s), root=$('#work'),dialog=$('#drawer'),progress=$('#progress')
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icon=(s,n=18)=>`<svg aria-hidden="true" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.85">${icons[s]||icons.info}</svg>`
const button=(action,title,ic='',style='',v='',attrs='')=>`<button type="button" data-click="${action}" data-v="${esc(v)}" class="${style}" ${attrs}>${ic?icon(ic,17):''}${esc(title)}</button>`
const tag=(v,cls='')=>`<span class="tag ${cls}">${esc(v)}</span>`
const sec=n=>(n/24).toFixed(2), timeLabel=t=>Number(t).toFixed(2)+' 秒'
const prop=(label,name,values,value)=>`<label class="field">${label}<select name="${name}">${Object.entries(values).map(([k,s])=>`<option value="${esc(k)}" ${String(k)===String(value)?'selected':''}>${esc(s)}</option>`).join('')}</select></label>`
const checkbox=(k,text)=>`<label class="check"><input type="checkbox" name="${k}" required><span>${esc(text)}</span></label>`
let data,p,topic='cuff',page='ideas',openId='',busy=false,tm,box,volume=false
const current=()=>data.scripts.find(s=>s.key===topic)
const pickmovie=()=>data.movies.find(f=>f.id===openId)||data.movies[0]
const sv=a=>`/api/detail/${p.id}/source/${a.role}/${a.id}`
const file=(m,k)=>`/api/detail/${p.id}/files/${m.id}/${k}`
const vid=(a,cls='',play=false)=>a?`<video class="${cls}" src="${sv(a)}#t=${play?(a.start/24).toFixed(4):sec((a.start+a.end)*.5)}" playsinline muted ${play?'controls':''} preload="${play?'auto':'metadata'}" aria-label="${esc(data.roles[a.role][0])}"></video>`:''
const link=(href,txt,cls='')=>`<a class="btn ${cls}" href="${href}">${icon('download',16)}${txt}</a>`
let toastTimer
function toast(msg,error=false){
 const n=$('#toast')
 ;(dialog.open?dialog:document.body).append(n)
 n.hidden=false;n.textContent=msg;n.className=error?'error':''
 clearTimeout(toastTimer);toastTimer=setTimeout(()=>n.hidden=true,error?7000:3200)
}
function closer(){if($('#toast'))document.body.append($('#toast'));dialog.close();dialog.innerHTML=''}
dialog.addEventListener('cancel',e=>{e.preventDefault();closer()})
function sheet(title,html,big=false){
 if(dialog.open)closer()
 dialog.innerHTML=`<div class="head"><h2 id="sheet-heading">${esc(title)}</h2>${button('close','','x','square','','aria-label="关闭"')}</div>${html}`
 dialog.className=big?'large':'';dialog.showModal();dialog.scrollTop=0
}
async function api(path,body){
 let opt={}
 if(body){const form=body instanceof FormData
 opt={method:'POST',headers:{'X-Yiying':'studio',...(form?{}:{'Content-Type':'application/json'})},body:form?body:JSON.stringify(body)}}
 const r=await fetch('/api/detail'+path,opt);let value=await r.json().catch(()=>null)
 if(!r.ok||!value)throw Error(value?.error||'本机任务未完成，请重新打开工作台。')
 return value
}
async function load(pid=''){
 data=await api(pid?'?pid='+encodeURIComponent(pid):'')
 p=data.case;openId='';paint()
}
function chime(){
 if(!volume)return
 try{
 const a=new AudioContext(),f=a.createOscillator(),g=a.createGain()
 g.gain.setValueAtTime(.00001,a.currentTime);g.gain.exponentialRampToValueAtTime(.045,a.currentTime+.006)
 f.frequency.setValueAtTime(680,a.currentTime);f.frequency.exponentialRampToValueAtTime(440,a.currentTime+.085)
 g.gain.exponentialRampToValueAtTime(.00001,a.currentTime+.17);f.connect(g);g.connect(a.destination);f.start();f.stop(a.currentTime+.18);f.onended=()=>a.close()
 }catch{}
}
async function action(url,body,after=null,msg=''){
 if(busy)return
 busy=true
 const watch=url.endsWith('/make'),coaching=url.endsWith('/coach'),draw=watch||coaching||url.endsWith('/clip')||url.endsWith('/inspect')
 if(draw){
 $('#step').textContent=coaching?'本机编导正在比较三题开头':watch?'复查素材和台词':url.endsWith('/clip')?'本机转码，移除原声':'本机模型正在看三个时间点'
 $('#progress p').textContent=watch?'正在本机制作。若中途关闭页面，稍后可回来查看成片记录。':coaching?'根据选定用途和受众关注词挑选开头。建议只供你审阅，原稿暂时不变。':url.endsWith('/clip')?'转码只使用本机资源，原始文件不会被改写。':'只看三个时间点。观察结果需要自己核对，不能据此证明动作和数量。'
 $('#load').removeAttribute('value');progress.showModal()
 if(watch)tm=setInterval(async()=>{try{const q=await api('/'+p.id+'/job');if(q.busy){$('#step').textContent=q.step;$('#load').value=q.progress/100}}catch{}},660)
 }
 try{
 data=await api(url,body);p=data.case
 if(dialog.open)closer()
 if(after)after(data)
 paint()
 if(msg)toast(msg)
 if(watch)chime()
 }finally{busy=false;clearInterval(tm);if(progress.open)progress.close()}
}
progress.addEventListener('cancel',e=>e.preventDefault())
const change=(actionName,role,extra={},after,msg)=>action('/'+p.id+'/change',{action:actionName,role,rev:p.rev,...extra},after,msg)
const tabs=[['ideas','分题与脚本','notebook-text'],['clips','素材与补拍','images'],['results','成片与交接','clapperboard']]
function header(){
 let ready=data.scripts.filter(s=>s.missing.length===0).length
 return `<section class="summary"><div>
 <div class="row muted">${tag(p.demo?'三维演示':p.illustration?'上传的示意片':p.link?.practice?'练习用片':'自有原片',p.demo||p.illustration||p.link?.practice?'blue':'green')}<span>${esc(p.sku)}</span>${p.link?`<a class="alink" href="/#${esc(p.link.account)}/profile">${esc(p.link.account_name)} ${icon('arrow-up-right',14)}</a>`:''}</div>
 <h1>${esc(p.name)}<button class="swap quiet" data-click="projects" aria-label="切换项目">${icon('chevrons-up-down',20)}</button></h1>
 <div class="subline">${esc(p.audience||'衣服细节记录')} <span>·</span> ${ready} 道题有依据 <span>·</span> ${data.movies.length} 个成片版本</div>
 </div><div class="summary-tools">
 <div class="row" id="modes">${Object.entries(data.modes).map(([k,v])=>button('mode',v,'',p.mode===k?'on':'',k,`aria-pressed="${k===p.mode}"`)).join('')}</div>
 ${button('create','我的衬衫','plus','white')}
 </div></section>
 <div class="tabs"><nav>${tabs.map(([name,label,ic])=>`<button data-click="tab" data-v="${name}" class="${page===name?'here':''}">${icon(ic)}${label}${name==='results'&&data.movies.length?`<small>${data.movies.length}</small>`:''}</button>`).join('')}</nav>
 <div class="row mini">${button('assistant','查缺镜','lightbulb','quiet')+button('log','记录','history','quiet')}</div></div>`
}
function ideas(){
 let s=current(),k=s.key,t=data.catalog[k],pref=p.prefs[k],a=p.slots[k],has=!!a?.checked
 let firstMissing=s.missing[0],movies=data.movies.filter(m=>m.topic===k&&m.valid)
 let act=firstMissing?firstMissing in p.slots?button('asset','核对'+data.roles[firstMissing][0],'scan-eye','dark',firstMissing):p.demo?button('supplement',firstMissing==='cuff'?'补入袖扣近景':'补入示例镜头','plus','dark',firstMissing):button('upload','导入'+data.roles[firstMissing][0],'upload','dark',firstMissing):!p.batch?button('batch','按这三题写稿','notebook-pen','dark'):button('produce','核稿并制作','clapperboard','dark')
 if(s.issue)act=data.link_issue?button('linked','核对关联档案','shirt','dark'):button('options','调整用词','settings-2','dark')
 const back=p.returns?.[k]
 let questions=data.scripts.map((q,i)=>{
 const item=p.slots[q.key]||p.slots.whole
 const complete=p.batch&&!q.missing.length
 const status=q.issue?'待处理':q.missing.length?q.status:complete?'可制作':'可写稿'
 return `<button class="q ${k===q.key?'chosen':''}" data-click="topic" data-v="${q.key}" aria-pressed="${k===q.key}">
 <span class="qimage">${item?vid(item):icon('camera')}<span>0${i+1}</span></span>
 <span class="qtext"><span class="row"><b>${data.catalog[q.key].name}</b>${tag(status,q.issue||q.missing.length?'amber':'green')}</span>
 <span>${esc(q.question)}</span></span>${icon('chevron-right',17)}</button>`
 }).join('')
 const cueNames=['开头','引入','找位置','提问','答案','结尾']
 let footage=s.dependencies.map(r=>button('asset',data.roles[r][0],p.slots[r]?.checked?'check':'circle-alert',p.slots[r]?.checked?'source':'source lack',r)).join('')
 const stage=p.batch?`<ul class="cue">${s.lines.map((line,i)=>`${i===4?`<li class="timed">${icon('timer',15)} 给观众留 ${pref.wait} 秒，再揭晓</li>`:''}<li><small>${cueNames[i]}</small><span class="${line?'':'accent'}">${esc(line||'核实近景后再填答案')}</span></li>`).join('')}</ul>`:
 `<div class="explain"><h3>${has?'这个问题有画面依据':'还需要什么画面？'}</h3><p>${esc(has?s.answer+'。':data.roles[k][1])}</p>
 <p class="meta">${has?'写稿时会锁定这条观察，另外两题各用自己的镜头。':'整件图只能看到大概位置。没有这个角度，也可以先写其他两题。'}</p></div>`
 const focus=a||p.slots.whole
 return `<div class="study">
 <aside class="qlist"><div class="row spread"><h2>三个选题</h2><small>规则分题</small></div>
 <div class="qs">${questions}</div>
 ${!p.batch?button('batch','生成三题脚本','notebook-pen','dark full'):`<p class="done">${icon('check-check',17)}三道题已分别建稿，缺镜处留空</p>`}
 <div class="aipick">${button('coach-view',p.suggestions?'查看编导建议':'请本机编导挑开头','sparkles','white full')}</div>
 <div class="note">${icon('lightbulb',19)}<span>${p.demo?((p.slots.cuff?.checked?'每题只用已核过的示例画面。':'袖扣题还差一段近景。')+'本机编导只建议开头。'):'自己拍的片子先确认款色和可见的细节。没把握的答案可以先不填。'}</span></div>
 </aside>
 <section class="paper"><div class="screen"><div class="frame">
 ${focus?vid(focus,'hero',true):`<div class="noimg">${icon('video',40)}<br>先导入竖屏原片</div>`}
 <span class="badge">${!a?'全件参考':a.builtin?'示例原片':'原片预览'}</span></div>
 <div class="tc">${focus?`<span>${esc(focus.filename)}</span><b>${sec(focus.end-focus.start)} s</b>`:'本机 · 9∶16'}</div></div>
 <div class="script"><div class="row spread">
 <span class="eyebrow">第 0${data.scripts.indexOf(s)+1} 题　/　${esc(t.name)}</span>
 ${button('options','制作设置','sliders-horizontal','quiet')}
 </div><h2>${esc(t.question)}</h2>
 <div class="sources">${footage}</div>
 ${back?`<div class="warn">第 ${back.rank} 版 · ${timeLabel(back.point)}退回<br>${esc(back.reason)} ${esc(back.note)}</div>`:''}
 ${stage}
 ${s.issue?`<div class="warn">${esc(s.issue)}</div>`:''}
 ${firstMissing&&p.batch?`<div class="warn">${esc(data.roles[firstMissing][1])}</div>`:''}
 <div class="bottom"><div class="row actions">${act}
 ${movies.length?button('movie','看成片','circle-play','white',movies[0].id):has?button('asset','核对画面','eye','white',k):button('tab','看补拍单','clipboard-list','white','clips')}</div>
 <small>${pref.width}p · ${pref.voice==='none'?'仅字幕':'系统普通话'} · ${pref.wait} 秒留时 · 本地保存</small></div>
 </div></section></div>
 ${k==='cuff'&&p.demo&&a?`<div class="suggest"><span>${icon('scissors',18)}${p.slots.move?'已经加入沿袖移动的镜头。':'想让观众跟着画面找到袖口，可以补上一条过渡。'}</span><div class="row">
 ${!p.slots.move?button('supplement','补入移动镜头','plus','white','move'):''}
 ${a.builtin!=='06'?button('long','换成 8 秒放大版','focus','white','cuff'):button('supplement','换回 6 秒近景','rotate-ccw','white','cuff')}</div></div>`:''}`
}


function needButton(k,title=''){
 const a=p.slots[k]
 return a?button('asset',title||(a.checked?'查看原片':'去核对'),a.checked?'eye':'scan-eye','white',k):p.demo?
 button('supplement',title||'补入示例','plus','white',k):button('upload',title||'导入原片','upload','white',k)
}
const roleName=r=>data.roles[r]?.[0]||'不清楚'
const roleUsers=r=>data.scripts.filter(s=>s.dependencies.includes(r)).map(s=>data.catalog[s.key].name)
function named(k){
 const a=p.slots[k];return a?.checked&&data.catalog[k]?data.catalog[k].labels[a.answer]:''
}
function clips(){
 const missing=Array.from(new Set(data.scripts.flatMap(s=>s.missing)))
 return `<section class="catalog"><div class="catalog-top"><div><span class="eyebrow">镜头清单</span><h2>${missing.length?'还需补齐或核对 '+missing.length+' 处':'三道题都有对应镜头'}</h2>
 <p>每题用整件和一个近景。沿袖移动可以选拍，仅用于寻找袖扣。</p></div>
 <div class="row actions">${button('list','保存拍摄单','file-down','white')+button('tab','回到脚本','notebook-text','dark','ideas')}</div></div>
 <div class="cards">${Object.entries(data.roles).map(([k,[name,desc,min]])=>{
 const a=p.slots[k], status=!a?(k==='move'?'选拍':'待补'):a.checked?'已核对':'待核对'
 return `<article class="take"><button class="poster" data-click="asset" data-v="${k}" aria-label="查看${name}">
 ${a?vid(a):`<span>${icon('camera',30)}<b>${p.demo?'补入演示片':'选择原片'}</b></span>`}
 <span class="time">${a?sec(a.end-a.start)+' s':'至少 '+min+' 秒'}</span></button>
 <div class="content"><div class="row spread"><h3>${name}</h3>${tag(status,a?.checked?'green':k==='move'&&!a?'':'amber')}</div>
 <p>${desc}</p><small>${named(k)?'已核 · '+named(k):a?esc(a.filename):k==='whole'?'三题共用':k==='move'?'没有也能出片':data.catalog[k].name}</small>
 <div class="row actions">${needButton(k)}${a?button('omit','移出','','quiet',k):''}</div></div></article>`
 }).join('')}
 <article class="take note-card"><span>${icon('hard-drive',28)}</span><h3>文件在本机</h3>
 <p>${p.demo?'演示片与自己的实拍分开保存。换成自己的衣服可以从整件和袖口两个镜头开始。':'原片转成静音竖屏副本。更换镜头后，相关成片需要重做，其他题目可以保留。'}</p>
 ${p.demo?button('create','新建自己的项目','plus','white'):button('help','查看拍摄说明','book-open','white')}</article></div></section>`
}
function prepList(){
 const content=[p.name+'　'+p.sku+'　'+data.modes[p.mode],p.notice,'按 9∶16 竖拍。整件和近景请用同款同色，近景保持清楚。','',
 ...Object.entries(data.roles).map(([k,[name,desc,min]])=>`${p.slots[k]?.checked?'已核':p.slots[k]?'待核':k==='move'?'选拍':'需补'}　${name}　至少 ${min} 秒\n${desc}\n用于${k==='move'?'袖扣过渡':roleUsers(k).join('、')}\n`)]
 const u=URL.createObjectURL(new Blob(['\ufeff'+content.join('\n')],{type:'text/plain;charset=utf-8'}))
 const a=document.createElement('a');a.href=u;a.download='衣映-拍摄单.txt';a.click();setTimeout(()=>URL.revokeObjectURL(u),10000)
}
function filmStatus(f){
 return f.rework?tag('已退回','amber'):!f.valid?tag('需重剪','amber'):f.reviewed?tag('已核准','green'):tag('待验片','blue')
}
function results(){
 const f=pickmovie()
 if(!f)return `<section class="blank">${icon('clapperboard',40)}<h2>还没有成片</h2>
 <p>选一道有依据的题，核对台词后点「核稿并制作」。</p>${button('tab','选一道题','notebook-text','dark','ideas')}</section>`
 const versions=`<aside class="qlist"><div class="row spread"><h2>本地版本</h2><small>${data.movies.length} 条</small></div>
 <div class="qs">${data.movies.map(m=>`<button class="q ${f.id===m.id?'chosen':''}" data-click="movie" data-v="${m.id}">
 <span class="qimage">${m.valid?`<img src="${file(m,'cover')}" loading="lazy" alt="">`:icon('file-clock',22)}</span>
 <span class="qtext"><span class="row"><b>${data.catalog[m.topic].name} · ${m.rank}</b>${filmStatus(m)}</span><span>${timeLabel(m.duration)}　${m.created.slice(5,16).replace('T',' ')}</span></span></button>`).join('')}</div>
 <div class="note">${icon('cloud-off',17)}<span>只做本地交接。可以回去改开头、换镜头或延长作答时间。</span></div></aside>`
 let body=`<section class="blank">${icon('history',32)}<h2>这版现在不能交接</h2><p>${esc(f.reason||'本题的要求、关联镜头或本地文件变了，需要重新核对。')}</p>${button('topic','回到本题','arrow-left','dark',f.topic)}</section>`
 if(f.valid){
 const t=f.proof
 const meta=`<details><summary>查看取材和检查记录</summary><div class="track">
 ${f.segments.map(s=>`<button class="line" data-click="seek" data-v="${s.a/24}"><span>${sec(s.a)}–${sec(s.b)} 秒</span><b>${s.label}</b><small>原片 ${sec(s.src)} 起</small></button>`).join('')}
 <p>倒计时 ${t.frames} 帧与原片中部逐帧比对，最大灰度均差 ${t.mae}，阈值 ${t.threshold}。框选处最大彩色均差 ${t.region_mae}，阈值 ${t.region_limit}。声音取中间 ${t.quiet} 秒检查。数量、部位、授权仍由人核对。</p>
 <small>文件指纹　${f.receipt.slice(0,16)}…</small></div></details>`
 const note=`<div class="timer-row"><div><small>给观众的时间 · ${f.wait} 秒</small>
 <strong>${sec(f.interval[0])} – ${sec(f.interval[1])} 秒</strong></div>${button('point','定位到倒计时','focus','white')}</div>`
 const preview=`<details id="copyReview"><summary>核对台词和发布文案</summary><p class="reviewText">${esc(current().lines.join('。 ').replace(/？。/g,'？'))}</p><pre>${esc(f.caption||'')}</pre></details>`
 const approved=`<section class="hand"><h3>${icon('badge-check')} 已核准，留在本机</h3>
 <p>交接包里有视频、封面、发布文字、剪辑记录和编辑用字幕。视频已有字幕，无需再叠一层。</p>
 <div class="row actions">${link(file(f,'bundle'),'下载交接包','dark')+button('files','分别保存','folder-open','white')}</div></section>`
 const verify=`<form data-form="review" class="checks">
 <p id="reviewHint" role="status">先完整播放，再展开上方文案，最后定位到倒计时。</p>
 ${checkbox('subject','画面是这一款色，部位和答案都对')+checkbox('timing','提问后有足够时间，声音和字没有提前揭晓')+checkbox('copy','已核过台词、声明和发布文字')}
 <div class="row actions"><button class="dark" id="confirmFilm" type="submit" disabled>${icon('check-check')}核准本版</button>
 ${button('topic','回去调整','pencil-line','white',f.topic)}</div><small id="pointMsg">尚未定位到留时段</small></form>`
 body=`<section class="paper output"><div class="screen"><div class="frame">
 <video id="preview" class="hero" src="${file(f,'film')}" poster="${file(f,'cover')}" controls playsinline preload="metadata"></video></div>
 <div class="tc"><span>${f.voice==='none'?'无配音':'合成配音'} · 24 帧/秒</span><b>${timeLabel(f.duration)}</b></div></div>
 <div class="script"><div class="row spread">${filmStatus(f)}${button('topic','调整本题','sliders-horizontal','quiet',f.topic)}</div>
 <h2>${esc(f.title)}</h2>${f.parent?`<small>来自第 ${f.parent.rank} 版的返修 · ${esc(f.parent.reason)}</small>`:''}${note}${preview}${meta}${f.reviewed?approved:verify}
 <div class="row">${button('rework','记下这一秒的问题并退回','undo-2','quiet')}</div></div></section>`
 }
 return `<div class="study">${versions}${body}</div>`
}
function paint(){
 const m=pickmovie()
 if(page==='results'&&m){openId=m.id;topic=m.topic}
 if(location.protocol==='http:'&&location.pathname==='/details')history.replaceState(null,'','/details?pid='+p.id)
 const stale=Object.keys(data.unavailable||{})
 const warning=stale.length?'<div class="warn">'+esc(stale.map(roleName).join('、'))+'的文件缺失或变动，请在素材页重新补入。</div>':''
 const relation=data.link_issue?`<div class="warn warnrel">${esc(data.link_issue)}${button('linked','核对关联档案','shirt','white')}</div>`:''
 root.innerHTML=header()+relation+warning+(page==='clips'?clips():page==='results'?results():ideas())
 if($('#preview')&&$('#pointMsg')){
 const player=$('#preview'),msg=$('#pointMsg'),copy=$('#copyReview'),accept=$('#confirmFilm'),hint=$('#reviewHint')
 let read=false,last=''
 const report=()=>{
 if(!player.isConnected)return
 if(copy.open)read=true
 const ok=player.paused&&!player.seeking&&player.readyState>=2&&player.currentTime*24>=m.interval[0]&&player.currentTime*24<m.interval[1]
 let seen=0,firstGap=null,edge=0
 for(let i=0;i<player.played.length;i++){
   const start=player.played.start(i),end=player.played.end(i)
   if(firstGap===null&&start>edge+.08)firstGap=edge
   edge=end;seen+=Math.max(0,Math.min(m.duration,end)-start)
 }
 const watched=seen>=m.duration-.12&&firstGap===null
 const next=!watched?'先完整播放本版。已看 '+Math.min(99,Math.floor(100*seen/m.duration))+'%'+(firstGap!==null?'，从 '+timeLabel(firstGap)+' 继续补看。':'。'):!read?'已播放完。请展开上方「核对台词和发布文案」。':!ok?'点「定位到倒计时」，停在看清细节的地方。':'逐项确认无误后，点「核准本版」。'
 if(next!==last){hint.textContent=last=next}
 accept.disabled=!(watched&&read&&ok)
 msg.textContent=`${timeLabel(player.currentTime)} · ${ok?'已停在留时段内':'请把画面停在倒计时内'}`;msg.className=ok?'accent':''
 }
 for(const event of ['timeupdate','seeked','pause','play','ended','loadeddata'])player.addEventListener(event,report)
 copy.addEventListener('toggle',report);report()
 }
}


const foot=(text,extra='')=>`<div class="foot">${extra}<button type="submit" class="dark">${esc(text)}${icon('arrow-right',17)}</button></div>`
function upload(k){
 const [name,desc,min]=data.roles[k]
 sheet('导入'+name,`<form data-form="upload" data-role="${k}">
 <p>${desc}</p><p class="meta">竖屏 MOV、MP4 或 M4V，${min} 至 60 秒，每段 300 MB 以内。保留原文件，在本机另存静音副本。</p>
 ${p.slots[k]?`<div class="warn">换片后需要重新核对，关联成片暂停交接。</div>`:''}
 <label class="field file-pick">选择视频<input type="file" required name="file" accept="video/quicktime,video/mp4,.mov,.mp4,.m4v"></label>
 ${checkbox('permission','我有权使用这段视频，已处理画面中人物的授权。')}${foot('导入并核对')}</form>`)
}
function observe(a,k){
 const seen=data.case.seen[a.id]
 return `<div class="observe"><div class="row spread"><b>本机视觉观察</b>
 ${data.model?button('inspect',seen?'再看三帧':'试读三帧','scan-eye','white',k):tag('未连接')}</div>
 ${seen?`<p>${tag(roleName(seen.view),seen.view===k?'green':'amber')} ${esc(seen.observation)}</p>
 <small>${esc(seen.model)} · ${seen.points.join(' / ')} 秒 · 仅作线索，不代替核对</small>`:
 `<p>${data.model?'按上次保存的时段取三帧，结果要自己核对。':'不影响手动核对。模型文件没有随便携包分发。'}</p>`}</div>`
}
function asset(k){
 const a=p.slots[k],t=data.catalog[k],[name,desc,min]=data.roles[k]
 if(!a){
 if(!p.demo)return upload(k)
 return sheet('补入'+name,`<p>${desc}</p><p>使用衣映自制三维演示片，只补这一处。</p><div class="foot">${button('supplement','补入演示','plus','dark',k)}</div>`)
 }
 box=a.rect?.length?[...a.rect]:null
 const mode=!!t&&!a.builtin
 const video=`<div class="view"><div class="filmarea"><video id="orig" playsinline muted preload="auto" src="${sv(a)}" aria-label="${name}"></video>
 ${t?`<div id="mark" class="${mode?'enabled':''}"><div id="selection" hidden></div></div>`:''}</div>
 <div class="row transport">${button('toggle','播放','play','white')}<input type="range" value="0" id="scrub" aria-label="原片播放位置" min="0" max="${a.frames-1}" step="1"><small id="clock">0.00</small></div>
 <small>${esc(a.filename)} · ${sec(a.frames)} 秒</small></div>`
 const timeField=(name,title,n)=>`<label class="field">${title}（秒）<input type="number" name="${name}" min="0" max="${(a.frames/24+.001).toFixed(3)}" step="any" required value="${(n/24).toFixed(3)}"></label>`
 const markInputs=mode?`<p class="hint">${icon('focus',17)}暂停后拖框，避开上下两块浅色字幕区。${k==='cuff'?'只框完整的一颗扣子。':'把要比对的细节整个框进去。'}</p>
 <div class="row spread"><small id="boxInfo"></small>${button('clear','清除选框','rotate-ccw','quiet')}</div>
 <label class="field">实际看到的是<select required name="answer"><option value="">请按画面选择</option>${t.labels.map((x,i)=>`<option value="${i}" ${a.checked&&a.answer===i?'selected':''}>${x}</option>`).join('')}</select></label>`:''
 const info=a.builtin?
 `<p>${esc(a.by)}</p>${named(k)?`<div class="note">${icon('badge-check')}<strong>${named(k)}</strong></div>`:''}<p>要用自己的片子，请在「我的衬衫」里新建项目。</p>
 <div class="row actions">${k==='cuff'?(a.builtin==='06'?button('supplement','切回 6 秒近景','rotate-ccw','white',k):button('long','换 8 秒放大版','focus','white',k)):''}${button('close','知道了','check','dark')}</div>`:
 `<form data-form="approve" data-role="${k}">
 <div class="pair">${timeField('start','从',a.start)+timeField('end','到',a.end)}</div><small>连续保留至少 ${min} 秒，核实整段都能看清。</small>
 ${markInputs}
 ${checkbox('rights','已有使用授权')+checkbox('same','与本项目款式、颜色一致')+checkbox('clear',t?'核对过整个区间，所框细节始终清楚，答案符合画面':'核对过整个区间，画面连续、清楚且符合用途')}
 ${foot(a.checked?'重新核准':'核准这段',button('upload','换原片','upload','white',k))}
 ${a.checked?`<p class="hint">重签或撤销后，需重新制作对应题目。</p>${button('uncheck','撤销这段核准','undo-2','quiet',k)}`:''}</form>`
 sheet(name,`<div class="asset-layout">${video}<div class="side"><div class="row spread">${tag(a.checked?'已核对':'等待核对',a.checked?'green':'amber')}<small>${esc(p.sku)}</small></div>
 <p>${desc}</p>${info}${observe(a,k)}</div></div>`,true)
 const orig=$('#orig'),scrub=$('#scrub'),mark=$('#mark')
 orig.addEventListener('loadedmetadata',()=>orig.currentTime=(a.start+a.end)/48,{once:true})
 const clock=$('#clock');orig.addEventListener('timeupdate',()=>{scrub.value=Math.floor(orig.currentTime*24);clock.textContent=orig.currentTime.toFixed(2)})
 const playButton=$('[data-click="toggle"]')
 orig.addEventListener('play',()=>playButton.innerHTML=icon('pause',16)+'暂停')
 orig.addEventListener('pause',()=>playButton.innerHTML=icon('play',16)+'播放')
 scrub.addEventListener('input',()=>{orig.pause();orig.currentTime=Number(scrub.value)/24})
 if(mark)showBox()
 if(!mode)return
 let start=null
 const point=e=>{
 const r=mark.getBoundingClientRect(),v=n=>Math.max(0,Math.min(n,1))
 return [v((e.clientX-r.left)/r.width),v((e.clientY-r.top)/r.height)]
 }
 mark.onpointerdown=e=>{if(!e.isPrimary)return;orig.pause();mark.setPointerCapture(e.pointerId);start=point(e)}
 mark.onpointermove=e=>{
 if(!start||!e.isPrimary)return
 const [x,y]=point(e),[x1,y1]=start
 box=[Math.min(x,x1),Math.min(y,y1),Math.abs(x-x1),Math.abs(y-y1)].map(v=>+v.toFixed(4));showBox()
 }
 mark.onpointerup=mark.onpointercancel=()=>{start=null}
}
function showBox(){
 const rect=$('#selection')
 rect.hidden=!box
 if(box)Object.assign(rect.style,Object.fromEntries(['left','top','width','height'].map((k,i)=>[k,box[i]*100+'%'])))
 if($('#boxInfo'))$('#boxInfo').textContent=box?'选框占画面宽 '+(box[2]*100).toFixed(1)+'%':'还没框选'
}
function options(){
 const t=data.catalog[topic],a=p.prefs[topic]
 const longer=p.returns?.[topic]?.kind==='wait'
 sheet(t.name+' · 制作设置',`<form data-form="style">
 ${prop('第一句','hook',t.hooks,a.hook)}
 <div class="pair">${prop('观众作答','wait',longer?{3:'延长至 3 秒'}:{2:'2 秒',3:'3 秒'},longer?3:a.wait)+prop('竖屏尺寸','width',{720:'720 × 1280',1080:'1080 × 1920'},a.width)+prop('字幕','skin',{ink:'深蓝与雾蓝',sage:'墨绿与浅绿'},a.skin)+prop('配音','voice',{none:'仅字幕',ting:'系统普通话'},a.voice)+prop('配乐','music',{none:'不加配乐',linen:'轻柔琴音'},a.music)}</div>
 <p class="meta">只有这道题会调整。长句与 3 秒留时可能需要更长的近景。若本机缺少普通话声音，可改用仅字幕。</p>
 ${foot('保存设置')}</form>`)
}
function produce(){
 const s=current(),pref=p.prefs[topic]
 sheet('制作前再看一遍',`<form data-form="produce"><p>${tag(data.modes[p.mode],'blue')}　${esc(p.name)}</p>
 <ol class="approve-list">${s.lines.map((v,i)=>`<li>${i===4?`<b>停 ${pref.wait} 秒</b>　`:''}${esc(v)}</li>`).join('')}</ol>
 <p>${s.dependencies.map(k=>roleName(k)+' · '+esc(p.slots[k].filename)).join('　 /　')}</p>
 <p class="meta">${pref.width}p · ${pref.voice==='none'?'无配音':'系统普通话'} · ${pref.music==='none'?'无配乐':'轻柔琴音'} · ${p.notice}</p>
 ${checkbox('checked','已经看过台词和原片，确认用这一版在本机制作。')}
 ${foot('开始制作',button('options','调整设置','settings-2','white'))}</form>`)
}


function create(itemId=''){
 sheet('我的衬衫',`<form data-form="new"><p>先建一件衬衫的档案。从整件正面和一段 6 秒近景就能开始。</p>
 ${data.account_items.length?prop('从账号选款（可选）','reference',Object.fromEntries([['','单独建档'],...data.account_items.map(i=>[i.product,(i.practice?'练习 · ':'')+i.account_name+' / '+i.name+' · '+i.number+' · '+i.color])]),itemId):''}
 <label class="field">款名<input name="name" required maxlength="32" placeholder="如 立领长袖衬衫"></label>
 <label class="field">款号和颜色<input name="sku" required maxlength="36" placeholder="如 A23 · 暖白"></label>
 <label class="field">想给谁看（本机提取关注词，供选择开头）<input name="audience" maxlength="80" placeholder="如 关注领口形状的顾客"></label>
 ${prop('这次的用途','mode',data.modes,'look')}
 <label class="check"><input type="checkbox" name="illustration"><span>素材含三维示意，片中加说明</span></label><p class="meta" id="linkHint"></p>
 <p class="meta">这三个问题只适合有领尖、门襟或袖扣的衬衫。有一处即可做对应题目。门店故事请用账号工作台。</p>
 ${foot('建立项目')}</form>`)
 const ref=dialog.querySelector('[name=reference]')
 if(ref){
 const changeItem=()=>{
 const link=data.account_items.find(i=>i.product===ref.value)
 for(let k of ['name','sku','audience']){
 const el=dialog.querySelector('[name='+k+']');el.disabled=!!link
 el.value=link?(k==='sku'?link.number+' · '+link.color:link[k]):''
 }
 $('#linkHint').textContent=link?'关联账号与这款衣服。使用上面的受众和账号禁词，不引用价格，不继承授权。原账号的运营记录不会被改动。':''
 }
 ref.onchange=changeItem;changeItem()
 }
}
function projects(){
 sheet('切换项目',`<div class="switcher">${data.projects.map(c=>`<button data-click="project" data-v="${c.id}">${icon(c.id===p.id?'circle-check':'shirt',23)}<span><b>${esc(c.name)}</b><small>${esc(c.sku)} · ${c.demo?'三维演示':'自有原片'} · ${c.id.slice(-4)}</small></span>${icon('chevron-right')}</button>`).join('')}</div>
 <div class="foot">${button('demo','另建三维演示','rotate-ccw','white')+button('create','我的衬衫','plus','dark')}</div>`)
}
function assistant(){
 const s=current(),m=data.movies.find(m=>m.topic===topic&&m.valid)
 sheet('本题还缺什么',`<div class="row">${tag('本机规则','green')}<b>${data.catalog[topic].name}</b></div>
 <p>${esc(s.question)}</p>
 ${s.dependencies.map(k=>`<div class="assist"><div><b>${roleName(k)}</b>　${tag(p.slots[k]?.checked?'已核对':p.slots[k]?'待核':'待补',p.slots[k]?.checked?'green':'amber')}
 <p>${data.roles[k][1]} 至少 ${data.roles[k][2]} 秒。</p></div>${needButton(k)}</div>`).join('')}
 <p class="note">${icon('lightbulb')}<span>${s.missing.length?'补齐本题缺的角度再下结论，其他有依据的题可以先做。':!p.batch?'画面已具备，先生成候选脚本。':m?m.reviewed?'这版已验片，可以备份本地交接包。':'已经合成，先完整播放，再看倒计时里的画面。':'核对六句台词，选好留时、配音和颜色，就能开始制作。'}</span></p>
 <small>只依据本机的片段和验片记录判断。没有平台作品或播放数据，不能推断观众反应。</small><div class="foot">
 ${m?button('movie','查看本版','circle-play','dark',m.id):!p.batch?button('batch','生成三题脚本','notebook-pen','dark'):button('tab','回到脚本','arrow-right','dark','ideas')}</div>`)
}
function help(){
 sheet('第一次做一条细节片',`<div class="help">
 <h3>1　先用演示片试一遍</h3><p>点款名旁的切换按钮，选择三维演示。选「袖扣数孔」，生成三题脚本。只有领口和下摆有答案，先补入袖扣近景。</p>
 <h3>2　挑开头，留时间</h3><p>在制作设置选开头、字幕和留时。默认仅字幕，支持系统普通话的电脑可以选配音。补一条沿袖移动镜头，找位置的台词也会跟着变。</p>
 <h3>3　做完要看画面</h3><p>核稿后在本机制作，等真正合成完成。先从头播放，再点「定位到倒计时」。停在小圆环出现的地方，看清部位和答案，核准后下载交接包。</p>
 <h3>4　再换成自己的原片</h3><p>用「我的衬衫」另建项目。选好整件与近景，在画面上拖框，选出自己看到的答案，再核对款色和授权。每段视频尽量多留两秒。</p>
 <h3>这些事仍要自己判断</h3><p>问题和台词按本机规则组合，视觉模型只提供观察。三维片无法证明试穿、用料或销量。这里不上传平台，也不会替你发布。</p></div>
 <label class="check"><input id="sound" type="checkbox" ${volume?'checked':''}><span>制作结束时轻响一声（只在本页）</span></label>
 <div class="foot">${button('projects','切换项目','folder-open','white')+button('close','知道了','check','dark')}</div>`)
 $('#sound').onchange=e=>{volume=e.target.checked;chime()}
}
function showFiles(){
 const m=pickmovie()
 if(!m?.valid||!m.reviewed)return
 sheet('分别保存',`<p>本地版 ${m.rank} · ${esc(m.title)}</p>
 <div class="filelinks">${Object.entries({film:'细节短片.mp4',cover:'封面.jpg',copy:'发布文案.txt',sub:'编辑用台词时间.srt',plan:'剪辑记录.json'}).map(([key,v])=>`<a class="btn white" href="${file(m,key)}" download="${v}">${icon('download') }${v}</a>`).join('')}</div><p class="meta">字幕已经印在视频里，SRT 只供后续编辑。</p>`)
}
const chooseTopic=k=>{page='ideas';topic=k}
function tab(next,v){
 if(dialog.open)closer()
 if(next==='topic')chooseTopic(v)
 else if(next==='movie'){page='results';openId=v}
 else page=v
 paint()
}
async function dispatch(b){
 const name=b.dataset.click,v=b.dataset.v
 if(busy)return
 switch(name){
 case 'close':closer();break
 case 'tab':case 'topic':case 'movie':tab(name,v);break
 case 'mode':
 if(v===p.mode)return
 if(data.movies.some(m=>m.valid)){
 sheet('更换用途',`<p>切换到「${data.modes[v]}」会重写三题的引入和收尾。本项目当前成片将暂停交接。若想保留原项目，可以另建。</p>
 <div class="foot">${button('close','暂不更改','','white')+button('mode-ok','确认切换','','dark',v)}</div>`);return}
 case 'mode-ok':await change('mode',null,{mode:v},()=>page='ideas','已调整三题的开场和结尾');break
 case 'options':options();break
 case 'produce':produce();break
 case 'projects':projects();break
 case 'project':closer();page='ideas';topic='cuff';await load(v);break
 case 'create':create();break
 case 'linked':linked();break
 case 'link-ok':{
 const ref=accountItem();if(!ref)throw Error('无法找到旧款色，另建项目再试。')
 await change('refresh_link',null,{link:ref},null,'已核对关联版本，请重做相关视频');break}
 case 'coach-view':advice();break
 case 'coach':
 await action('/'+p.id+'/coach',{rev:p.rev})
 advice();break
 case 'adopt-hook':await change('use_suggestion',v,{id:p.suggestions.id},()=>chooseTopic(v),'只采用了这道题的开头');break
 case 'rework':returnDraft();break
 case 'demo':await action('/new',{demo:true},()=>{chooseTopic('cuff');openId=''},'已另建示例，原项目保留');break
 case 'batch':await change('batch',null,{},()=>page='ideas','三题已分别建稿，没依据的答案会留空');break
 case 'asset':asset(v);break
 case 'upload':upload(v);break
 case 'uncheck':await change('uncheck',v,{},null,'已撤销，相关成片需要重做');break
 case 'supplement':case 'long':await change('supplement',v,{long:name==='long'},null,roleName(v)+'已补入，脚本依据已更新');break
 case 'inspect':{
 const prior=dialog.querySelector('form[data-form=approve]')
 const backup=prior?{values:new FormData(prior),rect:box,at:$('#orig').currentTime}:null
 await action('/'+p.id+'/inspect',{rev:p.rev,role:v})
 asset(v)
 if(backup){
 const form=dialog.querySelector('form[data-form=approve]')
 for(const [name,value] of backup.values){
 const item=form.elements.namedItem(name);if(!item)continue
 if(item.type==='checkbox')item.checked=true;else item.value=value
 }
 if($('#selection')){box=backup.rect;showBox()}
 const play=$('#orig');play.addEventListener('loadedmetadata',()=>play.currentTime=backup.at,{once:true})
 }
 toast(p.log[0].what,p.log[0].what.includes('未成功'));break}
 case 'omit':sheet('移出'+roleName(v),`<p>这次制作不用这段。相关问题将重新核对，依赖这段的成片暂不能交接。电脑上的原文件不受影响。</p><div class="foot">${button('close','保留','','white')+button('remove','确认移出','','dark',v)}</div>`);break
 case 'remove':await change('omit',v,{},null,'已移出本次制作');break
 case 'help':help();break
 case 'assistant':assistant();break
 case 'list':prepList();break
 case 'files':showFiles();break
 case 'clear':box=null;showBox();break
 case 'toggle':{const a=$('#orig');if(a.paused)await a.play();else a.pause();break}
 case 'point':case 'seek':{
 const m=pickmovie(),player=$('#preview')
 player.pause();player.currentTime=name==='point'?(m.interval[0]+m.interval[1])/48:+v
 if(innerWidth<770)player.scrollIntoView({block:'center',behavior:'smooth'})
 break}
 case 'reload':location.reload();break
 case 'log':sheet('项目记录',`<p>本机保存最近 100 次变动。</p><div class="log">${p.log.map(x=>`<div><small>${x.when.replace('T',' ')} · ${esc(x.by)}</small><p>${esc(x.what)}</p></div>`).join('')||'项目刚建立，还没有改动。'}</div>`);break
 }
}
async function submit(form){
 if(busy)return
 const fd=new FormData(form),args=Object.fromEntries(fd),role=form.dataset.role
 switch(form.dataset.form){
 case 'new':
 if(args.reference)args.link=data.account_items.find(a=>a.product===args.reference)
 delete args.reference;args.illustration=fd.has('illustration')
 await action('/new',args,()=>{page='clips';topic='cuff';openId=''},'项目已建立，先导入整件和近景');break
 case 'return':{
 const f=pickmovie()
 await action('/'+p.id+'/return',{rev:p.rev,film:f.id,receipt:f.receipt,point:Number(args.point),reason:args.reason,note:args.note},()=>chooseTopic(f.topic),'已退回这一版，记下了返修位置')
 if(['opening','wait','format'].includes(args.reason))options()
 else if(args.reason==='source')asset(p.demo?topic:shotAt(f,Number(args.point)).role)
 else if(args.reason==='claim')asset(topic)
 break}
 case 'style':
 for(const k of ['wait','hook','width'])args[k]=Number(args[k])
 await change('style',topic,{options:args},null,'已保存本题设置');break
 case 'upload':{
 if(!fd.get('file').size)throw Error('选择一段可读取的视频。')
 if(fd.get('file').size>300*1024**2)throw Error('请选 300 MB 以内的视频。')
 fd.set('role',role);fd.set('rev',String(p.rev))
 await action('/'+p.id+'/clip',fd)
 asset(role);break}
 case 'approve':
 if(data.catalog[role]&&!box)throw Error('请在画面上拖框，标出要看的部位。')
 await change('approve',role,{id:p.slots[role].id,rights:fd.has('rights'),clear:fd.has('clear'),same:fd.has('same'),rect:box,start:args.start,end:args.end,answer:args.answer},null,'已核准'+roleName(role));break
 case 'produce':
 await action('/'+p.id+'/make',{rev:p.rev,topic,checked:fd.has('checked')},x=>{page='results';openId=x.made},'合成完成，先从头看一遍');break
 case 'review':{
 const m=pickmovie(),v=$('#preview')
 if($('#confirmFilm').disabled)throw Error($('#reviewHint').textContent)
 if(!v.paused||v.seeking||v.readyState<2)throw Error('请在倒计时内暂停画面后再核准。')
 if(v.currentTime*24<m.interval[0]||v.currentTime*24>=m.interval[1])throw Error('请点「定位到倒计时」，停在留时段内再核准。')
 await action('/'+p.id+'/review',{rev:p.rev,film:m.id,receipt:m.receipt,time:v.currentTime,subject:fd.has('subject'),timing:fd.has('timing'),copy:fd.has('copy')},null,'已核准本版，可以下载本地交接包');break}
 }
}
function handle(err){toast(err.message||'本次操作未成功，请检查本机服务。',true)}
document.addEventListener('click',e=>{const b=e.target.closest('[data-click]');if(b){e.preventDefault();dispatch(b).catch(handle)}})
document.addEventListener('submit',e=>{e.preventDefault();submit(e.target).catch(handle)})
load(initialURL.get('pid')||'').then(()=>{
 const related=data.account_items.find(v=>v.product===initialURL.get('item')&&v.account===initialURL.get('from'))
 if(related)create(related.product)
}).catch(e=>{
 root.innerHTML=`<div class="blank"><h2>暂时打不开项目</h2><p>${esc(e.message)}</p><a class="btn dark" href="/details">重新打开片场</a></div>`
})


function accountItem(){return data.account_items.find(a=>p.link&&p.link.product===a.product&&p.link.account===a.account)}
function linked(){
 const a=accountItem(),b=p.link
 const match=a&&['name','number','color','practice'].every(k=>a[k]===b[k])
 sheet('核对关联档案',`<h3>${esc(p.name)} · ${esc(p.sku)}</h3>
 <p>当前沿用 ${esc(b.account_name)} 的第 ${b.account_version} 版账号和第 ${b.product_version} 版商品资料。</p>
 ${match?`<p>现在为 ${esc(a.account_name)} · 账号第 ${a.account_version} 版 · 商品第 ${a.product_version} 版</p>
 <p>受众　${esc(a.audience||'未指定')}</p><p class="meta">沿用同一款色的镜头和人工核准，重新核对账号用词。已有成片需重新制作，不沿用价格。</p>`:'<p>没有找到完全相同的款名、款号和颜色。请新建项目，避免混用。</p>'}
 <div class="foot">${button('close','暂不处理','','white')+(match?button('link-ok','核对无误，更新资料','check','dark'):button('create','新建项目','plus','dark'))}</div>`)
}
function advice(){
 const choices=p.suggestions?.choices
 sheet('本机编导 · 挑一句开头',`<div class="row muted">${tag(data.modes[p.mode],'green')} ${esc(p.audience||'未填受众')}</div>
 <p>三道题各有三个备选开头。本机模型按用途和受众关注词挑选，只采用你点的那一句。建议不会填补缺镜，也不会改写答案。</p>
 ${choices?Object.entries(choices).map(([k,x])=>`<section class="assist"><div><small>${data.catalog[k].name} · ${data.scripts.find(s=>s.key===k).status}</small><h3>${esc(data.catalog[k].hooks[x.hook])}</h3><p>${esc(x.why)}</p></div>
 ${p.prefs[k].hook===x.hook?tag('正使用','green'):button('adopt-hook','用这句','check','white',k)}</section>`).join(''):''}
 ${choices?`<p class="meta">${esc(p.suggestions.model)} · ${p.suggestions.when.replace('T',' ')}。替换本题开头后，相关成片需要重剪。</p>`:''}
 ${!data.model?`<p class="warn">本机模型未就绪。仍可在制作设置手选开头。模型权重未包含在试用包里。</p>`:''}
 <div class="foot">${button('options','手选本题开头','settings-2','white')+(!data.model?button('close','知道了','check','dark'):button('coach',choices?'重新建议':'请编导挑选','sparkles','dark'))}</div>`)
}
function shotAt(f,seconds){
 const frame=Math.min(f.segments.at(-1).b-1,Math.max(0,Math.floor(24*seconds)))
 return f.segments.find(s=>s.a<=frame&&frame<s.b)||f.segments.at(-1)
}
function returnDraft(){
 const v=$('#preview'),f=pickmovie()
 v.pause()
 sheet('记下问题，退回第 '+f.rank+' 版',`<form data-form="return">
 <p>${esc(f.title)}</p><div class="pair"><label class="field">发生在第几秒<input name="point" type="number" required step="any" min="0" max="${f.duration}" value="${Math.min(f.duration,v.currentTime).toFixed(3)}"></label>
 ${prop('要修改的地方','reason',f.fixes||data.fixes,'opening')}</div>
 <p id="fixGuide" class="note"></p>
 <label class="field">给自己留一句话（选填）<input name="note" maxlength="180" placeholder="如 快切得太早了，还没数完"></label>
 <p class="meta">本版及同一稿件的重复导出都会暂停交接。修好后重做并重新验片，保留原记录。${p.demo?'示例的答案固定，只有袖扣可换近景。':'需要重查答案或授权时，重新核准本题近景。'}${f.wait>=3?'当前已是最长的 3 秒，可调整画面或开头。':''}</p>
 ${foot('退回并去修改',button('close','保留本版','','white'))}</form>`)
 const editor=dialog.querySelector('form'),showGuide=()=>{
 const shot=shotAt(f,Number(editor.elements.point.value))
 const tips={source:p.demo?'可以在两段袖扣近景之间切换。':'将打开这一秒对应的原片。'+(shot.role==='whole'?'更换整件正面会影响三道题。':''),format:'更换字幕、配音、配乐或尺寸。',claim:'核过答案和授权后再签一次，改字幕不能代替核对。',wait:'把观察时间延长到 3 秒，原片太短时需换长镜头。',opening:'选择另一句开头，再检查其余五句。'}
 $('#fixGuide').textContent='这一秒用的是「'+roleName(shot.role)+'」。'+tips[editor.elements.reason.value]
 }
 editor.addEventListener('input',showGuide);showGuide()
}

