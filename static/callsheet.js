// Group only production needs. A group is not permission to reuse or lock any evidence.
const tabs={select:'先选款色',verify:'先核实',trim:'先回剪',repeat:'需新事实',shoot:'查原片或补拍'}
export function collect(list,book,getProof){
 const groups=new Map()
 function add(kind,x,title,part,why,key){
   const id=JSON.stringify([kind,x.topic,x.products,key])
   if(!groups.has(id))groups.set(id,{id,kind,label:tabs[kind],title,rows:[]})
   groups.get(id).rows.push({x,part,why})
 }
 for(const x of list){
   if(!x.coverage||x.status!=='draft'||x.coverage.ready)continue
   const c=x.coverage,q=c.inquiry||{},t=book[x.topic]
   if(!t)continue
   const note=q.advice||c.needs?.join(' · ')||t.hint
   if(t.goods>x.products.length){
     add('select',x,t.label,null,'先在选题中关联本次的具体款色。',x.id)
     continue
   }
   // A missing piece on a story from Tuesday and one on Friday can belong to different events.
   const taken=c.shots.filter(s=>s.proof).map(s=>getProof(s.proof))
   const context=[...new Set(taken.map(p=>p?.check?.take?[p.check.take,p.check.size,p.check.inner].join('/'):(p?.event||'')))]
   const known=context.length===1&&context[0]
   const a=q.action
   if(a==='repeat'||a==='trim'||a==='verify'||c.shots.some(s=>s.locked&&!s.proof)||context.length>1){
      const k=['repeat','trim'].includes(a)?a:'verify'
      add(k,x,x.question||x.column,null,c.shots.some(s=>s.locked&&!s.proof)?'手选镜头已经失效，先确认许可或换镜。':context.length>1?'已选镜头的事件或试穿条件不一致。先核对拍摄组。':note,x.id)
      continue
   }
   const need=c.shots.filter(s=>!s.proof)
   if(!need.length||(['light','comfort','sleeve'].includes(q.kind)&&x.topic!==(q.kind==='light'?'light':'try'))){
     add('verify',x,x.question||x.column,null,note,x.id);continue
   }
   for(const shot of need){
     const productTake=x.products.length&&['try','light','pair','details'].includes(x.topic)
     const condition=known||(productTake&&!taken.length?'待定':x.id)
     const sameTake=known?('沿用本组 '+known.replace(/\/+$/,'')+'。'):''
     add('shoot',x,shot.role,shot.index,sameTake+(note||t.hint||''),[shot.index,shot.role,condition])
   }
 }
 const order=Object.keys(tabs)
 return [...groups.values()].sort((a,b)=>b.rows.length-a.rows.length||order.indexOf(a.kind)-order.indexOf(b.kind))
}
export function summary(groups){
 const all=groups.flatMap(g=>g.rows.map(r=>r.x.id))
 const needs=groups.filter(g=>g.kind==='shoot')
 return {n:new Set(all).size,cards:groups.length,shoot:needs.length,shared:needs.filter(g=>g.rows.length>1).length}
}
