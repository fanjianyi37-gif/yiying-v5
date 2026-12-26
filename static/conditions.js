import {state as S,acts,$,e,a,btn,field,check,row,two,group,hint,notice,formFields,accountCall,setBusy,asset} from './desk.js'
export function conditions(topic,role,entry=null){
 if(a().industry!=='apparel')return ''
 if(!['try','light'].includes(topic))return field('event','同一件事的代号（选填）','','例如，周五整理橱窗。三镜沿用同一代号。',40)
 const light=topic==='light',open=light||['sleeve','comfort'].includes(entry?.coverage.inquiry?.kind)
 const last=S.data.proofs.find(q=>q.enabled&&q.topic===topic&&q.check?.take&&entry?.products?.includes(q.products?.[0]))?.check
 const note=last?hint('可核对前一段资料　'+[last.take,last.size,last.inner].filter(Boolean).join(' · ')+'。同一次拍摄才可沿用。'):''
 const guide=light?['写出实际内搭，例如「这次内搭穿的是灰色背心」。第一镜的事实和下面的内搭栏要说同一件。','写明这次顺光下，能否看见内搭轮廓。','写明这次逆光下，能否看见内搭轮廓。'][role]:'核对同一次试穿的三段画面。只作普通展示可以全部留空。'
 return `<details class="cond" ${open?'open':''}><summary>${light?'顺光与逆光对照':'要回答袖口位置或穿着感受？'}</summary>
 ${hint(guide)}${note}${two(field('take','同次拍摄代号','','例如，周一小夏 01',40)+field('wearSize','试穿尺码','','例如，M',20))}
 ${light?field('inner','实际内搭','','例如，灰色背心',50)+check('fixed','同一人、同内搭、同机位，曝光已锁定'):
 role===1?check('continuous','从垂手到抬手连续可见，中间无切换')+check('wrist','手腕与袖口全程清楚')+
 field('endpoint','原片中抬手完成的秒点','','例如 2.5',0,'number','min="0" step="any"')+
 btn('stamp-arm','取播放器当前位置','clock','small')+hint('到位后留足两秒。画面没剪全先改起止点，原片没有才补拍。')+field('quote','本人感受原话（只有需要时才填）','','原话也必须写进这一镜能说的事实',54,'area2')+hint('请本人出镜且选择本人确认。手腕位置不能证明勒不勒。'):''}
 </details>`
}
export function technical(raw){
 const {take,wearSize,fixed,quote,continuous,wrist,endpoint,inner,...result}=raw
 if([take,wearSize,inner,fixed,quote,continuous,wrist,endpoint].some(Boolean)){
   result.check={kind:raw.topic==='light'?'light':'sleeve',take,size:wearSize,inner,fixed:!!fixed,quote,continuous:!!continuous,wrist:!!wrist,endpoint}
 }
 return result
}
acts['stamp-arm']=()=>{
 const v=$('#raw-preview video'),f=$('#panel form')
 if(!v||!f?.elements.endpoint)throw Error('请打开抬手的视频片段。')
 v.pause();f.elements.endpoint.value=v.currentTime.toFixed(3)
 f.elements.endpoint.dispatchEvent(new Event('change',{bubbles:true}))
}
const selection=f=>{
 const {asset,shot,start,end}=formFields(f);return {asset,shot:Number(shot),start,end}
}
async function observe(id,model){
 const form=$('#panel form'),raw=selection(form),v=asset(id)
 if(!v||v.id!==raw.asset)throw Error('原件已变化，请重开。')
 setBusy(true,model?'本机模型正在核对取样…':'正在取样…')
 const r=await accountCall('/assets/'+id+(model?'/vision':'/frames'),raw)
 if(!form.isConnected||JSON.stringify(raw)!==JSON.stringify(selection(form)))return
 const box=$('#vision-suggestion')
 box.hidden=false
 box.innerHTML=group(`<div class="frame-tiles">${r.frames.map(frame=>`<div><img src="data:image/jpeg;base64,${frame.frame}" alt="${e(frame.position)}"><small>${e(frame.position)} ${v.type==='video'?frame.seek.toFixed(2)+'s':''}</small></div>`).join('')}</div>`+
 (r.changes?hint(r.changes.hint):'')+r.warnings.map(v=>notice(v,'warn')).join('')+
 (r.view?`<b>模型建议 · ${e(r.view)}</b>`+hint('模型补充　'+r.uncertain)+btn('use-vision','只填入画面描述','arrow-up-right','small',r.view):'')+hint(r.advice),'subbox')
}
acts.frames=id=>observe(id,false)
acts.vision=id=>observe(id,true)

