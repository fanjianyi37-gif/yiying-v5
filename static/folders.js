// File selection stays in the browser. Upload only individual files to the bound destination.
const mediaExt = /\.(?:jpe?g|png|webp|hei[cf]|avif|bmp|mp4|mov|m4v|webm|mkv|avi)$/i
const soundExt = /\.(?:mp3|aac|wav|m4a|flac|aiff|ogg)$/i
const maxItems = 1000, maxDepth = 8, maxBatch = 240
const unreadable = '无法完整读取文件夹。请检查读取权限，或展开文件夹后选择文件。'
const mixed = '请将文件夹和散选文件分开拖入。本次没有发送任何文件。'
const overflow = '单次最多检查 1,000 个条目、8 层目录和 240 份有效素材。请拆成小文件夹后再试。'
function stop(message) { throw new Error(message) }
function collector(audio) {
  let count = 0, eligible = 0
  const rows = []
  function mark(path, directory) {
    const parts = path.split('/')
    if (++count > maxItems || parts.length - (directory ? 0 : 1) > maxDepth) stop(overflow)
    if (parts.some(p => !p || p === '..' || p === '.' || p.includes('\0'))) stop(unreadable)
    if (parts.some(p => p.startsWith('.')) || parts.includes('__MACOSX')) {
      // Don't expose the names of skipped hidden files.
      rows.push({path:'隐藏项目', reason:'已忽略',file:null})
      return false
    }
    return true
  }
  function add(path, file) {
    if (!file || file.name !== path.split('/').at(-1)) stop(unreadable)
    const reason = !(mediaExt.test(file.name) || (audio && soundExt.test(file.name))) ?
      '此入口不支持该格式' : !file.size ? '空文件' : file.size > 750*1024*1024 ? '超过 750 MB' : ''
    if (!reason && ++eligible > maxBatch) stop(overflow)
    rows.push({path, file, reason})
  }
  function finish() {
    rows.sort((a,b) => a.path.localeCompare(b.path,'zh-CN',{numeric:true}))
    return {rows}
  }
  return {add,mark,finish}
}
function readPart(obj,key){
  return new Promise((resolve,reject)=>{
    const fail=()=>{clearTimeout(timer);reject(new Error(unreadable))}
    const timer=setTimeout(fail,12000)
    try { obj[key](value=>{clearTimeout(timer);resolve(value)},fail) } catch { fail() }
  })
}
export async function scanDrop(dt,audio=false,live=()=>true) {
  // Capture entries and ordinary files while the browser still grants access during drop.
  const items = Array.from(dt?.items || []).filter(i=>i.kind==='file')
  const files = Array.from(dt?.files || [])
  let entries
  try {
    entries=items.map(i=>(i.getAsEntry || i.webkitGetAsEntry)?.call(i))
  } catch { stop(unreadable) }
  if (entries.some(e=>e?.isDirectory)) {
    if(entries.some(e=>!e))stop(unreadable)
    if(entries.some(e=>!e.isDirectory))stop(mixed)
    if(files.length && files.length!==entries.length)stop(unreadable)
  } else {
    if (items.some((i,n)=>(i.getAsEntry || i.webkitGetAsEntry) && !entries[n]))stop(unreadable)
    if ((items.length && files.length!==items.length) || files.some(f=>!f.size && !f.type))stop(unreadable)
    return {files}
  }
  const list=collector(audio)
  async function visit(e, prefix) {
    if(!live() || !e?.name || e.name.includes('/') || (!!e.isDirectory === !!e.isFile))stop(unreadable)
    const path=prefix+e.name
    if(!list.mark(path,!!e.isDirectory))return
    if(e.isFile){
      const file=await readPart(e,'file')
      list.add(path,file)
      return
    }
    let reader
    try{reader=e.createReader()}catch{stop(unreadable)}
    for(;;) {
      if (!live())stop(unreadable)
      const part=await readPart(reader,'readEntries')
      if(!Array.isArray(part))stop(unreadable)
      if(!part.length)break
      for(const next of part)await visit(next,path+'/')
    }
  }
  for(const e of entries)await visit(e,'')
  return list.finish()
}
export function scanSelection(files,audio=false) {
  const list=collector(audio)
  const directories=new Map()
  for(const file of files){
    const path=file.webkitRelativePath
    if(!path || !path.includes('/'))stop(unreadable)
    const parts=path.split('/')
    if(parts.length-1>maxDepth)stop(overflow)
    let hidden=false
    for(let n=1;n<parts.length;n++){
      const sub=parts.slice(0,n).join('/')
      if(!directories.has(sub))directories.set(sub,list.mark(sub,true))
      if(!directories.get(sub)){hidden=true;break}
    }
    if(!hidden && list.mark(path,false))list.add(path,file)
  }
  return list.finish()
}

let epoch=0, active=null
export function invalidateSelection() {
  epoch++
  if(active?.dialog?.open)active.dialog.close()
  active=null
}
for(const evt of ['hashchange','popstate','pagehide'])window.addEventListener(evt,invalidateSelection)
export function selectionGuard(check) {
  const href=location.href, stamp=epoch
  return ()=>epoch===stamp && location.href===href && check()
}
export function folderBusy(){return !!active}
const el=(name,content,cls)=>{
  const element=document.createElement(name)
  if(content!=null)element.textContent=content
  if(cls)element.className=cls
  return element
}
function button(action,text,primary=false){
  const b=el('button',text,'btn'+(primary?' primary':''))
  b.type='button';b.dataset.folder=action
  return b
}
async function sendOne(opts,file) {
  const payload=new FormData()
  payload.append('file',file,file.name)
  if(opts.audio)payload.append('analyze',String(opts.analyze))
  let response,body
  try{
    response=await fetch(opts.upload,{method:'POST',headers:{'X-Yiying':'studio'},body:payload})
    body=await response.json()
  }catch{return {key:'待核对',text:'没有收到完整回执，先核对素材库。'}}
  if(!response.ok || body?.error){
    // A later operation, for example starting analysis, can fail after a successful import.
    return {key:response.status>=500||!body?.error?'待核对':'拒绝', text:body?.error||'请核对素材库。'}
  }
  if(body?.asset?.project!==opts.id || typeof body.asset.id!=='string' || !body.asset.id.trim() ||
     typeof body.duplicate!=='boolean' || typeof body.asset.sha!=='string' || !/^[a-f0-9]{64}$/.test(body.asset.sha))
    return {key:'待核对',text:'回执不完整或与目标不一致，请查看素材库。'}
  return {key:body.asset.repaired?'修复':body.duplicate?'重复':'新增',id:body.asset.id,sha:body.asset.sha,
    text:body.asset.repaired?'已按原件修复副本':body.duplicate?'已在当前素材库':body.job?'已提交识别任务':''}
}
async function readLibrary(opts) {
  try {
    const r=await fetch(opts.state,{cache:'no-store'})
    const body=await r.json()
    if(!r.ok || (body.project||body.account)?.id!==opts.id || !Array.isArray(body.assets))return null
    const found=new Map()
    for(const x of body.assets){
      if(typeof x?.id!=='string' || !x.id.trim() || x.project!==opts.id || found.has(x.id))return null
      found.set(x.id,x)
    }
    return found
  }catch{}
  return null
}
function review(rows,opts,session,live){
  if(!live())return
  const dialog=el('dialog'), heading=el('h2','确认文件夹素材')
  dialog.id='folder-import';heading.id='folder-title'
  dialog.setAttribute('aria-labelledby',heading.id)
  session.dialog=dialog
  const title=el('p','导入到「'+opts.label+'」','folder-dest')
  const info=el('p','相对路径仅在这里显示。只发送勾选的文件，不会自动核准。每个项目最多 240 份，重复项按内容判断。','folder-note')
  const list=el('div',null,'folder-list'),bar=el('div',null,'folder-bar')
  const controls=el('div',null,'folder-buttons'),count=el('p',null,'folder-summary')
  count.setAttribute('role','status')
  const chooseAll=button('all','全选'),chooseNone=button('none','全不选')
  const ok=button('confirm','开始导入',true),cancel=button('cancel','取消')
  bar.append(chooseAll,chooseNone)
  const files=[], skipped=rows.filter(r=>r.reason).length
  for(const row of rows) {
    const label=el('label',null,'folder-file')
    const result=el('span',row.reason||'','folder-result')
    const checkbox=el('input');checkbox.type='checkbox'
    checkbox.checked=!row.reason;checkbox.disabled=!!row.reason
    label.append(checkbox,el('span',row.path,'folder-path'),result)
    if(row.reason)label.classList.add('folder-skipped')
    else files.push({...row,checkbox,result})
    list.append(label)
  }
  if(!rows.length)list.append(el('p','文件夹为空。请选择包含素材的文件夹。','folder-note'))
  const summary=()=>{
    const n=files.filter(r=>r.checkbox.checked).length
    ok.disabled=!n
    count.textContent='已选 '+n+' / '+files.length+' 份，跳过 '+skipped+' 项'
  }
  for(const [b,value] of [[chooseAll,true],[chooseNone,false]])b.onclick=()=>{
    files.forEach(r=>{r.checkbox.checked=value});summary()
  }
  list.onchange=summary;summary()
  controls.append(cancel,ok);dialog.append(heading,title,info,bar,list,count,controls);document.body.append(dialog)
  let working=false,changed=false
  const close=()=>dialog.close()
  cancel.onclick=close
  dialog.oncancel=ev=>{if(working)ev.preventDefault()}
  dialog.onclose=()=>{
    const refresh=changed && live()
    dialog.remove()
    if(active===session)active=null
    if(refresh)Promise.resolve(opts.refresh()).catch(()=>{if(opts.valid())opts.notify('请重新打开当前素材库核对结果。')})
  }
  ok.onclick=async()=>{
    if(!live()||working||!dialog.open)return
    const chosen=files.filter(r=>r.checkbox.checked)
    if(!chosen.length)return
    working=true;bar.remove();cancel.disabled=true;ok.disabled=true
    let pause=false
    cancel.textContent='停止后续导入';cancel.disabled=false
    cancel.onclick=()=>{pause=true;cancel.disabled=true;cancel.textContent='正在收尾…'}
    list.onchange=null
    for(const r of files){r.checkbox.disabled=true;if(!r.checkbox.checked)r.result.textContent='未选'}
    const tally={'新增':0,'重复':0,'修复':0,'拒绝':0,'待核对':0,'未发送':chosen.length}
    const describe=()=>Object.entries(tally).filter(([k,v])=>k!=='修复'||v).map(([k,n])=>k+' '+n).join(' · ')+' · 跳过 '+skipped
    heading.textContent='正在导入';ok.textContent='请稍候'
    for(const [i,row] of chosen.entries()){
      if(!live())return
      if(pause){row.result.textContent='未发送';continue}
      count.textContent='正在检查 '+(i+1)+' / '+chosen.length+' 份'
      row.result.textContent='发送中'
      changed=true
      const status=await sendOne(opts,row.file)
      if(!live())return
      row.receipt=status
      tally[status.key]++;tally['未发送']--
      row.result.textContent=status.key+(status.text?' · '+status.text:'')
      if(status.key==='拒绝'||status.key==='待核对')row.result.classList.add('folder-problem')
      if(status.key==='待核对')pause=true
    }
    if(!live())return
    count.textContent=describe()
    const stored=await readLibrary(opts)
    if(!live())return
    for(const row of chosen){
      const res=row.receipt
      if(!res?.id)continue
      const actual=stored?.get(res.id)
      if(actual && actual.sha===res.sha)continue
      tally[res.key]--;tally['待核对']++
      row.result.classList.add('folder-problem')
      row.result.textContent='待核对 · 原回执为'+res.key+'，未能确认相同素材'
    }
    count.textContent=describe()
    info.textContent=(stored===null?'当前未能回读素材库，重新连接后请先核对。':'当前素材库共有 '+stored.size+' 份。')+
      (tally['待核对']?'存在回执缺失或与素材库不一致的文件。请按文件内容核对后再决定是否重试。':'已导入素材仍需核对用途和事实。')
    working=false
    heading.textContent='导入结果'
    const finish=button('finish','完成',true)
    controls.replaceChildren(finish);finish.onclick=close;finish.focus({preventScroll:true})
  }
  dialog.showModal();cancel.focus()
}
export function folderInput(opts,dt=null){
  if(active){opts.notify('正在检查另一批素材，请先处理该批。');return}
  const session={};active=session
  const live=()=>active===session && opts.valid()
  const release=()=>{if(active===session)active=null}
  const fail=err=>{if(live())opts.notify(err.message||unreadable);release()}
  function ready(data) {
    if(!live()){release();return}
    if(data.files){
      release()
      if(data.files.length)Promise.resolve(opts.ordinary(data.files)).catch(err=>{if(opts.valid())opts.notify(err.message||unreadable)})
    }else review(data.rows,opts,session,live)
  }
  if(dt){
    scanDrop(dt,opts.audio,live).then(ready).catch(fail)
    return
  }
  const picker=el('input')
  picker.type='file'
  if(!('webkitdirectory' in picker)){fail(Error('此浏览器不支持选文件夹。请展开文件夹后选择文件。'));return}
  picker.webkitdirectory=true;picker.multiple=true
  picker.oncancel=release
  picker.onchange=()=>{
    if(!live()||!picker.files.length){release();return}
    try{ready(scanSelection(picker.files,opts.audio))}catch(e){fail(e)}
  }
  try{picker.click()}catch(e){fail(e)}
}
