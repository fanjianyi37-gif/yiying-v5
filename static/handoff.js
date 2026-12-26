// Single source for account and single-item handoff. Never copy text from a stale card.
const esc=v=>String(v??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const times=(a,b)=>Number(a).toFixed(2)+' – '+Number(b).toFixed(2)+' 秒'
export function outURL(r,k,dl=false){
 return '/export/'+r.id+'/'+k+'?project='+encodeURIComponent(r.project)+'&seal='+encodeURIComponent(r.handoff.seal)+(dl?'&download=true':'')
}
async function call(r,key,data={}){
 const res=await fetch('/api/handoff/'+r.project+'/'+r.id+'/'+key,{method:'POST',headers:{'X-Yiying':'studio','Content-Type':'application/json'},body:JSON.stringify({...data,seal:r.handoff.seal})})
 const value=await res.json()
 if(!res.ok||value.error)throw new Error(value.error||'无法确认这版文件，请刷新。')
 return value
}
export async function approvedText(r){return (await call(r,'copy')).copy}
export function handoff(r){
 const h=r.handoff
 if(!h||r.stale)return ''
 const lead=h.demo?(h.signed?'已完成演练 · 仅限练习':'演示片 · 只供练习'):h.internal?'仅供内部预览':h.allowed?'已核准这一版':h.signed?'请核对另一版':'尚未核准交接'
 const note=h.internal||(h.demo?'可直接下载练习包，也可以体验完整审片。请勿用作真实宣传。':h.allowed?'交接时将重新核对来源、许可和本版文件。':h.signed?'门店和电商都核准后才能下载。切换到另一渠道检查对应成片。':'先看听这版成片。找到每句话对应的画面，逐镜标记后才能取走正式发布包。')
 const peer=h.paired&&h.peer?`<a href="/products#${r.project}/${r.mode==='shop'?'store':'shop'}/movie/${h.peer}">查看另一渠道</a>`:''
 return `<div class="handoff" data-release="${r.id}"><div class="hf-top"><strong>${esc(lead)}</strong><small>版本 ${h.seal.slice(0,7)}</small></div><p>${esc(note)}</p>${peer}
 <div class="hf-rail">${r.segments.map((s,i)=>`<button type="button" data-yy-time="${s.start_sec}"><small>0${i+1} · ${Number(s.start_sec).toFixed(1)} s</small>${esc(s.role)}</button>`).join('')}</div>
 <button type="button" class="btn small" data-yy-check>${h.signed?"查看核准记录与依据":"核对成片与依据"}</button>
 <div class="hf-msg" role="status" aria-live="polite"></div><div class="hf-pane"></div></div>`
}
const reg=new Map()
export function releaseSetup(r,refresh){
 if(!r)return
 reg.set(r.id,{r,refresh})
 while(reg.size>40)reg.delete(reg.keys().next().value)
}
function inspection(r,d){
 const h=d.status,readOnly=h.signed||h.internal,m=d.media
 const audio=({none:'无配音',original:'原片声音',qwen:'本机合成音',ting:'系统人声',mei:'系统人声'})[m.voice]||'检查声轨'
 const text=m.subtitle==='none'?'画面没有叠加字幕，请勿用 SRT 判断片中实际文字':'已选择叠加字幕，逐镜检查文字是否被挡住'
 const sig=d.record
 return `<span class="hf-verified">文件完整 · 包内 6 件及压缩包相符</span>
 <small>文件相符只说明文件未变。请独立确认画面和说法是否一致。</small>
 <div class="hf-counts"><b>${m.size.join(' × ')}　${m.frames} 帧　${Number(m.duration).toFixed(2)} 秒</b>
 <small>${audio} · ${m.music==='none'?'无背景音乐':'已选择配乐'}。${text}。</small>
 ${sig?`<div class="hf-signed">${h.demo?'演练':'核准'}　${esc(sig.reviewer)} · ${esc(sig.reviewed.replace('T',' '))}</div>`:''}
 </div>
 ${d.products.map(p=>`<p><b>${esc([p.sku,p.color,p.name,p.price,p.price_scope].filter(Boolean).join(' · '))}</b> ${esc([p.valid_from,p.valid_until].filter(Boolean).join(' 至 '))}</p>`).join('')}
 ${d.claims.length?`<details><summary>逐句核对 · ${d.claims.length} 项</summary>${d.claims.map(a=>`<p>${esc(a.location)} · ${esc(a.status)}<br>${esc(a.text)}<br><small>${esc([a.subject,a.condition,a.reason||a.source].filter(Boolean).join(' · '))}</small></p>`).join('')}</details>`:''}
 <div class="hf-clips">${r.segments.map((s,i)=>{
    const p=d.proofs[i],a=p?.check?.endpoint,u=d.usage[i]
    return `<div class="hf-segment"><button type="button" data-yy-time="${s.start_sec}">${i+1} · 成片 ${times(s.start_sec,s.end_sec)}　▷</button>
    <small>${esc(s.source)} · ${s.kind==='image'?'静态图片':'原片 '+times(s.source_in,s.source_out)}</small>
    <small>同一${s.kind==='image'?'张图':'原片时段'}也用于本账号或本款的 ${u.reuse} 个其他成片版本。${u.hold>.034?'尾部停帧 '+u.hold.toFixed(2)+' 秒，注意听画是否脱节。':''}</small>
    ${p?`<p>依据　${esc(p.fact)}</p>`:''}
    ${p?.check?.take?`<small>拍摄组　${esc([p.check.take,p.check.size,p.check.inner].filter(Boolean).join(' · '))}</small>`:''}
    ${p?.check?.quote?`<small>本人原话　${esc(p.check.quote)}</small>`:''}
    <p>台词　${esc(s.text||'无')}</p>
    ${a!=null?`<small>抬手完成约在成片第 ${(s.start_sec+a-s.source_in).toFixed(2)} 秒。核对手腕与字幕。</small>`:''}
    ${sig?`<button type="button" data-yy-time="${sig.marks[i]}" class="hf-jump">复看片中 ${Number(sig.marks[i]).toFixed(2)} 秒</button>`:''}
    ${readOnly?'':`<div class="hf-mark"><input type="number" title="这一镜可见事实的秒点" aria-label="第 ${i+1} 镜成片秒点" min="${s.start_sec}" max="${(s.end_sec-.001).toFixed(3)}" step="any" placeholder="成片秒点" data-yy-point required/><button type="button" data-yy-stamp>记下当前秒点</button></div>`}</div>`
 }).join('')}</div>
 ${readOnly?'':`<label>审核人<input data-yy-reviewer required maxlength="32" placeholder="姓名或内部代号"></label>${Object.entries(h.checks).map(([k,v])=>`<label class="hf-line"><input type="checkbox" data-yy-confirm="${k}">${esc(v)}</label>`).join('')}
 <button type="button" class="btn primary" data-yy-approve>${h.demo?'保存演练记录':'核准这版成片'}</button><small>只记录本次人工确认，不会上传或投稿。</small>`}`
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-release] button')
 if(!b)return
 const root=b.closest('[data-release]'),slot=reg.get(root.dataset.release)
 const msg=root.querySelector('.hf-msg')
 if(!slot){msg.textContent='请重开此成片。';return}
 const {r,refresh}=slot
 const v=root.closest('.movie-detail,.movieLayout')?.querySelector('video')
 msg.textContent=''
 try{
    if(b.hasAttribute('data-yy-time')&&v){
      const paused=b.classList.contains('hf-jump')
      if(paused)v.pause()
      v.currentTime=+b.dataset.yyTime
      if(innerWidth<800)v.scrollIntoView({block:'center'})
      if(!paused){
         try{await v.play()}catch(error){
           if(error.name!=='AbortError')throw Error('无法播放本版视频。请先刷新并检查文件、授权和当前版本。')
         }
      }
      return
    }
    if(b.hasAttribute('data-yy-stamp')&&v){
      const input=b.previousElementSibling,at=Number(v.currentTime.toFixed(3))
      if(at<+input.min||at>+input.max)throw Error('请在对应镜头内暂停，再记下这个秒点。')
      input.value=at;v.pause();return
    }
    b.disabled=true
    if(b.hasAttribute('data-yy-check')){
       msg.textContent='正在校验来源和交付文件…'
       const data=await call(r,'inspect')
       if(!root.isConnected)return
       msg.textContent='';root.querySelector('.hf-pane').innerHTML=inspection(r,data)
       b.hidden=true
    }else if(b.hasAttribute('data-yy-approve')){
       const marks=[...root.querySelectorAll('[data-yy-point]')]
       const reviewer=root.querySelector('[data-yy-reviewer]')
       for(const f of [...marks,reviewer])if(!f.reportValidity())return
       const checks=Object.fromEntries([...root.querySelectorAll('[data-yy-confirm]')].map(el=>[el.dataset.yyConfirm,el.checked]))
       await call(r,'approve',{checks,marks:marks.map(el=>Number(el.value)),reviewer:reviewer.value})
       if(root.isConnected)await refresh()
    }
 }catch(err){msg.textContent=err.message;msg.scrollIntoView({block:'nearest'})}
 finally{b.disabled=false}
})
