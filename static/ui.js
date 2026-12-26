import icons from './icons.js';
import {invalidateSelection} from './folders.js';

export const $=(s,root=document)=>root.querySelector(s), $$=(s,root=document)=>[...root.querySelectorAll(s)];
export const S={pid:'', mode:'store', page:'home', id:'', data:null, modal:'', dirty:false, saving:false, selection:new Set()};
export const data=()=>S.data, proj=()=>S.data.project;
export const shop=()=>S.mode==='shop', modeName=()=>shop()?'服饰电商':'实体门店';
export const allModes={store:'实体门店',shop:'服饰电商'};
export const actions={}, pages={}, changes={}, inputs={};
export const e=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const icon=(name,n=18,cls='')=>`<svg aria-hidden="true" class="ico ${cls}" width="${n}" height="${n}" viewBox="0 0 24 24" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" fill="none">${icons[name]||icons.info}</svg>`;
export const btn=(act,label,ic='',cls='',value='',attrs='')=>`<button type="button" class="btn ${cls}" data-act="${act}" data-val="${e(value)}" ${attrs}>${ic?icon(ic,17):''}${e(label)}</button>`;
export const ib=(act,ic,label,value='',cls='')=>`<button type="button" data-act="${act}" data-val="${e(value)}" class="iconbtn ${cls}" aria-label="${e(label)}" title="${e(label)}">${icon(ic)}</button>`;
export const link=(url,label,ic='download',cls='')=>`<a class="btn ${cls}" download href="${e(url)}">${ic?icon(ic,16):''}${e(label)}</a>`;
export const go=(dest,label,ic='',cls='')=>btn('go',label,ic,cls,dest);
export const pill=(label,cls='')=>`<span class="pill ${cls}">${e(label)}</span>`;
export const head=(title,desc='',right='')=>`<div class="pagehead"><div><h1>${e(title)}</h1>${desc?`<p>${e(desc)}</p>`:''}</div><div class="row actions">${right}</div></div>`;
export const section=(title,actions='',count='')=>`<div class="secHead"><h2>${e(title)} ${count!==''?`<small>${e(count)}</small>`:''}</h2><div class="row">${actions}</div></div>`;
export const empty=(ic,title,desc,actions='')=>`<div class="empty"><span>${icon(ic,28)}</span><h3>${e(title)}</h3><p>${e(desc)}</p><div class="row center wrap">${actions}</div></div>`;
export const notice=(message,cls='',ic='info')=>`<div class="notice ${cls}">${icon(ic,17)}<div>${e(message)}</div></div>`;
export const opts=(items,current)=>Object.entries(items).map(([k,v])=>`<option value="${e(k)}" ${String(current)===k?'selected':''}>${e(v)}</option>`).join('');
export const field=(key,label,value='',ph='',len=0,type='text',attrs='')=>`<label class="field"><span>${e(label)}</span>${type.startsWith('area')?`<textarea name="${key}" placeholder="${e(ph)}" rows="${type.slice(4)||3}" ${len?'maxlength="'+len+'"':''} ${attrs}>${e(value)}</textarea>`:`<input type="${type}" name="${key}" value="${e(value)}" placeholder="${e(ph)}" ${len?'maxlength="'+len+'"':''} ${attrs}>`}</label>`;
export const sel=(k,label,items,v,attrs='')=>`<label class="field"><span>${e(label)}</span><select name="${k}" ${attrs}>${opts(items,v)}</select></label>`;
export const formFields=id=>Object.fromEntries(new FormData(typeof id==='string'?$(id):id));
export const foot=(content,extra='')=>`<div class="mfoot">${extra}<span class="spacer"></span>${content}</div>`;
export const submit=(label,ic='',cls='primary')=>`<button type="submit" class="btn ${cls}">${ic?icon(ic,17):''}${e(label)}</button>`;
export const pad=v=>String(v).padStart(2,'0');
export const dur=v=>`${pad(Math.floor(Math.round(+v)/60))}:${pad(Math.round(+v)%60)}`;
export const mb=v=>v<1024*1024?`${Math.round(v/1024)} KB`:`${(v/1024/1024).toFixed(1)} MB`;
export const shortDate=(d)=>`${+d.slice(5,7)}月${+d.slice(8,10)}日`;
export const weekday=(d)=>'周'+'日一二三四五六'[new Date(d+'T12:00:00').getDay()];
export const after=(day,n)=>{let d=new Date(day+'T12:00:00');d.setDate(d.getDate()+n);return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`};
export const img=(url,alt='',cls='')=>url?`<img src="${e(url)}" alt="${e(alt)}" class="${cls}" loading="lazy" draggable="false">`:`<span class="placeholder ${cls}">${icon('shirt',24)}</span>`;
export const clipImg=(c)=>c?`/media/${c.asset}/shot/${c.shot||0}`:'';
export const asset=(id)=>data().assets.find(a=>a.id===id);
export const visuals=()=>data().assets.filter(x=>x.type!=='audio'&&x.enabled);
export const planOf=id=>data().plans.find(x=>x.id===id);
export const renderOf=id=>data().renders.find(x=>x.id===id);
export const planned=()=>[...data().plans].sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
export const active=j=>['queued','running'].includes(j.status);
export const sleep=ms=>new Promise(r=>setTimeout(r,ms));
export const uploader=(accept,multiple=false)=>new Promise(resolve=>{
  const el=document.createElement('input'); el.type='file'; el.multiple=multiple;el.accept=accept;
  el.onchange=()=>resolve([...el.files]);el.oncancel=()=>resolve([]);el.click();
});
export const fd=(file,extra={})=>{const body=new FormData();body.append('file',file);for(let [k,v]of Object.entries(extra))body.append(k,v);return body};
export async function api(path,body,method){
  const multipart=body instanceof FormData;
  let resp;
  try{
    resp=await fetch('/api/'+path,{method:method||(body===undefined?'GET':'POST'),headers:{'X-Yiying':'studio',...(multipart||body===undefined?{}:{'Content-Type':'application/json'})},body:multipart?body:JSON.stringify(body)});
  }catch{throw new Error('联系不上本地服务。请打开衣映第四版，Windows 请双击 1-启动衣映.cmd，再刷新此页。')}
  const result=await resp.json().catch(()=>({error:'服务没有返回有效内容，请重新尝试。'}));
  if(!resp.ok||result.error)throw new Error(result.error||'操作没有完成，请检查输入。');
  return result;
}
export function toast(t,kind='ok'){
  const el=document.createElement('div');el.className='toast '+kind;
  el.innerHTML=icon(kind==='ok'?'circle-check':'circle-alert',18)+'<span>'+e(t)+'</span>';
  const host=$('#modal').open?$('#modal'):$('#toasts');
  host.append(el);setTimeout(()=>el.remove(),kind==='ok'?3500:6500);
}
export function modal(key,title,body,cls='',hint=''){
  const el=$('#modal'); S.modal=key;
  el.className=cls;
  el.innerHTML=`<div class="mhead"><div><h2 id="modal-heading">${e(title)}</h2>${hint?`<p>${e(hint)}</p>`:''}</div>${ib('close','x','关闭')}</div><div class="mbody">${body}</div>`;
  if(!el.open)el.showModal();
  el.scrollTop=0;
  el.querySelector('[autofocus]')?.focus({preventScroll:true});
}
export function close(){
  let el=$('#modal');if(el.open)el.close();
  el.innerHTML=''; S.modal='';
}
export async function copy(t){
  try{await navigator.clipboard.writeText(t);toast('已复制到剪贴板')}
  catch{modal('copy','选中文本后复制',`<textarea rows="9" readonly>${e(t)}</textarea>`);$('#modal textarea').select()}
}
export function confirmLeave(){
  if(S.dirty&&!window.confirm('还有未保存的修改。确定放弃并离开吗？'))return false;
  S.dirty=false;return true;
}
let serial=0;
export async function fetchState(pid=S.pid,mode=S.mode){
  const ticket=++serial;
  const d=await api(`state?mode=${mode}&project=${encodeURIComponent(pid||'')}`);
  if(ticket!==serial)return false;
  if(S.pid!==d.project.id){S.selection.clear();S.filter='';S.q='';}
  S.data=d;S.pid=d.project.id;S.mode=d.mode;
  return true;
}
export function draw(scroll=false){
  if(!S.data)return;
  actions.chrome();
  const content=(pages[S.page]||pages.home)();
  $('#main').className='page '+S.page;
  $('#main').innerHTML=content;
  if(scroll){window.scrollTo({top:0,behavior:'instant'});$('#main').focus({preventScroll:true})}
  actions.afterDraw?.();
}
export async function sync(redraw=true){
  if(await fetchState()&&redraw)draw();
}
export const urlFor=(dest,project=S.pid,mode=S.mode)=>`#${project}/${mode}/${dest}`;
export async function navigate(dest,pid=S.pid,mode=S.mode,replace=false){
  if(!confirmLeave())return false;
  invalidateSelection();close(); document.body.classList.remove('openRail');
  if((!S.data||pid!==S.pid||mode!==S.mode)&&!await fetchState(pid,mode))return;
  const [page,id]=dest.split('/');
  S.page=pages[page]?page:'home';S.id=id||'';
  S.filter='';S.q='';S.selection.clear();S.edit=null;S.focus=0;S.targetWeek='';
  const url=urlFor(S.page+(S.id?'/'+S.id:''));
  if(location.hash!==url)history[replace?'replaceState':'pushState']({},'',url);
  localStorage.setItem('yy-last',S.pid+'/'+S.mode);
  draw(true);return true;
}
export async function perform(fn,el){
  if(!fn||el?.dataset.working)return;
  if(el){el.dataset.working='1';el.setAttribute('aria-busy','true')}
  try{await fn()}
  catch(ex){console.error(ex);toast(ex.message||'请核对内容。','bad')}
  finally{if(el){delete el.dataset.working;el.removeAttribute('aria-busy')}}
}
Object.assign(actions,{close,go:dest=>navigate(dest),refresh:()=>sync()});
