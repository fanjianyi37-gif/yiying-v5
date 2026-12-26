// Account-only local journal. No network calls beyond the studio API.
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const number=v=>v==null?'—':Number(v).toLocaleString('zh-CN',{maximumFractionDigits:3})
const pct=v=>v==null?'—':number(v)+'%'
const stamp=v=>esc(String(v||'').slice(0,19).replace('T',' '))
const now=()=>new Date(Date.now()+8*3600000).toISOString().slice(0,19)
const goal={life:'生活',learn:'经验',convert:'转化'}
const button=(op,label,key='',cls='')=>`<button type="button" class="jr-btn ${cls}" data-j="${op}" data-key="${esc(key)}">${esc(label)}</button>`
const opt=(value,label,selected=false)=>`<option value="${esc(value)}" ${selected?'selected':''}>${esc(label)}</option>`
const input=(label,name,value='',attrs='')=>`<label class="jr-field"><span>${esc(label)}</span><input name="${name}" value="${esc(value)}" ${attrs}></label>`
const field=(label,body)=>`<label class="jr-field"><span>${esc(label)}</span>${body}</label>`
const check=(label,name,required=true)=>`<label class="jr-check"><input type="checkbox" name="${name}" ${required?'required':''}><span>${esc(label)}</span></label>`
const actions=label=>`<div class="jr-actions">${button('cancel','取消')}<button class="jr-btn jr-main" type="submit">${esc(label)}</button></div>`
const hint=s=>`<p class="jr-hint">${esc(s)}</p>`
const warning=s=>`<p class="jr-warning">${esc(s)}</p>`
const table=(heads,body)=>`<div class="jr-scroll"><table><thead><tr>${heads.map(x=>`<th scope="col">${esc(x)}</th>`).join('')}</tr></thead><tbody>${body.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
const scope=(row,labels)=>`${esc(row.platform)} · ${esc(row.platform_account)} · ${row.channel==='shop'?'电商':'本地'} · ${goal[row.goal]} · ${esc(labels[row.metric])}`
const identifier=p=>`${p.title} · ${p.platform} / ${p.platform_account} · ${p.external_id||p.id}`
const stat=(caption,value)=>`<div><span>${esc(caption)}</span><strong>${esc(number(value))}</strong></div>`
const display=(k,v)=>['finish','bounce','hold'].includes(k)?pct(v):k==='avg'&&v!=null?number(v)+' 秒':number(v)
const empty=(title,detail)=>`<div class="jr-empty"><strong>${esc(title)}</strong>${hint(detail)}</div>`


const choices=(label,k,items,value='')=>field(label,`<select name="${k}" required>${Object.entries(items).map(([v,t])=>opt(v,t,v===value)).join('')}</select>`)
const box=(label,name,value)=>`<label class="jr-check"><input type="checkbox" name="${name}" ${value?'checked':''}><span>${esc(label)}</span></label>`
const adjacent=label=>`<span class="jr-state">${esc(label)}</span>`
const local=v=>v?.slice(0,19)||''
const bj=t=>t+'+08:00'
const dateInput='type="datetime-local" step="1" required'
const section=(title,body,key)=>`<section class="jr-section" data-part="${key}" tabindex="-1"><h3>${esc(title)}</h3>${body}</section>`
const labelProduct=(g,p)=>[p.main_product===g.id?'主推':'搭配',g.sku,g.color,g.name].join(' · ')
const traffic=(g,data)=>esc(data.traffic[g.traffic])
const labels=(o,data)=>`${data.basis[o.basis]} · ${data.traffic[o.traffic]}`

function history(p,data){
  const rows=data.observations.filter(o=>o.post_id===p.id).sort((a,b)=>b.as_of.localeCompare(a.as_of))
  const cols=Object.keys(data.labels).filter(k=>k!=='views')
  const actions=r=>{
    let html=''
    if(r.receipt)html+=`<a class="jr-link" target="_blank" rel="noopener" href="/api/journal/${encodeURIComponent(p.project)}/observations/${encodeURIComponent(r.id)}/receipt">查看凭据</a>`+button('forget','撤下凭据',r.id)
    if(p.active&&r.status==='pending')html+=button('accept','对比更正',r.id,'jr-soft')+button('reject','放弃更正',r.id)
    if(!p.demo&&p.active&&r.status==='active'&&p.external_id&&!r.receipt&&!r.window_note&&r.traffic!=='unknown')html+=button('receipt','核对凭据',r.id,'jr-soft')
    return html||'—'
  }
  const items=rows.map(o=>[o.window+' 小时',stamp(o.as_of),esc(labels(o,data)),number(o.views),number(o[p.metric]),
    esc(({pending:'更正待核',replaced:'旧版',rejected:'更正已放弃'})[o.status]||o.reason||(o.receipt?'已人工核对':'手记')),
    actions(o),...cols.filter(k=>k!==p.metric).map(k=>display(k,o[k])),pct(o.watch_pct),
    esc(o.source),stamp(o.collected_at),esc((o.receipt?.reference||'—')+(o.receipt?.rechecked_from?' · 已重核原图':'')),esc(o.receipt?.sha256?.slice(0,12)||'—')])
  return `<details class="jr-history" ${rows.some(o=>o.status==='pending')?'open':''}>
  <summary>历次取数与凭据（${rows.length}）</summary>
  <p>本地投稿号 <code>${esc(p.id)}</code>　成片版本 <code>${esc(p.render_id)}</code></p>
  ${items.length?table(['窗口','统计覆盖至','来源','播放量',data.labels[p.metric],'状态','核对',...cols.filter(k=>k!==p.metric).map(k=>data.labels[k]),'均看占比','录入','录入时刻','凭据说明','文件摘要前 12 位'],items):hint('还没有数据。')}
  <p>${p.events.map(v=>`${stamp(v.at)} ${({register:'登记',withdraw:'撤销',restore:'恢复',bind:'补号'})[v.op]} ${esc(v.external_id)}`).join('　·　')}</p>
  </details>`
}

function publications(data){
  const reasons=new Map(data.excluded.map(x=>[x.post_id,x.reason]))
  const rows=[...data.posts].sort((a,b)=>b.published_at.localeCompare(a.published_at))
  if(!rows.length)return empty('先登记一支作品',data.demo?'从已完成的示例中选择一条，使用虚构时间和数据练习。':'只登记你在平台已经发布的作品。可以稍后补填平台作品号。')
  return rows.map(p=>{
    const snapshots=data.latest_rows[p.id]||[]
    const buttons=p.active?button('observe','录入数据',p.id,'jr-soft')+(!p.external_id?button('bind','补号',p.id):'')+button('withdraw','撤销登记',p.id):button('restore','恢复登记',p.id)
    return `<article class="jr-post">
      <div class="jr-row"><div class="jr-title"><h4>${esc(p.title)}</h4>
      <p>${scope(p,data.labels)} · ${esc(p.column)}　${stamp(p.published_at)}</p>
      <p>平台作品号 ${esc(p.external_id||'尚未补号')}　片长 ${p.duration?number(p.duration)+' 秒':'未知'}</p>
      ${p.products?.length?hint(p.products.map(g=>labelProduct(g,p)).join('　')):''}</div>
      <div class="jr-actions">${buttons}</div></div>
      ${snapshots.map(o=>`<div class="jr-metrics">${adjacent(data.traffic[o.traffic])}<span>播放量 <b>${number(o.views)}</b></span><span>${esc(data.labels[p.metric])} <b>${number(o[p.metric])}</b></span>
      <span>均看 <b>${display('avg',o.avg)}</b></span><span>均看占比 <b>${pct(o.watch_pct)}</b></span><span>完播率 <b>${pct(o.finish)}</b></span>
      <small>截至 ${stamp(o.as_of)}</small>
      ${!p.demo&&p.active&&!o.receipt&&p.external_id&&o.traffic!=='unknown'?button('receipt','核对这份报告',o.id):''}
      ${snapshots.length>1?hint(o.reason||'已纳入栏目比较'):''}</div>`).join('')}
      <div class="jr-state ${reasons.has(p.id)?'jr-wait':''}">${esc(reasons.get(p.id)||'已纳入栏目比较')}</div>
      ${history(p,data)}</article>`
  }).join('')
}

function performance(data){
  const recs=data.suggestions.map((s,i)=>`<article class="jr-tip">
    <p>${scope(s,data.labels)} · ${traffic(s,data)} · ${s.window} 小时</p><h4>${esc(s.reason)}</h4>
    ${s.warnings.map(warning).join('')}${s.blockers.map(hint).join('')}
    ${s.can_apply?`<div class="jr-actions">${button('recommend','比较一条未来草稿',String(i),'jr-main')}</div>`:''}
    </article>`).join('')
  const columns=data.groups.map(g=>{
    const evidence=g.evidence.map((x,i)=>{
      const o=g.omissions[i]
      return [esc(x.title),esc(x.external_id||x.post_id),number(x.views),number(x[g.metric]),
              number(x[g.secondary]),number(x.versions),number(o.rate),
              o.same_direction===false?'打平或反转':o.display_tie?'显示并列':o.same_direction===true?'仍同向':'—',
              stamp(x.as_of),esc(x.render_id)]
    })
    return `<details class="jr-group"><summary><span><b>${esc(g.column)}</b>　${scope(g,data.labels)} · ${traffic(g,data)}</span>
      <strong>${g.n} 套　${number(g.rate)} / 千播</strong></summary>
      <p>${esc(data.labels[g.metric])} ${number(g.total)} ÷ 播放 ${number(g.views)} × 1,000。${g.eligible?'已达到每栏最低样本数。':'再积累 '+(data.min_works-g.n)+' 套不同内容。'}</p>
      ${g.warnings.map(warning).join('')}
      ${table(['作品','作品号','播放',data.labels[g.metric],data.labels[g.secondary],'同组版本数','去掉本组后每千播','方向','统计截至','成片版本'],evidence)}
      </details>`
  }).join('')
  const notices=data.notices.map(n=>`<p>${scope(n,data.labels)} · ${traffic(n,data)}　${esc(n.reason)}</p>`).join('')
  const raw=data.raw_groups.length?`<details class="jr-group"><summary>查看分窗手记合计 · ${data.raw_groups.length} 组</summary>
    ${hint('按整条作品累计，未排除重复创意或检查凭据。此处的算术结果不会调整排期。')}
    ${table(['栏目','同一口径','流量','主指标有值','主指标合计','对应播放','每千播'],data.raw_groups.map(g=>[esc(g.column),scope(g,data.labels),traffic(g,data),number(g.n),number(g.total),number(g.views),number(g.rate)]))}
    </details>`:''
  const changes=data.changes.map(c=>`<article class="jr-post">
    <h4>${esc(c.date+' '+c.time)}　${esc(c.before)} → ${esc(c.after)}</h4>
    ${hint('依据发布后 '+c.window+' 小时数据。仅切换栏目，保留原稿。'+(c.state==='undone'?'已撤销。':c.copy?'已另存原稿。':'记录待审。'))}
    ${c.state==='applied'&&c.stale?warning('建议依据已变化。请复核这次安排，系统没有改动后续作品。'):''}
    ${c.recovery_reason?warning(c.recovery_reason):''}
    ${c.state==='applied'?`<div class="jr-actions">${c.undo?button('undo','撤销这次安排',c.id):c.can_copy?button('copy','另存找回原稿',c.id):''}</div>`:''}
  </article>`).join('')
  return `${recs||(!columns?empty('还没有可比较的两组作品',data.demo?'演示区只提供分窗手记，不能据此调整排期。':'先补作品号，再核对对应时段的报告截图。没有凭据也能保留手记。'):'')}
      ${notices}${columns}${raw}${changes?' <h4 class="jr-changes">已采纳记录</h4>'+changes:''}`
}

function totals(p,o){
  if(!o)return ''
  const waiting=o.pending?'　待核 '+o.pending+' 笔':''
  if(p.channel==='store'){
    const c=o.counts
    return hint(c?`已登记且归属清楚的人数　咨询 ${c.ask} · 预约 ${c.booking} · 到店试穿 ${c.visit}${waiting}`:'还没有可核对的到店明细。'+waiting)
  }
  const text=x=>x?`${x.orders} 笔净单，${x.units} 件净售，净额 ${x.fen==null?'未知':(x.fen/100).toFixed(2)+' 元'}（已核 ${x.checked} 单）`:'未知'
  return hint('主推款已过退款期　'+text(o.final)+waiting)+(o.tentative?hint('退款期内或截止未核，暂计　'+text(o.tentative)):'')
}

function books(data,ledger){
  const items=data.posts.map(p=>{
    if(!p.active)return ''
    const terms=ledger.terms[p.id],shop=p.channel==='shop'
    const primary=p.products?.find(x=>x.id===p.main_product)
    const rows=ledger.rows.filter(r=>r.post_id===p.id)
    const noMain=shop&&!primary
    const history=rows.map(r=>{
      const f=r.fields
      const add=shop?f.lines.map(x=>`${x.line} · ${x.product==='other'?'其他款':p.products.find(g=>g.id===x.product)?.sku} · 订 ${x.quantity} 退 ${x.returns} 取消 ${x.cancelled}`).join('　'):ledger.stages[f.step]
      const state=r.reason||(shop?(f.through>=f.refund_due?'过退款期':'待结清'):'已登记')
      const revision=r.adjustment?hint('已更正 · '+r.adjustment.reason+' · '+r.adjustment.differences.join('，')):''
      return [esc(f.alias||'未记代号'),stamp(f.event_at),esc(add||'明细待补'),esc(state)+revision,shop?stamp(f.through):'—',shop?stamp(f.refund_due):'—',number(r.version),
       r.active?button('fix-bill','更新',r.id)+button('void-bill','撤销',r.id):'—']
    })
    const label=shop?'电商':'门店'
    return `<article class="jr-post"><div class="jr-row"><div class="jr-title"><h4>${label} · ${esc(p.title)}</h4>
      ${hint(p.platform+' · '+p.platform_account+' · '+(p.external_id||p.id)+(primary?'　'+labelProduct(primary,p):''))}
      ${noMain?hint('本片没有主推款，只保留作品总订单。'):terms?hint('归属期 '+terms.days+' 天，至 '+local(terms.until).replace('T',' ')+' 之前'+(shop?'。按下单后 '+terms.refund_days+' 天核对退款。':'')):hint('先约定这条作品的归属时间，之后逐笔登记。')}</div>
      ${noMain?'':terms?button('add-bill',shop?'登记一笔订单':'登记一次接触',p.id,'jr-soft'):button('terms','约定统计范围',p.id)}</div>
      ${totals(p,ledger.totals.find(r=>r.post_id===p.id))}
      ${terms?`<details class="jr-history"><summary>经营条件与明细（${rows.length}）</summary>
         ${hint(Object.entries(ledger.conditions).map(([k,v])=>v+' '+(terms.conditions[k]||'未知')).join('　'))}
         ${history.length?table(['代号','发生时间','内容','状态','退款统计至','退款期满','版本','操作'],history):hint('还没有明细。')}</details>`:''}</article>`
  }).join('')
  return section('门店与电商分开记',hint('自报明细独立核算，不写入栏目建议。作品总订单不能当成主推净单。仅登记已获得许可的信息，使用随机代号。咨询、预约和到店分别按人去重。')+(items||hint('登记第一支作品后，在这里记录咨询、预约、到店和订单退款。')),'books')
}

function intro(data,account,ledger) {
  const key=data.window
  return `<header class="jr-row jr-top">
      <div class="jr-title"><h2>${esc(account.name)} · 数据复盘</h2>
       <p>只保存本机记录。发布和获取报表仍需自己操作，均按北京时间填写。</p></div>
      <div class="jr-actions">${button('import','导入 CSV')}${button('observe','录入数据')}${button('post','登记投稿','','jr-main')}</div>
      </header>
      ${data.demo?warning('演示账号 · 请填写虚构数据。可以练习记账，不能依据这些数字改正式排期。'):''}
      <div class="jr-formhost"></div>
      <section class="jr-section"><div class="jr-row"><div class="jr-title">
        <h3>发布后 ${key} 小时</h3><p>统计范围为 ${data.since} 至 ${data.until} 发布的作品</p></div>
        <div class="jr-switch" aria-label="累计统计时长">${[24,72].map(n=>`<button type="button" data-j="window" data-key="${n}" aria-pressed="${n===key}">${n} 小时</button>`).join('')}</div>
      </div>
      <div class="jr-stats">${stat('本地投稿记录',data.posts.length)}${stat('纳入比较',data.posts.length-data.excluded.length)}${stat('未纳入',data.excluded.length)}${stat('可申请调整',data.suggestions.filter(s=>s.can_apply).length)}</div>
      ${hint('24 和 72 小时各自累计，不能相加。晚录可以，统计截止需准确。错时段和口径不明的数据保留在历次取数中。— 表示未知。')}
      <div class="jr-actions jr-jumps">${button('jump','看下周建议','ideas','jr-soft')}${button('jump','查门店与电商账','books','jr-soft')}</div>
      </section>
      <section class="jr-section"><div class="jr-row"><h3>投稿记录</h3>${button('refresh','刷新')}</div>
      ${hint('补作品号后，核对对应窗口的截图。均看占比会因重播超过 100%。完播率使用平台原值。')}
      ${publications(data)}</section>
      ${section('下周怎么试',hint('同平台、账号、渠道、目标、指标和流量来源分别比较。每支至少 '+data.min_views+' 播。同一组创意只算一次。三组只复测，四组起逐组剔除仍同向才可申请调整一条待审草稿。不能据此断定增长。')+performance(data),'ideas')}
      ${books(data,ledger)}`
}


export async function mount(root,{account,renders=[],renderId='',api,notify=()=>{}}){
  const url='/api/journal/'+encodeURIComponent(account.id)
  const area=document.createElement('div')
  area.className='journal'
  root.replaceChildren(area)
  let data,ledger,busy=false,csvFile,token,serial=0,versions=[],products=[],options=[]
  const host=()=>area.querySelector('.jr-formhost')
  const postBy=id=>data.posts.find(p=>p.id===id)
  const obsBy=id=>data.observations.find(o=>o.id===id)
  const billBy=id=>ledger.rows.find(r=>r.id===id)
  const displayErr=e=>{
    const msg=e?.message||'操作未完成，请核对输入。'
    const el=area.querySelector('[data-jerror]')
    if(el){el.textContent=msg;el.scrollIntoView({block:'nearest'})}
    else notify(msg,true)
  }
  async function load(win=24){
    const id=++serial
    const [result,records]=await Promise.all([api(url+'?window='+win),api(url+'/ledger')])
    if(root.firstElementChild!==area||id!==serial)return
    data=result
    ledger=records
    area.innerHTML=intro(data,account,ledger)
    csvFile=null;token=null;options=[]
  }
  function popup(kind,title,content,key=''){
    host().innerHTML=`<form class="jr-form" data-kind="${kind}" data-target="${esc(key)}">
      <h3>${esc(title)}</h3>${content}<p role="alert" data-jerror></p></form>`
    host().querySelector('input:not([type=hidden]),select,button')?.focus({preventScroll:true})
    host().scrollIntoView({block:'start'})
  }
  function recordFields(id){
    const post=postBy(id)
    if(!post)return
    const order=[...new Set(['views',post.metric,...Object.keys(data.labels)])]
    const fields=order.map(k=>{
      const pc=['bounce','hold','finish'].includes(k)
      const label=data.labels[k]+(pc?' (%)':'')+(post.metric===k?' · 主指标':'')
      const attrs='type="number" min="0" step="'+(pc||k==='avg'?'any':'1')+'" '+(pc?'max="100" ':'')+(k==='views'?'required':'placeholder="未知留空"')
      return input(label,k,'',attrs)
    }).join('')
    const due=new Date(Date.parse(post.published_at)+(data.window+8)*3600000).toISOString().slice(0,19)
    area.querySelector('.jr-entry').innerHTML=hint('分窗报告应覆盖到 '+due.replace('T',' ')+'。可以稍后抄录。若只看到截至当前的累计，请选“当时累计”，按真实截止时间留档。')+
      `<div class="jr-grid">${choices('这组数据来自','basis',{'':'选择统计口径',...data.basis})}
       ${input('统计覆盖到 · 北京时间','as_of','',dateInput+' data-due="'+due+'"')}
       ${choices('流量来源','traffic',{'':'请选择',...data.traffic})}${fields}</div><div class="jr-coverage" aria-live="polite"></div>`
  }
  function coverage(form,setTime=false){
    const cutoff=form.elements.as_of,due=cutoff.dataset.due
    if(setTime)cutoff.value=form.elements.basis.value==='report'?due:''
    const valid=form.elements.basis.value==='report'&&Date.parse(bj(cutoff.value))===Date.parse(bj(due))
    const message=!valid?'仅留档，不计入分窗合计。若稍后取得平台的分窗报告，请另录准确口径。':Date.parse(bj(due))>Date.now()?'还没到这个统计截止时刻。请等平台报告出来再记录。':'按报告截止时刻记录。新数值与已有记录冲突时，须另行核对才会生效。'
    form.querySelector('.jr-coverage').innerHTML=valid?hint(message):warning(message)
  }
  function versionInfo(id){
    const r=versions.find(v=>v.id===id)
    if(!r)return hint('请选择实际发布的成片版本。')
    const length=Number.isFinite(r.duration)?number(r.duration)+' 秒':'片长未知'
    const ids=r.plan.account.products||[]
    const assigned=r.plan.account.main_product||(ids.length===1?ids[0]:'')
    const names=ids.map(id=>products.find(g=>g.id===id)).filter(Boolean)
    const name=g=>[g.sku,g.color,g.name].join(' · ')
    const primary=names.find(g=>g.id===assigned)
    return `<strong>${esc(r.title)}</strong>${hint('计划 v'+r.plan.version+' · '+length+' · 成片号 '+r.id)}
      ${primary?hint('主推款 '+name(primary)):names.length>1?choices('选择本次主推款','main_product',{'':'核准主推，配件另列',...Object.fromEntries(names.map(g=>[g.id,name(g)]))}):''}`
  }
  async function postForm(){
    const current=await api('/api/accounts/'+encodeURIComponent(account.id))
    if(!root.isConnected||root.firstElementChild!==area||current.account.id!==account.id)return
    products=current.products||[]
    versions=current.renders.filter(r=>r.project===account.id&&r.plan?.project===account.id&&r.plan?.account&&
      r.stale===false&&r.handoff?.allowed===true&&(!renderId||r.id===renderId))
    if(!versions.length){
      host().innerHTML=warning('尚无符合条件的成片。请先查看授权、播放最终版本，正式作品还需完成交接。')+`<a class="jr-link" href="#${encodeURIComponent(account.id)}/movies">查看本账号成片</a>`
      return
    }
    const selected=renderId||(versions.length===1?versions[0].id:'')
    const rows=versions.map(r=>opt(r.id,'v'+r.plan.version+' · '+r.title+' · '+r.id,r.id===selected)).join('')
    popup('post','登记本地投稿',`<div class="jr-grid">
        ${field('成片版本',`<select name="render_id" required>${selected?'':opt('','请选择实际发布的版本',true)}${rows}</select>`)}
        ${input('平台','platform',data.posts[0]?.platform||'抖音','list="jr-platform" required maxlength="32"')}
        <datalist id="jr-platform"><option value="抖音"><option value="快手"><option value="视频号"><option value="小红书"></datalist>
        ${input('平台账号 · 请用固定账号 ID','platform_account',data.posts[0]?.platform_account||'','required maxlength="90"')}
        ${input('平台作品号 · 可稍后补填','external_id','','maxlength="100"')}
        ${input('实际发布时间 · 北京时间','published_at',data.demo?now():'',dateInput)}</div>
        <div class="jr-version" aria-live="polite">${versionInfo(selected)}</div>
        ${check('这支成片在同一账号另发过一次，需要新增记录','repeat',false)}
        ${check(data.demo?'我确认录入的是模拟投稿':'我已在平台实际发布这版成片，并核对了账号及时间','verified')+actions('保存登记')}`)
  }
  function inspect(obs,op){
    const p=postBy(obs.post_id),before=obsBy(obs.prior)
    const prior=op==='accept'||op==='reject'||(op==='receipt'&&before?.status==='replaced')
    const brief=hint(identifier(p)+' · '+labels(obs,data)+' · '+obs.window+' 小时 · '+local(obs.as_of).replace('T',' '))+
      table(['指标',...(prior?['原值']:[]),'本次'],Object.keys(data.labels)
      .filter(k=>obs[k]!=null||prior&&before?.[k]!=null)
      .map(k=>[esc(data.labels[k]),...(prior?[display(k,before?.[k])]:[]),display(k,obs[k])]))
    if(op==='receipt'){
      return popup(op,'核对对应的作品和时段',brief+warning('文件只存这台电脑。请先遮住个人信息，本工具不会自动识别或证明报告真伪。')+
        field('这支作品的分窗报告 · PNG 或 JPEG，最多 4 MB','<input type="file" name="file" accept="image/png,image/jpeg" required>')+
        input('报告位置和口径','reference','','placeholder="例如 作品分析页 · 发布后 24 小时自然流量" required maxlength="120"')+
        (prior?check('原图复核 · 原图正确，先前抄录有误。我已重新逐项核对同一作品、同一时段和同一流量来源的原图。使用新截图时无需勾选。','rechecked',false):'')+
        check('已逐项比对平台账号、作品号、这版成片、统计覆盖截止、流量来源和数字。截图已去除个人信息。','confirmed')+actions('保存人工核对记录'),obs.id)
    }
    const label={accept:'采用更正',reject:'放弃更正',forget:'撤下凭据'}[op]
    const message={accept:'保留旧版但只计新值。请重新提交报告。如果只是抄错数字，可单独复核原图。',reject:'保留原值和被放弃的更正记录。',forget:'删除这份本机截图，保留核对时间和记录摘要。相关比较需重新核对。'}[op]
    popup(op,label,brief+warning(message)+check('我确认这次操作','confirmed')+actions(label),obs.id)
  }
  function showChoice(key){
    const o=options[Number(key)]
    const g=o.context
    const roles=g.products.map(x=>labelProduct(x,g)).join('，')||'没有商品'
    host().querySelector('.jr-choice').innerHTML=`<div class="jr-tip">
      <strong>${esc(o.before)} → ${esc(o.after)}</strong>${hint('栏目编号 '+o.before_id+' → '+o.after_id)}
      ${hint(o.platform+' · '+o.platform_account+'　'+(o.channel==='shop'?'电商':'本地')+' · '+data.labels[o.metric]+' · '+roles)}
      ${hint('保留原题、受众和结尾。手选 '+o.selected+' 镜，已锁定 '+o.locked.length+' 项。'+(g.no_pitch?'继续禁止销售引导。':'销售设置不变。'))}</div>
      ${warning('原有候选保存在历史版本。新版本需重新查看和核准，不自动写稿、制作或发布。')}
      ${check('我确认这个项目只对应上面的平台账号，选题与手选镜头可沿用。','confirmed_account')}
      ${check('只切换这一条未来草稿的栏目和编号。','confirmed')}`
  }
  async function propose(s){
    const reply=await api(url+'/choices',{suggestion:{project:account.id,window:data.window,fingerprint:s.fingerprint}})
    options=reply.options
    const reasons=reply.reasons.length?hint('其他草稿暂不可选。'+reply.reasons.slice(0,3).map(x=>x.date+' '+x.time+' '+x.reason).join('　')):''
    if(!options.length){
      host().innerHTML=warning('暂无匹配的未来草稿。保留原安排，换商品或变更用途请另建稿件。')+reasons+button('cancel','知道了')
      host().scrollIntoView({block:'start'})
      return
    }
    popup('adopt','先比较，再决定',hint(s.reason)+choices('只选择一个位置','target',Object.fromEntries(options.map((x,i)=>[i,x.date+' '+x.time+' · '+x.before])),'0')+
      '<div class="jr-choice"></div>'+reasons+actions('采纳到一条草稿'))
    showChoice('0')
  }
  function billLine(p,row={},i=0){
    const goods=Object.fromEntries(p.products.map(g=>[g.id,labelProduct(g,p)]))
    const count='type="number" min="0" max="100000" step="1" required'
    const money='type="number" min="0" step="0.01" placeholder="未知留空"'
    return `<fieldset class="jr-item"><legend>商品行</legend><div class="jr-grid">
      ${input('行代号','line',row.line||'L'+(i+1),'required maxlength="30"')}
      ${choices('本行对应','product',{'':'请选择款色',...goods,other:'其他款 · 非本片主推'},row.product||'')}
      ${input('下单件数','quantity',row.quantity??1,'type="number" min="1" max="100000" step="1" required')}
      ${input('累计退款件数','returns',row.returns??0,count)}${input('取消件数','cancelled',row.cancelled??0,count)}
      ${input('实付元 · 已扣取消','paid',row.paid_fen==null?'':(row.paid_fen/100).toFixed(2),money)}
      ${input('已退元','refunded',row.refunded_fen==null?'':(row.refunded_fen/100).toFixed(2),money)}
      </div>${button('remove-line','移除此行')}</fieldset>`
  }
  function billForm(p,row){
    const shop=p.channel==='shop',terms=ledger.terms[p.id],v=row?.fields||{}
    const top=hint(identifier(p)+'　归属期 '+terms.days+' 天，至 '+local(terms.until).replace('T',' ')+' 之前。')+
      hint('用字母开头的代号，例如 G03。这个项目中同一人或同一笔订单应沿用代号，大小写视为相同。请勿填姓名、电话或原始订单号。')+
      `<div class="jr-grid">
       ${input(shop?'匿名订单代号':'匿名来访代号','alias',v.alias||'','maxlength="30" placeholder="未知可留空"')}
       ${input(shop?'下单时间':'接触时间','event_at',local(v.event_at),dateInput)}
       ${shop?input('确认退款统计至','through',local(v.through),dateInput):choices('本次环节','step',ledger.stages,v.step||'ask')}
       </div>`
    const detail=shop?hint('填写整单各商品行，更新时填写累计件数与退款。退款按下单后 '+terms.refund_days+' 天核对，提前取数只暂计。')+
      `<div class="jr-lines">${(v.lines||[]).map((x,i)=>billLine(p,x,i)).join('')}</div>`+
      button('add-line','添加商品行',p.id,'jr-soft')+box('已核完整订单明细，含配件、退货和取消。','complete',v.complete):
      box('对方同意按匿名代号统计。','consent',v.consent)
    const correction=shop&&row?choices('更新方式','adjustment',{normal:'正常补录或增加退款',...ledger.correction_reasons},'normal')+
      hint('若要提前统计截止、修改原下单时间或调低累计退款等，请在更新方式中选择更正原因。先显示差异，核对后再提交。'):''
    popup(row?'fix-bill':'add-bill',row?'更新整条明细':shop?'登记主推款订单':'登记门店接触',top+detail+correction+
      box('已有这支作品的来源依据。','source_known',v.source_known)+
      hint('许可或来源未核时仅作未知登记，不保留代号和商品行。同一订单被两支作品认领时暂不计入。')+
      check(data.demo?'这是演练数据。':'我已核对归属和这次填写的数字。','confirmed')+
      (correction?'<div class="jr-correction" aria-live="polite"></div>':'')+actions(row?'保存新版本':'保存明细'),row?.id||p.id)
  }

  function clearCorrection(form){
    const box=form?.querySelector('.jr-correction')
    if(!box)return
    box.replaceChildren()
    form.querySelector('button[type="submit"]').textContent=form.elements.adjustment.value==='normal'?'保存新版本':'查看更正差异'
  }

  async function open(op,key,node){
    const p=postBy(key)
    if(op==='jump'){
      const destination=area.querySelector('[data-part="'+key+'"]')
      destination?.focus({preventScroll:true})
      destination?.scrollIntoView({block:'start'})
      return
    }
    if(op==='cancel'){host().replaceChildren();csvFile=null;token=null;return}
    if(op==='refresh'||op==='window')return load(op==='window'?Number(key):data.window)
    if(op==='recommend')return propose(data.suggestions[Number(key)])
    if(op==='post')return postForm()
    if(op==='observe'){
      const active=data.posts.filter(v=>v.active)
      if(!active.length)throw Error('请先登记投稿或恢复原记录。')
      const current=p?.id||active[0].id
      popup(op,`录入 ${data.window} 小时数据`,
        field('选择投稿',`<select name="post_id" required>${active.map(v=>opt(v.id,identifier(v),v.id===current)).join('')}</select>`)+
        '<div class="jr-entry"></div>'+check('已核对统计时长、数值和单位。未填的指标不沿用旧值。','verified')+actions('保存数据'))
      return recordFields(current)
    }
    if(['bind','withdraw','restore'].includes(op)&&p){
      const label={bind:'补填平台作品号',withdraw:'撤销本地登记',restore:'恢复原记录'}[op]
      const fieldBody=op==='withdraw'?hint('撤销后暂不统计，历史取数保留。以后恢复时要重新核对依据。不会改动平台上的作品。'):
        (p.external_id?hint('沿用原作品号 '+p.external_id):input('平台作品号'+(op==='restore'?' · 选填':''),'external_id','','maxlength="100" '+(op==='bind'?'required':'')))
      return popup(op,label,hint(identifier(p))+fieldBody+actions(label),p.id)
    }
    if(op==='import'){
      csvFile=null;token=null
      return popup(op,'导入取数表',`<a class="jr-link" download href="${url}/template.csv">下载 CSV 模板</a>
        ${hint('先登记投稿。填本地投稿号，或同时填平台、平台账号、平台作品号。累计窗口填 24 或 72，统计截止时间须带时区，例如 2026-12-18T18:30:00+08:00。一次最多 500 条。')}
        ${hint('统计口径填 平台分窗报告、当时累计 或 口径不明。流量来源填 自然、付费 或 来源不明。旧模板缺项时只留档。')}
        <input type="file" name="file" accept=".csv,text/csv" required>${actions('核对预览')}`)
    }
    if(['receipt','forget','accept','reject'].includes(op))return inspect(obsBy(key),op)
    if(['copy','undo'].includes(op)){
      const c=data.changes.find(r=>r.id===key)
      const title=op==='copy'?'另存找回原稿':'撤销本次栏目切换'
      const detail=op==='copy'?`<div class="jr-grid">${input('新日期','date','','required type="date"')}${input('新时间','time',c.time,'required type="time"')}</div>`:''
      return popup(op,title,hint(c.date+' '+c.time+'　原栏目 '+c.before+'，采纳后 '+c.after)+detail+
        check(op==='copy'?'新建一份原栏目待审稿，不覆盖后来编辑。':'保留历史版本，只恢复这条草稿的原栏目。','confirmed')+actions(title),key)
    }
    if(op==='terms'){
      return popup(op,'约定这支作品的统计范围',hint(identifier(p))+
        warning('提交后本片沿用同一归属期，避免根据效果临时更改。自发布时间起算，按整天计，截止时刻不计入。')+
        `<div class="jr-grid">${input('归属天数','days','','type="number" min="1" max="365" step="1" required')}
        ${p.channel==='shop'?input('下单后核对退款的天数','refund_days','','type="number" min="1" max="365" step="1" required'):''}
        ${Object.entries(ledger.conditions).map(([k,v])=>input(v,k,'','maxlength="60" placeholder="未知留空"')).join('')}</div>`+
        check('已确认本次约定。','confirmed')+actions('保存统计范围'),key)
    }
    if(op==='add-bill')return billForm(p)
    if(op==='fix-bill'){const r=billBy(key);return billForm(postBy(r.post_id),r)}
    if(op==='void-bill'){
      const r=billBy(key)
      return popup(op,'撤销一条经营明细',hint(identifier(postBy(r.post_id))+'　'+(r.fields.alias||'未知')+'　'+local(r.fields.event_at).replace('T',' '))+
        check('保留历史记录，但不再计入。','confirmed')+actions('撤销这条明细'),key)
    }
    if(op==='add-line'){
      const lines=host().querySelector('.jr-lines')
      if(lines.childElementCount>=40)throw Error('每单最多 40 行。')
      clearCorrection(node.form)
      const existing=Array.from(lines.querySelectorAll('[name="line"]'),x=>x.value)
      let i=0
      while(existing.includes('L'+(i+1)))i++
      return lines.insertAdjacentHTML('beforeend',billLine(p,{},i))
    }
    if(op==='remove-line'){clearCorrection(node.form);return node.closest('.jr-item')?.remove()}
  }
  async function submit(form){
    const {kind,target}=form.dataset
    const raw=Object.fromEntries(new FormData(form))
    delete raw.verified
    let result, msg='记录已更新。'
    if(kind==='import'||kind==='confirm'){
      if(kind==='import')csvFile=raw.file
      const body=new FormData()
      body.append('file',csvFile)
      if(kind==='confirm')body.append('token',token)
      result=await api(url+'/csv',body)
      if(kind==='import'){
        token=result.token
        const rows=result.rows.map(r=>[esc(r.title),esc(r.platform),esc(r.platform_account),esc(r.external_id||r.post_id),
            r.window+' 小时',stamp(r.as_of),esc(labels(r,data)),...Object.keys(data.labels).map(k=>display(k,r[k])),r.duplicate?'已存在':r.status==='pending'?'更正待核':'新增'])
        popup('confirm','请核对导入内容',hint('预览不会写入。将新增 '+result.proposed+' 条，其中 '+result.pending+' 条为待核更正。')+
          table(['作品','平台','账号','作品号','累计窗口','统计截至','口径',...Object.values(data.labels),'操作'],rows)+
          check('我已核对投稿归属、统计时长和数值单位。','verified')+actions('确认导入'))
        return
      }
    }else if(kind==='post'){
      if((renderId&&raw.render_id!==renderId)||!versions.some(r=>r.id===raw.render_id))
        throw Error('请重新核对本账号要登记的成片版本。')
      raw.seal=versions.find(r=>r.id===raw.render_id).handoff.seal
      raw.repeat=raw.repeat==='on'
      raw.published_at=bj(raw.published_at)
      await api(url+'/posts',raw)
      msg='投稿已记入本机。'
    }else if(kind==='observe'){
      raw.window=data.window;raw.as_of=bj(raw.as_of)
      result=await api(url+'/observations',{rows:[raw]})
    }else if(['bind','withdraw','restore'].includes(kind)){
      const p=postBy(target)
      await api(url+'/posts/'+encodeURIComponent(p.id),{...raw,version:p.version,op:kind})
    }else if(['accept','reject','forget','receipt'].includes(kind)){
      const o=obsBy(target),p=postBy(o.post_id)
      if(kind==='receipt'){
        const body=new FormData(form)
        body.set('version',o.version);body.set('post_version',p.version)
        await api(url+'/observations/'+o.id+'/receipt',body)
        msg='凭据已存到本机，按人工核对结果重新计算。'
      }else{
        await api(url+'/observations/'+o.id+'/review',{op:kind,confirmed:raw.confirmed==='on',version:o.version,post_version:p.version})
        msg={accept:'已采用更正，旧值保留。请重新核对报告。',reject:'已放弃更正，原值保留。',forget:'已撤下这份截图。'}[kind]
      }
    }else if(kind==='adopt'){
      const o=options[Number(raw.target)]
      if(!o)throw Error('请重新比较未来草稿。')
      await api('/api/accounts/'+encodeURIComponent(account.id)+'/entries/'+o.target+'/adopt',
        {version:o.version,preview:o.token,suggestion:o.suggestion,confirmed:raw.confirmed==='on',confirmed_account:raw.confirmed_account==='on'})
      msg='只切换了一条未来草稿的栏目，仍需复核。'
    }else if(['undo','copy'].includes(kind)){
      const c=data.changes.find(r=>r.id===target)
      await api(url+'/changes/'+target,{...raw,version:c.version,op:kind,confirmed:raw.confirmed==='on'})
      msg=kind==='undo'?'本次栏目调整已撤销。':'已另存为草稿。'
    }else if(kind==='terms'){
      await api(url+'/ledger/'+target+'/terms',{...raw,post_version:postBy(target).version,confirmed:raw.confirmed==='on'})
      msg='已保存归属期和经营条件。'
    }else if(['add-bill','fix-bill','void-bill'].includes(kind)){
      const previous=kind==='add-bill'?null:billBy(target)
      const p=postBy(previous?.post_id||target)
      const body={post_version:p.version,confirmed:raw.confirmed==='on',op:previous?kind==='fix-bill'?'update':'void':'add'}
      if(previous)Object.assign(body,{record_id:previous.id,version:previous.version})
      if(body.op!=='void'){
        Object.assign(body,{alias:raw.alias,source_known:raw.source_known==='on',event_at:bj(raw.event_at)})
        if(p.channel==='shop'){
          body.complete=raw.complete==='on';body.through=bj(raw.through)
          body.lines=Array.from(form.querySelectorAll('.jr-item'),item=>Object.fromEntries(Array.from(item.querySelectorAll('[name]'),x=>[x.name,x.value])))
        }else Object.assign(body,{step:raw.step,consent:raw.consent==='on'})
      }
      const route=url+'/ledger/'+p.id+'/record'
      if(body.op==='update'&&p.channel==='shop'&&raw.adjustment!=='normal'){
        body.reason=raw.adjustment
        if(raw.confirm_adjustment!=='on'||!raw.correction_token){
          const preview=await api(route,{...body,op:'preview_correction'})
          const review=form.querySelector('.jr-correction')
          review.innerHTML=warning('尚未保存。请核实本次更正 · '+preview.preview.reason)+
            preview.preview.differences.map(hint).join('')+
            `<input type="hidden" name="correction_token" value="${esc(preview.token)}">`+
            check('我已重新核对整单，确认这些变动属实，旧记录留存。','confirm_adjustment')
          form.querySelector('button[type="submit"]').textContent='确认更正'
          review.scrollIntoView({block:'center'})
          return
        }
        Object.assign(body,{op:'correct',token:raw.correction_token})
      }
      const answer=await api(route,body)
      msg=answer.duplicate?'相同明细已存在，本次未重复登记。':answer.record.adjustment?'更正已登记，旧版明细留存。':'经营明细已更新。'
    }else throw Error('请重新打开复盘页面。')
    if(result)msg='新增 '+result.created+' 条观测，跳过 '+result.duplicates+' 条重复数据。'+(result.pending?'有 '+result.pending+' 笔更正需单独核实。':'')
    await load(data.window)
    if(['terms','add-bill','fix-bill','void-bill'].includes(kind)){
      const changed=kind==='fix-bill'||kind==='void-bill'?billBy(target)?.post_id:target
      const row=Array.from(area.querySelectorAll('[data-j="add-bill"]')).find(b=>b.dataset.key===changed)
      row?.closest('.jr-post')?.scrollIntoView({block:'center'})
    }else if(['adopt','copy','undo'].includes(kind))area.querySelector('[data-part="ideas"]')?.scrollIntoView({block:'start'})
    notify(msg)
  }
  async function perform(fn){
    if(busy)return
    busy=true
    area.setAttribute('aria-busy','true')
    try{await fn()}catch(e){displayErr(e)}
    finally{busy=false;area.removeAttribute('aria-busy')}
  }
  area.addEventListener('click',event=>{
    const b=event.target.closest('[data-j]')
    if(!b)return
    event.preventDefault()
    perform(()=>open(b.dataset.j,b.dataset.key,b))
  })
  area.addEventListener('submit',event=>{
    event.preventDefault();event.stopPropagation()
    perform(()=>submit(event.target))
  })
  area.addEventListener('input',event=>{
    const alert=event.target.form?.querySelector('[data-jerror]')
    if(alert)alert.textContent=''
    if(event.target.name!=='confirm_adjustment')clearCorrection(event.target.form)
  })
  area.addEventListener('change',event=>{
    const el=event.target
    if(el.name==='adjustment')clearCorrection(el.form)
    if(el.name==='render_id')area.querySelector('.jr-version').innerHTML=versionInfo(el.value)
    if(el.name==='post_id')recordFields(el.value)
    if(el.name==='target')showChoice(el.value)
    if(['as_of','basis'].includes(el.name))coverage(el.form,el.name==='basis')
  })
  area.innerHTML=hint('正在读取本地复盘…')
  try{
    await load()
    if(renderId&&root.isConnected&&data)await postForm()
  }catch(e){
    area.innerHTML=warning(e.message)+button('window','重新读取','24')
  }
}

