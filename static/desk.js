// Shared helpers for the three industry workspaces. Only same-origin calls.
import {e,icon,btn,ib,pill,opts,sel,field,submit,img,shortDate,weekday,after,$,$$,formFields,fd,mb,notice,empty,link,active} from './ui.js'
export {e,icon,btn,ib,pill,opts,sel,field,submit,img,shortDate,weekday,after,$,$$,formFields,fd,mb,notice,empty,link,active}
export const state={home:{},data:null,page:'home',id:'',busy:false,dirty:false,reset:false,serial:0},acts={},forms={}
export const a=()=>state.data.account, C=()=>state.home.catalog, book=()=>C().packs[a().industry], topic=x=>book()[x.topic]
export const lookup=(kind,id)=>state.data[kind].find(x=>x.id===id)
export const asset=id=>lookup('assets',id),proof=id=>lookup('proofs',id),entry=id=>lookup('entries',id),product=id=>lookup('products',id)
export const item=p=>p?p.sku+' · '+p.color+' '+p.name:'未关联'
export const names=ids=>ids?.length?ids.map(k=>item(product(k))).join(' ＋ '):'不关联商品'
export const thumb=(id,i=0)=>'/media/'+encodeURIComponent(id)+'/shot/'+i
export const iso=()=>state.home.today, pad=n=>String(n).padStart(2,'0')
export const token=()=>crypto.randomUUID().replaceAll('-','').slice(0,25)
export const check=(key,title,v=false,required=false,attr='')=>`<label class="tick"><input type="checkbox" name="${key}" ${v?'checked':''} ${required?'required':''} ${attr}><span>${e(title)}</span></label>`
export const row=(html,cls='')=>`<div class="row ${cls}">${html}</div>`
export const group=(html,cls='')=>`<div class="stack ${cls}">${html}</div>`
export const two=html=>`<div class="g2">${html}</div>`
export const tag=(label,cls='')=>pill(label,cls)
export const hint=t=>`<p class="hint">${e(t)}</p>`
export const heading=(t,n='')=>`<h2>${e(t)} ${n!==''?`<small>${e(n)}</small>`:''}</h2>`
export const block=(t,html,right='')=>`<section class="box"><div class="between">${heading(t)}${right}</div>${html}</section>`
export const head=(t,help,actions='')=>`<div class="pagehead"><div><h1>${e(t)}</h1>${hint(help)}</div>${row(actions,'actions')}</div>`
export const pbtn=(act,label,ic='',val='',cls='')=>btn(act,label,ic,'primary '+cls,val)
export const go=(page,label,ic='',cls='')=>btn('go',label,ic,cls,page)
export const mode=x=>x.channel==='shop'?'电商':a().industry==='apparel'?'门店':'本地'
export const goal=x=>tag(C().goals[x.goal],'goal-'+x.goal)
export const status=x=>x.delivery_stale?tag('待复核','warn'):x.status==='ready'?tag('已有成片','ok'):x.status==='approved'?tag('已确认','info'):x.status==='removed'?tag('已移除','warn'):x.coverage.gaps?.length?tag('待补证','warn'):!x.coverage.ready?tag('待补镜','warn'):x.candidate_id?tag('待审稿','info'):tag('可写稿','ok')
export function notify(msg,error=false){
 let el=document.createElement('div');el.className='snack '+(error?'bad':'')
 el.innerHTML=icon(error?'circle-alert':'circle-check',18)+'<span>'+e(msg)+'</span>'
 const panel=$('#panel');(panel.open?panel:$('#snacks')).append(el);setTimeout(()=>el.remove(),error?7500:3800)
}
export async function api(path,body=undefined,method=undefined){
 let r
 try{
 const multipart=body instanceof FormData
 r=await fetch(path,{method:method||(body===undefined?'GET':'POST'),headers:{'X-Yiying':'studio',...(body===undefined||multipart?{}:{'Content-Type':'application/json'})},body:multipart?body:JSON.stringify(body)})
 }catch{throw Error('无法连接本机衣映服务，请重新启动「衣映第四版」后重试。')}
 let value=await r.json().catch(()=>null)
 if(!r.ok||!value||value.error)throw Error(value?.error||'服务未完成操作，请刷新后再试。')
 return value
}
export const accountCall=(path='',body,method)=>api('/api/accounts/'+a().id+path,body,method)
export function setBusy(on,msg='正在处理…'){
 state.busy=on
 const bar=$('#pending')
 bar.hidden=!on
 bar.innerHTML='<span class="spin"></span>'+e(msg)
 if(on&&$('#panel').open)$('#panel').append(bar)
 if(!on&&bar.parentElement!==document.body)document.body.append(bar)
}
export function close(){
 const el=$('#panel')
 if($('#pending')?.parentElement===el)document.body.append($('#pending'))
 if(el.open)el.close()
 el.replaceChildren();state.onClose?.();state.onClose=null;state.modalDirty=false
}
export function panel(title,html,{wide=false,onClose=null}={}){
 close()
 const el=$('#panel');el.className=wide?'wide':''
 el.innerHTML=`<header class="between"><h2 id="dialog-title">${e(title)}</h2>${ib('close','x','关闭')}</header><div class="pbody">${html}</div>`
 el.showModal();el.scrollTop=0;state.onClose=onClose
}
export const modalForm=(id,body,label,extra='')=>`<form data-form="${id}" class="stack" autocomplete="off">${body}<footer class="right">${extra}${btn('close','取消')}${submit(label,'check')}</footer></form>`
export const requestClose=()=>{if(!state.busy&&(!state.modalDirty||confirm('还有未保存的修改，确定离开？')))close()}
export const profileName=p=>p.name+(p.demo?' · 演示':'')+' · '+C().industries[p.industry]
export const path=(pid,page,id='')=>'#'+[pid,page,id].filter(Boolean).map(x=>encodeURIComponent(x)).join('/')
export function navigate(page='',id='',pid=a()?.id,force=false){
 if(!force&&(state.dirty||state.modalDirty)&&!confirm('还有未保存的修改，确定离开？'))return
 state.dirty=false;close()
 const to=pid?path(pid,page||'week',id):'#home'
 if(location.hash===to)return state.render()
 location.hash=to
}
export async function refresh(){
 state.data=await accountCall();return state.data
}
export async function redraw(page=state.page,id=state.id){
 state.dirty=false;close()
 const to=path(a().id,page,id)
 if(location.hash!==to){location.hash=to;return}
 return state.render(true)
}
export function terms(x){
 return row([goal(x),tag(mode(x)),tag(C().forms[x.form]),tag(C().metrics[x.metric])].join(''),'tags')
}
export function ask(title,body,ok='确认',danger=false){
 return new Promise(resolve=>{
   let decided=false
   panel(title,group(`<p class="prose">${e(body)}</p>`+row(btn('close','取消')+btn('resolve',ok,'',danger?'danger':'primary'),'right')),{onClose:()=>{if(!decided)resolve(false)}})
   acts.resolve=()=>{decided=true;close();resolve(true)}
 })
}
export function playRange(video,start,end){
 if(!video)return
 const seek=()=>{if(start)video.currentTime=start}
 video.addEventListener('loadedmetadata',seek,{once:true})
 if(video.readyState>=1)seek()
 video.addEventListener('play',()=>{if(video.currentTime<start||video.currentTime>=end-.01)video.currentTime=start})
 video.addEventListener('timeupdate',()=>{if(end>start&&video.currentTime>=end&&!video.paused){video.pause();video.currentTime=start}})
}
export function localTime(d){return shortDate(d)+' · '+weekday(d)}
export function copyText(s){return navigator.clipboard.writeText(s).then(()=>notify('已复制到剪贴板'))}
export function printShot(r,alt,cls=''){
 const q=proof(r)
 return q?img(thumb(q.asset,q.shot),alt,cls):`<span class="thumbwait ${cls}">${icon('camera',21)}</span>`
}

