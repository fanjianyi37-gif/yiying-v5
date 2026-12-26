const root=document.getElementById('root')
const sheet=document.getElementById('sheet')
const toastEl=document.getElementById('toast')
const e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const cats={auto:'按名字判断',shirt:'衬衫与上衣',coat:'西装与外套',pants:'裤装与牛仔',dress:'连衣裙与半裙',knit:'针织与毛衫',general:'其他衣服'}

function toast(msg,bad=false){
  toastEl.hidden=false;toastEl.textContent=msg;toastEl.classList.toggle('bad',bad)
  clearTimeout(toastEl._t);toastEl._t=setTimeout(()=>toastEl.hidden=true,2800)
}
async function api(path,body,file){
  let opt={}
  if(file){
    const fd=new FormData();fd.append('file',file)
    opt={method:'POST',headers:{'X-Yiying':'studio'},body:fd}
  }else if(body!==undefined){
    opt={method:'POST',headers:{'X-Yiying':'studio','Content-Type':'application/json'},body:JSON.stringify(body)}
  }
  const res=await fetch(path,opt)
  const data=await res.json().catch(()=>({error:'本机没有返回内容。'}))
  if(!res.ok)throw new Error(data.error||'这一步没有完成。')
  return data
}
function parse(){
  const h=location.hash.replace(/^#\/?/,'')
  const [page,id]=h.split('/')
  return {page:page||'home',id}
}
function filmView(data){
  const f=data.film
  const checks=(f.checks||[]).map(c=>`<p class="warnline">第 ${e(c.clip)} 句：${e(c.reason)}</p>`).join('') || '<p class="okline">没有发现字幕在说画面证明不了的事。请你再看一遍。</p>'
  const lines=(data.clips||[]).map((c,i)=>`<div class="shot"><div><b>第 ${i+1} 句</b><p>${e(c.text||'（这句空着，因为没有依据）')}</p></div>
    <button class="btn" data-act="edit-line" data-id="${i}">改这一句</button></div>`).join('')
  return `<header class="top"><a class="brand" href="#/"><img src="/static/logo.svg" alt="">衣映</a>
    <a class="back" href="#/g/${e(data.garment.id)}">回到这件衣服</a></header>
    <main id="main" class="wrap">
      <h1>${e(f.title)}</h1>
      ${f.ai?'<p class="warnline">讲解由 AI 生成。没有生成一个穿着这件衣服的人。衣服画面是实拍。发布时请声明。</p>':''}
      <video id="movie" src="${e(f.play)}" controls playsinline style="width:min(360px,100%);background:#142820;border-radius:12px"></video>
      <p class="muted">请从头看到尾。没看完不能下载。</p>
      <section class="panel"><h2>字幕核对</h2>${checks}${lines}</section>
      <section class="panel"><h2>下载</h2>
        <p>${e(data.notice)}</p>
        <div class="row">
          <a class="btn primary ${data.can_download?'':'disabled'}" id="dl" href="${data.can_download?'/api/boss/films/'+e(f.id)+'/package?download=true':'#'}">下载成片、字幕、封面和文案</a>
          ${f.ai?'':`<button class="btn" data-act="human" data-id="${e(f.id)}">用数字人讲解</button>`}
        </div>
        <p class="muted">数字人只讲解，不穿这件衣服。衣服仍切实拍。</p>
      </section>
    </main>`
}
function go(hash){location.hash=hash}
function mediaWord(g){
  if(g.videos)return g.videos+' 段视频'
  if(g.images)return g.images+' 张图，还没有视频'
  return '还没有照片和视频'
}

function homeView(data){
  const cards=data.garments.map(g=>`<a class="card" href="#/g/${e(g.id)}">
    <div class="pic ${g.thumb?'':'emptyPic'}">${g.thumb?`<img src="${e(g.thumb)}" alt="">`:`<span>${e((g.color||g.name)[0]||'衣')}</span>`}</div>
    <div class="body">
      <div class="row">${g.sample?'<span class="pill warn">示例，不能当店里的货</span>':''}<span class="pill">${e(g.category)}</span>${g.color?`<span class="pill">${e(g.color)}</span>`:''}</div>
      <strong>${e(g.name)}</strong>
      <div class="meta">${e(mediaWord(g))} · ${g.films} 条成片</div>
      <div class="next">${e(g.next.text)}</div>
    </div></a>`).join('')
  const films=data.films.length?`<section class="panel"><h2>以前做好的片子</h2>
    <div class="thumbs">${data.films.map(f=>`<a class="thumb" href="#/g/${e(f.pid)}"><span>${e(f.garment)} · ${e(f.title)}</span></a>`).join('')}</div></section>`:''
  return `<header class="top"><a class="brand" href="#/"><img src="/static/logo.svg" alt="">衣映</a>
    <button class="btn primary" data-act="add">添加一件衣服</button></header>
    <main id="main" class="wrap">
      <section class="hero"><div class="eyebrow">今晚拍衣服</div>
        <h1>今天卖哪件衣服？</h1>
        <p>选一件。这件衣服今晚要拍什么、已经有的照片和视频、做好的片子，都在同一页。</p></section>
      ${data.garments.length?`<div class="grid">${cards}</div>`:`<div class="empty">还没有衣服。先添加今天要卖的那一件。</div>`}
      ${films}
      <p class="foot">${e(data.note)}</p>
    </main>`
}

function shotRow(s, sample){
  return `<div class="shot ${s.got?'got':''}">
    <div><b>${e(s.title)}</b>${s.locked?'<span class="pill">不能删</span>':''}${s.optional?'<span class="pill">有人能穿再拍</span>':''}
      <p>${e(s.where)}</p><small>拍 ${e(s.seconds)} 秒左右${s.got?' · 已有对应画面':''}</small></div>
    ${sample?'':`<div class="row"><button class="btn" data-act="edit-shot" data-id="${e(s.id)}">改这一条</button>${s.locked?'':`<button class="btn" data-act="del-shot" data-id="${e(s.id)}">删掉</button>`}</div>`}
  </div>`
}

function projectView(data){
  const g=data.garment
  const shotOpts=(data.sheet.shots||[]).map(s=>`<option value="${e(s.id)}">${e(s.title)}</option>`).join('')
  const assets=data.assets.length?data.assets.map(a=>`<div class="clip ${a.reject?'bad':''} ${a.ok?'ok':''}">
      <div class="thumb">${a.play?`<video src="${e(a.play)}" controls playsinline preload="metadata" data-watch="${e(a.id)}"></video>`:(a.thumbnail?`<img src="${e(a.thumbnail)}" alt="">`:'<div class="pic"></div>')}</div>
      <div>
        <b>${e(a.label_text)}</b> · ${e(a.title||a.name)}
        <p>${e(a.proof||'')}</p>
        ${a.reject?`<p class="warnline">${e(a.reject)}，这段不能拿去证明卖点。</p>`:(a.ok?'<p class="okline">你已确认，这段算进拍摄单。</p>':'<p class="warnline">还没确认，这段不算拍到。</p>')}
        ${g.sample?'':`<div class="row">
          <select data-act="label" data-id="${e(a.id)}">${[['flat','平铺'],['close','特写'],['tag','吊牌'],['size','尺码'],['worn','上身'],['other','其他']].map(([k,v])=>`<option value="${k}" ${a.label===k?'selected':''}>${v}</option>`).join('')}</select>
          <select data-act="shot" data-id="${e(a.id)}"><option value="">对应哪一条</option>${(data.sheet.shots||[]).map(s=>`<option value="${e(s.id)}" ${a.shot===s.id?'selected':''}>${e(s.title)}</option>`).join('')}</select>
          <button class="btn" data-act="reject" data-id="${e(a.id)}" data-val="不是这件衣服">不是这件</button>
          <button class="btn" data-act="reject" data-id="${e(a.id)}" data-val="拍糊了">拍糊了</button>
          <button class="btn" data-act="reject" data-id="${e(a.id)}" data-val="没拍全">没拍全</button>
          ${a.reject?`<button class="btn" data-act="reject" data-id="${e(a.id)}" data-val="">这段能用</button>`:`<button class="btn primary" data-act="confirm" data-id="${e(a.id)}" ${a.type==='video'?'disabled':''}>先看完，再确认这段能用</button>`}
        </div>`}
      </div></div>`).join('')
    :`<div class="empty">这件衣服还没有照片和视频。先按上面的单子去拍，拍完放进来。</div>`
  const reasons=(data.reasons||[]).map((r,i)=>`<div class="reason"><b>${i+1}. ${e(r.text)}</b><p>${e(r.why||'')}</p>
      ${g.sample?'':`<button class="btn" data-act="make" data-id="${e(r.id)}">今天先证明这句</button>`}</div>`).join('')
  const shots=(data.sheet.shots||[]).map(s=>shotRow(s,g.sample)).join('')
  const films=data.films.length?data.films.map(f=>`<p><a href="#/f/${e(f.id)}"><b>${e(f.title)}</b></a>　${e(f.duration?Math.round(f.duration)+' 秒':'')}${f.ai?' · 含 AI 讲解':''}</p>`).join('')
    :`<p class="muted">还没有做好的片子。</p>`
  return `<header class="top"><a class="brand" href="#/"><img src="/static/logo.svg" alt="">衣映</a>
    <a class="back" href="#/">今天卖哪件</a></header>
    <main id="main" class="wrap">
      <p class="back"><a href="#/">← 返回选衣服</a></p>
      <section class="hero"><div class="row">${g.sample?'<span class="pill warn">示例，不能当店里的货</span>':''}<span class="pill">${e(g.category)}</span>${g.color?`<span class="pill">${e(g.color)}</span>`:''}</div>
        <h1>${e(g.name)}</h1>
        <p>${e(data.sample_note||data.next.hint)}</p>
        <div class="row" style="margin-top:16px"><button class="btn primary" data-act="next">${e(data.next.text)}</button></div>
      </section>
      <div class="stats">
        <div class="stat"><b>${data.assets.length}</b><span class="muted">照片和视频</span></div>
        <div class="stat"><b>${data.missing.length}</b><span class="muted">还要补拍</span></div>
        <div class="stat"><b>${data.films.length}</b><span class="muted">成片</span></div>
      </div>
      <section class="panel" id="why"><h2>这件衣服为什么有人买</h2>
        <p class="muted">先看这几句。一条片子只证明其中一句。</p>${reasons}</section>
      <section class="panel" id="shoot"><h2>今晚拍哪几段</h2>
        <p class="muted">${e(data.sheet.note||'')}</p>
        ${data.can_say_fabric?'':'<p class="warnline">还没有吊牌画面。现在不能报成分。</p>'}
        ${data.can_say_size?'':'<p class="warnline">还没有尺码实测。现在不能推荐具体尺码。</p>'}
        <div class="shots">${shots}</div>
        ${g.sample?'<p class="muted">示例单子只供查看。要改，请添加店里自己的衣服。</p>':`<button class="btn" data-act="add-shot">再加一段要拍的</button>`}
      </section>
      <section class="panel" id="clips"><h2>把拍好的视频放进来</h2>
        ${g.sample?'<p class="muted">示例衣服不能放进店里的视频。请添加自己的衣服再导入。</p>':`<p class="muted">从电脑选文件，或让手机传到这台电脑。软件会先猜是平铺、特写、吊牌、尺码、上身还是其他。你看过画面并确认后，这段才算数。</p>
        <div class="row"><label class="btn primary">从电脑选视频或照片<input id="picker" type="file" accept="video/*,image/*" multiple hidden></label>
        <button class="btn" data-act="phone">用手机传过来</button></div>
        <div id="phoneBox"></div>`}
        <div class="clips">${assets}</div>
      </section>
      <section class="panel" id="film"><h2>做好的片子</h2>
        <p class="muted">先选今天要证明的那一句。一条片子只证明这一句。没有依据的话不会写进去。</p>
        <div class="row">
          <label>旁白 <select id="voice"><option value="none">仅字幕</option><option value="ting">本机旁白</option></select></label>
          <label>配乐 <select id="music"><option value="none">先不配乐</option><option value="linen">午后漫步</option><option value="soda">晴天节拍</option></select></label>
        </div>
        <div id="jobBox"></div>
        ${films}
      </section>
      <p class="foot">资料保存在本机。软件不会替你发到平台。</p>
    </main>`
}

function addForm(){
  sheet.innerHTML=`<form class="sheet" method="dialog" id="addForm">
    <h2 id="sheet-title">添加一件衣服</h2>
    <p class="muted">店里怎么叫就怎么写。尺码和价格可以以后再补。</p>
    <label class="field"><span>衣服名字</span><input name="name" maxlength="32" required placeholder="例如 店里那件黑裤"></label>
    <label class="field"><span>颜色，可空</span><input name="color" maxlength="24" placeholder="例如 黑色"></label>
    <label class="field"><span>这是哪一类</span><select name="category">${Object.entries(cats).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>
    <div class="row" style="margin-top:16px"><button class="btn" value="cancel">先不加</button><button class="btn primary" value="ok">加上这件</button></div>
  </form>`
  sheet.showModal()
}

function editShotForm(shot){
  sheet.innerHTML=`<form class="sheet" method="dialog" id="shotForm" novalidate>
    <h2 id="sheet-title">改这一条</h2>
    <input type="hidden" name="id" value="${e(shot.id)}">
    <label class="field"><span>拍什么</span><input name="title" maxlength="24" value="${e(shot.title)}" ${shot.locked?'readonly':''}></label>
    <label class="field"><span>拍哪里</span><input name="where" maxlength="80" value="${e(shot.where)}"></label>
    <label class="field"><span>拍几秒</span><input name="seconds" type="number" min="2" max="20" value="${e(shot.seconds)}"></label>
    ${shot.optional?`<label class="field"><span><input type="checkbox" name="need" ${shot.need?'checked':''}> 今天有人能穿，这段要拍</span></label>`:''}
    <div class="row" style="margin-top:16px"><button class="btn" type="button" data-close="cancel">不改了</button><button class="btn primary" value="ok">保存</button></div>
  </form>`
  sheet.dataset.shot='1'
  sheet.showModal()
}

function addShotForm(){
  sheet.innerHTML=`<form class="sheet" method="dialog" id="shotForm" novalidate>
    <h2 id="sheet-title">再加一段要拍的</h2>
    <input type="hidden" name="id" value="">
    <label class="field"><span>拍什么</span><input name="title" maxlength="24" placeholder="例如 口袋特写"></label>
    <label class="field"><span>拍哪里</span><input name="where" maxlength="80" placeholder="靠近拍，口袋和缝线都要看清"></label>
    <label class="field"><span>拍几秒</span><input name="seconds" type="number" min="2" max="20" value="5"></label>
    <div class="row" style="margin-top:16px"><button class="btn" type="button" data-close="cancel">不加了</button><button class="btn primary" value="ok">加上</button></div>
  </form>`
  sheet.dataset.shot='add'
  sheet.showModal()
}

async function draw(){
  const {page,id}=parse()
  try{
    if(page==='g'&&id){
      const data=await api('/api/boss/garments/'+id)
      root.innerHTML=projectView(data)
      document.title=data.garment.name+' · 衣映'
      window._boss=data
    }else if(page==='f'&&id){
      const data=await api('/api/boss/films/'+id)
      root.innerHTML=filmView(data)
      document.title=data.film.title+' · 衣映'
      window._film=data
      const movie=document.getElementById('movie')
      movie?.addEventListener('ended',async()=>{
        await api('/api/boss/films/'+id+'/watched',{})
        await draw()
      })
    }else{
      const data=await api('/api/boss')
      root.innerHTML=homeView(data)
      document.title='今天卖哪件衣服 · 衣映'
    }
  }catch(err){
    root.innerHTML=`<main class="wrap"><div class="empty"><p>${e(err.message)}</p><p><a href="#/">回到选衣服</a></p></div></main>`
  }
}

document.addEventListener('click',async ev=>{
  const closer=ev.target.closest('[data-close]')
  if(closer){sheet.close(closer.dataset.close);return}
  const btn=ev.target.closest('[data-act]')
  if(!btn)return
  const {id}=parse()
  if(btn.dataset.act==='add'){addForm();return}
  if(btn.dataset.act==='next'){
    const key=window._boss?.next?.key
    const target=key==='check'||key==='make'||key==='watch'?'clips':(key==='shoot'||key==='reshoot'?'shoot':'shoot')
    document.getElementById(target)?.scrollIntoView({behavior:'smooth',block:'start'})
    return
  }
  if(btn.dataset.act==='phone'){
    try{
      const info=await api('/api/boss/garments/'+id+'/phone',{})
      const box=document.getElementById('phoneBox')
      if(box)box.innerHTML=`<p>用手机打开这个地址，或扫码：</p><p><a href="${e(info.url)}" target="_blank" rel="noreferrer">${e(info.url)}</a></p>${info.qr?`<img src="${e(info.qr)}" alt="手机传入二维码" width="180">`:''}<p class="muted">传完后回到这一页刷新。只在店里的 Wi-Fi 下使用。</p>`
    }catch(err){toast(err.message,true)}
    return
  }
  if(btn.dataset.act==='make'){
    const voice=document.getElementById('voice')?.value||'none'
    const music=document.getElementById('music')?.value||'none'
    try{
      const started=await api('/api/boss/garments/'+id+'/film',{reason:btn.dataset.id,voice,music})
      const box=document.getElementById('jobBox')
      if(box)box.innerHTML='<p>正在本机做片子…</p>'
      for(let i=0;i<80;i++){
        await new Promise(r=>setTimeout(r,800))
        const job=await api('/api/boss/jobs/'+started.job.id)
        if(job.status==='done'&&job.film){go('#/f/'+job.film.id);return}
        if(job.status==='error')throw new Error(job.message||'片子没有做成。')
      }
      throw new Error('做片子的时间有点长，请稍后在成片里查看。')
    }catch(err){toast(err.message,true)}
    return
  }
  if(btn.dataset.act==='human'){
    try{
      const started=await api('/api/boss/films/'+btn.dataset.id+'/human',{})
      toast(started.ai_notice||'正在做讲解版')
      for(let i=0;i<80;i++){
        await new Promise(r=>setTimeout(r,800))
        const job=await api('/api/boss/jobs/'+started.job.id)
        if(job.status==='done'&&job.film){go('#/f/'+job.film.id);return}
        if(job.status==='error')throw new Error(job.message||'讲解版没有做成。')
      }
    }catch(err){toast(err.message,true)}
    return
  }
  if(btn.dataset.act==='edit-line'){
    const text=prompt('改这一句。没有依据的话不要写进去。', window._film?.clips?.[btn.dataset.id]?.text||'')
    if(text==null)return
    try{
      const started=await api('/api/boss/films/'+parse().id+'/edit',{clip:Number(btn.dataset.id),text})
      for(let i=0;i<80;i++){
        await new Promise(r=>setTimeout(r,800))
        const job=await api('/api/boss/jobs/'+started.job.id)
        if(job.status==='done'&&job.film){go('#/f/'+job.film.id);return}
        if(job.status==='error')throw new Error(job.message||'没有改成。')
      }
    }catch(err){toast(err.message,true)}
    return
  }
  if(btn.dataset.act==='confirm'){
    if(btn.disabled){toast('请先把这段视频看完。',true);return}
    try{
      await api('/api/boss/assets/'+btn.dataset.id,{ok:true})
      await draw()
    }catch(err){toast(err.message,true)}
    return
  }
  if(btn.dataset.act==='reject'){
    try{
      await api('/api/boss/assets/'+btn.dataset.id,{reject:btn.dataset.val})
      await draw()
    }catch(err){toast(err.message,true)}
    return
  }
  if(btn.dataset.act==='edit-shot'){
    const shot=(window._boss?.sheet.shots||[]).find(s=>s.id===btn.dataset.id)
    if(shot)editShotForm(shot)
    return
  }
  if(btn.dataset.act==='add-shot'){addShotForm();return}
  if(btn.dataset.act==='del-shot'){
    try{
      await api('/api/boss/garments/'+id+'/sheet',{action:'remove',id:btn.dataset.id})
      await draw()
    }catch(err){toast(err.message,true)}
  }
})
sheet.addEventListener('close',async()=>{
  const add=sheet.querySelector('#addForm')
  if(add&&sheet.returnValue==='ok'){
    const fd=new FormData(add)
    try{
      const g=await api('/api/boss/garments',{name:fd.get('name'),color:fd.get('color'),category:fd.get('category')})
      go('#/g/'+g.id)
    }catch(err){toast(err.message,true)}
    return
  }
  const form=sheet.querySelector('#shotForm')
  if(!form||sheet.returnValue!=='ok')return
  const {id}=parse()
  const fd=new FormData(form)
  try{
    if(!String(fd.get('title')||'').trim()||!String(fd.get('where')||'').trim())throw new Error('请写清拍什么、拍哪里。')
    if(sheet.dataset.shot==='add'){
      await api('/api/boss/garments/'+id+'/sheet',{action:'add',title:fd.get('title'),where:fd.get('where'),seconds:Number(fd.get('seconds')||5)})
    }else{
      await api('/api/boss/garments/'+id+'/sheet',{action:'update',id:fd.get('id'),title:fd.get('title'),where:fd.get('where'),seconds:Number(fd.get('seconds')),need:!!form.need?.checked})
    }
    await draw()
  }catch(err){toast(err.message,true)}
})
document.addEventListener('ended',ev=>{
  const video=ev.target.closest('video[data-watch]')
  if(!video)return
  const btn=document.querySelector(`button[data-act="confirm"][data-id="${video.dataset.watch}"]`)
  if(btn){btn.disabled=false;btn.textContent='我看过，这段能用'}
},true)
document.addEventListener('change',async ev=>{
  const picker=ev.target.closest('#picker')
  if(picker&&picker.files?.length){
    const {id}=parse()
    try{
      for(const file of picker.files)await api('/api/boss/garments/'+id+'/import',null,file)
      await draw()
    }catch(err){toast(err.message,true)}
    return
  }
  const sel=ev.target.closest('select[data-act="label"]')
  if(sel){
    try{
      await api('/api/boss/assets/'+sel.dataset.id,{label:sel.value})
      await draw()
    }catch(err){toast(err.message,true)}
    return
  }
  const shot=ev.target.closest('select[data-act="shot"]')
  if(shot){
    try{
      await api('/api/boss/assets/'+shot.dataset.id,{shot:shot.value})
      await draw()
    }catch(err){toast(err.message,true)}
  }
})
window.addEventListener('hashchange',draw)
draw()
