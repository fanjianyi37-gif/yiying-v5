import { $, $$, S, data, proj, shop, modeName, allModes, actions, pages, changes, inputs, e, icon, btn, ib, link, go, pill, head, section, empty, notice, opts, field, sel, formFields, foot, submit, pad, dur, mb, shortDate, weekday, after, img, clipImg, asset, visuals, planOf, renderOf, planned, active, sleep, uploader, fd, api, toast, modal, close, copy, confirmLeave, fetchState, draw, sync, urlFor, navigate, perform } from './ui.js';

const fmt=(n,unit='')=>n==null?'—':Number(n).toLocaleString('zh-CN',{maximumFractionDigits:2})+unit;
const goals=()=>shop()?['clicks','orders']:['leads','visits'];
const labels=()=>data().fields;
function comparisons(f){
 const a=f.current,b=f.previous,[lead,win]=goals();
 function kpi(k,name,ic,unit=''){
   const n=a[k],prev=b[k],delta=n!=null&&prev!=null?Math.round((n-prev)*100)/100:null;
   const compare=delta==null?'暂无可比数据':(!delta?'与前 7 天持平':'较前 7 天 '+(delta>0?'+':'')+fmt(delta,unit==='%'?' 个百分点':''));
   return `<div class="stat tile"><div>${icon(ic,16)}${e(name)}</div><strong>${fmt(n,unit)}</strong><small>${compare}</small></div>`;
 }
 const rates=[['bounce','2 秒跳出率'],['hold','5 秒留存率'],['finish','完播率'],['avg','平均播放秒数']];
 return `<div class="stats">
   ${kpi('count','近 7 天作品','film')+kpi('views','累计播放','eye')+kpi(lead+'_rate','每千播放'+labels()[lead],shop()?'mouse-pointer-click':'message-circle-more')+kpi(win+'_rate','每千播放'+labels()[win],shop()?'shopping-cart':'footprints')}
 </div><div class="compareGrid">
 <section class="surface">
   ${section('留存对比',`<div class="legend"><span>近 7 天</span><span>前 7 天</span></div>`)}
   ${rates.map(([k,t])=>{
     const m=k==='avg'?Math.max(a[k]||0,b[k]||0,1)*1.12:100,unit=k==='avg'?'s':'%';
     return `<div class="barGroup"><span>${t}</span><div class="tracks">${[a,b].map(period=>`<div><i><b style="width:${(period[k]||0)/m*100}%"></b></i><small>${fmt(period[k],unit)}</small></div>`).join('')}</div></div>`;
   }).join('')}
   <p class="hint">${e(f.caution)}</p></section>
 <section class="surface analysis"><div class="row"><span class="tone mint">${icon('lightbulb',20)}</span><h2>下轮怎么试</h2></div>
    <p>${e(f.reason)}</p><div class="hint">${f.direction!=='base'&&f.direction!=='topic'?'新计划的第 1、3、5、7 天调整结构，隔日保留原结构。选题会变化，不能当作严格的单变量实验。':'比较时请保持统计时长、分发方式和地区尽量一致。'}</div>
    ${S.simulating?'':btn('create','据此规划七天','calendar-plus-2','soft wide','week')}
 </section></div>`;
}
function records(rows,preview=false){
 const [lead,win]=goals(),keys=['views','finish','bounce','hold','avg',lead,win];
 if(preview)for(const k of ['clicks','orders','leads','visits'])if(!keys.includes(k)&&rows.some(r=>r[k]!=null))keys.push(k);
 return `<div class="tableBox"><table><thead><tr><th>作品 / 日期</th>${keys.map(k=>`<th>${labels()[k]}</th>`).join('')}${preview?'':'<th>操作</th>'}</tr></thead><tbody>
 ${rows.map(r=>`<tr><td><b title="${e(r.title)}">${e(r.title)}</b><small>${e(r.date||'沿用记录或今天')} · ${e(r.withdrawn?'已撤销 · 不计入':r.topic||r.source||'未分组')}</small><small title="${e(r.source_id)}">编号　${e(r.source_id||'未填')}</small></td>
 ${keys.map(k=>`<td class="${r.stale_fields?.includes(k)?'stale':''}" title="${r.stale_fields?.includes(k)?'较早的值，请补录，暂不纳入计算':''}">${fmt(r[k],['bounce','hold','finish'].includes(k)?'%':k==='avg'?'s':'')}</td>`).join('')}
 ${preview?'':`<td>${ib('recordUpdate','pencil-line','补录与修正',r.id)+ib('recordDelete','trash-2','删除记录',r.id,'dangerText')}</td>`}</tr>`).join('')}
 </tbody></table></div>`;
}
pages.review=()=>{
 const d=data(),rows=[...d.metrics].sort((a,b)=>b.date.localeCompare(a.date));
 const sim=S.simulating&&S.simulating.project===S.pid&&S.simulating.mode===S.mode?S.simulating:null;
 if(!sim)S.simulating=null;
 const actions=btn('csv','导入 CSV','file-spreadsheet')+(d.vision?btn('ocr','识别截图','scan-text'):'')+btn('newMetric','录入数据','plus','primary');
 return head('数据复盘',proj().name+' · '+modeName()+'。单品只比较同一平台、账号和统计时长。跨平台或分时段请用账号复盘。',actions)+
 (sim?`<div class="simBar"><span>模拟演练 · 6 条虚拟记录，未写入档案</span>${btn('scenario','开头流失','','small','bounce')+btn('scenario',shop()?'点击未成交':'咨询未到店','','small','end')+btn('endSim','退出演练','x','small')}</div>`:'')+
 comparisons(sim?.feedback||d.feedback)+
 `<section class="surface block">${section(sim?'演练数据':'作品记录',link('/api/metrics-template.csv','CSV 模板','download','textbtn small')+(!sim?btn('scenario','模拟演练','lightbulb','textbtn small','bounce'):''),sim?sim.rows.length:rows.length)}
 ${!sim&&rows.some(r=>r.partial_update)?notice('橙色数据沿用补录前的数值，未纳入比率或留存计算。请核对后再补录。','warn'):''}
 ${sim||rows.length?records(sim?.rows||rows,!!sim):empty('chart-no-axes-combined','还没有作品数据','导入平台数据后，工作台会比较同款同渠道的两周表现。也可以先看模拟演练。',btn('scenario','查看模拟效果','lightbulb','soft','bounce'))}</section>`;
};
actions.scenario=async kind=>{
 const mode=S.mode,project=S.pid;
 const result=await api(`simulate/${mode}`,{scenario:kind});
 S.simulating={mode,project,...result};draw();
};
actions.endSim=()=>{S.simulating=null;draw()};
function recordForm(r={},source='手动',lock=false){
 const d=data(),l=d.fields,cols=['views','finish','bounce','hold','avg',...goals()];
 const names=Object.fromEntries([['','不关联 · 手动填写'],...d.renders.filter(x=>x.status==='published').map(x=>[x.id,x.title+' · '+x.id.slice(-6)+(x.status==='published'?'（已发布）':'')])]);
 const selected=d.renders.find(x=>r.related?x.id===r.related:(x.platform_id||x.id)===r.source_id);
 const renderChoices=Object.keys(names).length>1&&!lock?sel('related','关联成片（选填）',names,selected?.id||'','id="related"'):'';
 const readonly=lock?'readonly':'';
 modal('metric',source==='截图复核'?'核对识别结果':lock?'补录与修正':'录入单条数据',`<form id="metric" data-submit="saveMetric" data-source="${source}">${lock?'<input type="hidden" name="replace_id" value="'+e(r.id)+'">':''}
  ${source==='截图复核'?notice('本地识别可能认错数字和单位，请对照原截图逐项核实。截图文件已清除。','warn'):''}
  ${renderChoices}
  <div class="formgrid">
  ${field('title','作品标题 *',r.title,'真实作品标题',100,'text','required '+(lock&&!r.source_id?readonly:''))}
  ${field('date','发布日期 *',r.date||d.today,'',0,'date','required max="'+d.today+'" '+(lock&&!r.source_id?readonly:''))}
  ${field('topic','内容角度',r.topic,'如　'+d.angles[0][0],70,'text','list="topics"')}
  <datalist id="topics">${d.angles.map(t=>`<option value="${e(t[0])}"></option>`).join('')}</datalist>
  ${field('source_id','作品编号',r.source_id,'同编号后续更新',100,'text',selected?'readonly':'')}
  ${cols.map(k=>{
   const percent=['finish','bounce','hold'].includes(k);const need=k==='views';const label=l[k]+(percent?'（%）':'')+(need?' *':'');
   return field(k,label,r.stale_fields?.includes(k)?'':r[k]??'',r.stale_fields?.includes(k)?'原 '+r[k]+'，重新核实':percent?'如 26.5':'未知留空',0,'number','min="0" step="'+(percent||k==='avg'?'any':'1')+'" '+(percent?'max="100" ':'')+(need?'required':''));
  }).join('')}</div>
  <div class="hint">同一编号更新旧记录。没填编号时按发布日期和标题识别。留空保留旧值，明确填 0 表示零。关联成片后编号随原片补号。撤销本地发布标记会暂停该条统计。</div>
  <label class="checkLabel verify"><input type="checkbox" required> 我核对过这些数值和单位</label>
  ${foot(btn('close','取消')+submit('确认保存','check'))}</form>`,'',proj().name+'  /  '+modeName());
}
actions.newMetric=(id='')=>{
 const item=renderOf(id);
 const initial=item?{title:item.title,date:item.published_at?.slice(0,10)||data().today,topic:item.plan.topic,related:item.id,source_id:item.platform_id||item.id}:{};
 recordForm(initial);
};
changes.related=el=>{
 const r=renderOf(el.value);const f=$('#metric').elements;
 f.title.value=r?.title||'';f.date.value=r?.published_at?.slice(0,10)||data().today;
 f.topic.value=r?.plan.topic||'';f.source_id.value=r?.platform_id||r?.id||'';f.source_id.readOnly=!!r;
};
actions.recordUpdate=id=>recordForm(data().metrics.find(r=>r.id===id),'手动',true);
actions.recordDelete=async id=>{
 if(!confirm('移除这条作品数据？本地视频不会被删除。'))return;
 await api('metric/'+id,{},'DELETE');await sync();toast('复盘已重新计算');
};
async function storeMetrics(rows,source){
 const r=await api(`metrics/${S.pid}/${S.mode}`,{rows,source});
 S.simulating=null;S.csv=null;close();await sync(false);await navigate('review');
 toast('新增 '+r.created+' 条，更新 '+r.updated+' 条');
}
actions.saveMetric=form=>storeMetrics([formFields(form)],form.dataset.source);
actions.csv=async()=>{
 const [file]=await uploader('.csv,text/csv');if(!file)return;
 const result=await api(`csv/${S.pid}/${S.mode}`,fd(file));
 S.csv=result.rows;
 modal('csv','核对 CSV',`<form data-submit="saveCSV">${notice('准备写入 '+result.rows.length+' 条。请核对作品、日期和百分比。同编号或无编号的同日同标题记录将更新。未填日期时沿用同编号旧日期，新记录使用今天。','warn')}
 ${records(result.rows,true)}<label class="checkLabel verify"><input type="checkbox" required> 我已核对本次导入内容</label>${foot(btn('close','取消')+submit('导入数据','check'))}</form>`,'wideDialog',proj().name+'  /  '+modeName());
};
actions.saveCSV=()=>storeMetrics(S.csv,'CSV');
actions.ocr=async()=>{
 const [file]=await uploader('image/*,.heic');if(!file)return;
 const t=await api(`ocr/${S.pid}/${S.mode}`,fd(file));actions.watch(t);
};
actions.ocrFields=fields=>recordForm(fields,'截图复核');

