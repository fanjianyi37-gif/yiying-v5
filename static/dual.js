import { $, $$, S, data, proj, shop, modeName, allModes, actions, pages, changes, inputs, e, icon, btn, ib, link, go, pill, head, section, empty, notice, opts, field, sel, formFields, foot, submit, pad, dur, mb, shortDate, weekday, after, img, clipImg, asset, visuals, planOf, renderOf, planned, active, sleep, uploader, fd, api, toast, modal, close, copy, confirmLeave, fetchState, draw, sync, urlFor, navigate, perform } from './ui.js';

import {reviewMedia} from './craft.js';
function pairCard(mode,result){
 const store=mode==='store',p=result.plan,w=result.issues;
 return `<section class="pairCard"><div class="row space"><h3>${icon(store?'store':'shopping-bag',18)} ${allModes[mode]}</h3>${pill(store?'咨询与到店':'点击与选码',store?'green':'')}</div>
 <div class="pairThumbs">${p.clips.map((c,i)=>`<div>${img(clipImg(c),c.role)}<small>${e(data().types[c.kind].split(' / ')[0])}</small></div>`).join('')}</div>
 ${field(mode+'-title','封面标题',p.title,'',64,'text','required')}
 <div class="pairLines">${p.clips.map((c,i)=>`<label><span>${pad(i+1)}</span><input type="checkbox" style="width:16px;flex:0 0 auto" name="ok-${mode}-${i}" aria-label="已核对${allModes[mode]}第${i+1}镜"><input name="${mode}-${i}" value="${e(c.text)}" maxlength="72" required aria-label="${allModes[mode]}第${i+1}镜口播"></label>${reviewMedia(c,w.ranges?.[i])}`).join('')}</div>
 <details><summary>简介、话题与选材提示</summary>
 ${field(mode+'-caption','简介',p.caption,'',400,'area2')+field(mode+'-tags','话题',p.tags,'',200)}
 <p class="hint">搜索词 · ${e(p.keywords)}</p>
 ${w.warnings.map(t=>notice(t,'warn')).join('')||'<p>未发现缺镜提示，请核对每一镜与文案。</p>'}</details>
 ${w.block.map(t=>notice(t,'error')).join('')}</section>`;
}
actions.dual=async()=>{
 if(!visuals().length)return modal('noSource','同款做两版',empty('images','先添加这款的画面','至少添加一张图或一段视频。最好有试穿、侧后方与细节三个不同角度。',go('library','导入素材','upload','primary')),'compactDialog');
 const d=data(),p=proj(),time=p.time,now=new Date();
 const day=after(d.today,time<=pad(now.getHours())+':'+pad(now.getMinutes())?1:0);
 const settings={assets:[...S.selection],date:day,time};
 const preview=await api('pair/'+p.id+'/preview',settings);
 if(S.pid!==p.id)return;
 S.dual={...preview,settings,confirm_id:crypto.randomUUID()};
 const a=preview.pair.store.plan,b=preview.pair.shop.plan;
 const notes=[...new Set(Object.values(preview.pair).flatMap(o=>o.issues.warnings))];
 const checks=notes.length?`<div class="briefWarn">${icon('triangle-alert',16)}<span>${notes.some(s=>s.includes('补拍')||s.includes('分类'))?'部分镜头用近似画面替代，请展开两版的选材提示核对。':''}${p.sample?'示例仅供试剪。':''}${!p.sizes?'没有实测值，请勿承诺具体尺码。':''}${notes.length?'共 '+notes.length+' 项提示。':''}</span></div>`:'';
 modal('dual','一款做两版',`<form data-submit="saveDual" id="doubleCut">
    <p class="hint">展开核对原片，确认同一款色、动作与台词一致，人物、原声、画中文字与素材均获授权，再勾选每句前的方框。只保存草稿无需勾选。</p>
    <div class="dualGrid">${pairCard('store',preview.pair.store)+pairCard('shop',preview.pair.shop)}</div>
    <div class="pairSetting">${field('date','排期日期',day,'',0,'date','required')+field('time','计划时刻',time,'',0,'time','required')+sel('voice','两版旁白',d.voice,a.options.voice)+sel('resolution','竖屏画质',d.resolutions,a.options.resolution)}</div>
    ${checks}
    <div class="hint">每版的首尾口播修改后，未手改的简介会同步更新。门店版用简洁白字，电商版用重点色块。两条均留在本地。</div>
    ${foot(submit('先存两版分镜','save','')+btn('renderDual','生成两条视频','clapperboard','primary'),'<label class="checkLabel pairConfirm"><input type="checkbox" name="approved">已核对两版画面、授权及商品事实，同意本机合成</label>')}
    </form>`,'dualDialog',p.name+' · '+preview.guide.label+' · '+(settings.assets.length?'使用勾选的 '+settings.assets.length+' 份素材':'自动从本款选镜'));
};
async function send(form,render){
 if(!form.reportValidity())return;
 const value=formFields(form),{pair:prev,settings}=S.dual;
 if(render&&!value.approved){
   form.elements.approved.focus({preventScroll:true});
   throw new Error('审阅两版后，请勾选确认再生成。可以先只保存分镜。');
 }
 const pair={},review={};
 for(const mode of ['store','shop']){
    const p=structuredClone(prev[mode].plan),origin=prev[mode].plan;
    review[mode]=[];
    p.title=value[mode+'-title'];p.tags=value[mode+'-tags'];p.caption=value[mode+'-caption'];
    for(const [i,c] of p.clips.entries()){
      const line=value[mode+'-'+i].trim();
      if(render&&!value['ok-'+mode+'-'+i]){
        form.elements['ok-'+mode+'-'+i].focus();
        throw new Error('请先核对'+allModes[mode]+'第 '+(i+1)+' 镜。');
      }
      review[mode].push({...prev[mode].issues.review[i],text:line});
      if((i===0||i===p.clips.length-1)&&value[mode+'-caption']===origin.caption&&c.text!==line)p.caption=p.caption.replace(c.text,()=>line);
      c.text=line;
    }
    p.date=value.date;p.time=value.time;
    p.options.voice=value.voice;p.options.resolution=value.resolution;
    pair[mode]=p;
 }
 const params={settings,pair,render,confirmed:!!value.approved,confirm_id:S.dual.confirm_id};
 if(render)params.review=review;
 const res=await api('pair/'+S.pid+'/commit',params);
 S.selection.clear();S.dual=null;
 close();await sync(false);
 if(render){
    await actions.jobs();
    toast('两份任务已排队，按顺序处理');
 }else{
   modal('dualSaved','两版分镜已保存',`<div class="pairSaved">${['store','shop'].map(mode=>`<button data-act="dualGo" data-val="${mode}/${res.ids[mode]}">${img(clipImg(pair[mode].clips[0]),'')}<div><b>${e(pair[mode].title)}</b><small>${allModes[mode]} · ${pair[mode].clips.length} 镜</small></div>${icon('chevron-right')}</button>`).join('')}</div>${foot(btn('close','完成','check','primary'))}`,'compactDialog','可分别打开换镜头、调整配音和出片。');
 }
 if(!S.dirty)draw();
}
actions.saveDual=f=>send(f,false);
actions.renderDual=()=>send($('#doubleCut'),true);
actions.dualGo=v=>{const [mode,id]=v.split('/');return navigate('edit/'+id,S.pid,mode)};


inputs.doubleCut=el=>{
  if(el.type==='checkbox')return;
  const form=el.form;
  form.elements.approved.checked=false;
  const match=/^(store|shop)-(\d+)$/.exec(el.name);
  if(match)form.elements['ok-'+el.name].checked=false;
};
