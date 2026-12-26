"""Last-mile content handoff. Media integrity and the reviewer's judgement are separate."""
from __future__ import annotations
import hashlib,json
from datetime import date
from fastapi import APIRouter
from . import accounts,delivery,media
from .core import Problem,one,many,save,conn,txt,pick,day,number,OUTPUT,uid,now
from .notebook import fp

router=APIRouter(prefix='/api/handoff')
CHECKS={'title':'发布标题和封面分别核对','caption':'简介、话题和搜索词对应这版视频',
        'visual':'画面、片内原字与最终字幕一致，没有遮挡要点','audio':'听过最终声音，核对原声、配音和画面',
        'consent':'人物、原片、音乐和用途许可仍有效','subject':'商品归属、销售条件或故事来源正确'}
SCOPES=('单件','券后','会员','门店','电商')

def binding(raw,p):
    if raw is None: return None
    if not isinstance(raw,dict): raise Problem('销售资料格式有误。')
    if raw.get("confirmed") is not True:raise Problem("请核对款号、颜色、销售场景与有效期。")
    rec={k:txt(raw.get(k),n) for k,n in (('sku',40),('color',24))}
    if not all(rec.values()):raise Problem('请填清楚本件商品的款号和颜色。')
    rec.update({k:p.get(k,'') for k in ('price','name','facts','sizes')})
    rec.update(price_scope=pick(raw.get('price_scope','单件'),SCOPES,'报价条件'),
               price_channel=pick(raw.get('price_channel'),('store','shop','both'),'适用渠道'),
               valid_from=day(raw.get('valid_from')),valid_until=day(raw.get('valid_until')),
               version=p.get('version',1),confirmed_at=now())
    if rec['valid_from']>rec['valid_until']:raise Problem('开始日期不能晚于结束日期。')
    if rec['price_scope'] in ('门店','电商') and rec['price_channel']!=('store' if rec['price_scope']=='门店' else 'shop'):
        raise Problem('门店价或电商价请限定在对应渠道。')
    return rec

def demo(p):return bool(p.get('demo') or p.get('sample'))

def binding_limit(p,plan):
    if demo(p) or plan.get('account'):return ''
    b=p.get('sale_binding')
    if not b:return '单品尚未确认款号和颜色。可在本机看试片，正式交接前先补商品资料，再重新剪辑。'
    if b['price_channel'] not in ('both',plan['mode']):return '本次销售资料不适用于该渠道。请核对后重剪。'
    if any(not b['valid_from']<=v<=b['valid_until'] for v in (date.today().isoformat(),plan['date'])):
        return '本次交接或计划日超出销售资料有效期，请更新后重剪。'
    if any(b.get(k)!=p.get(k) for k in ('price','name','facts','sizes')):return '销售资料变更后需要重新绑定款色。'
    return ''

def token(r):
    return fp(['release-v3',r['id'],r['project'],r['plan'],r.get('segments'),r.get('file_hashes')])

def pair_id(r,db):
    key=r['plan'].get('legacy_confirmation')
    if not key:return ''
    confirmation=one('legacy_confirmation',key,db,False)
    return key if confirmation and confirmation.get('kind')=='pair' else ''

def mate(r,db):
    key=pair_id(r,db)
    if not key:return None
    return next((other for other in many('render',r['project'],db)
                 if other['mode']!=r['mode'] and other['plan'].get('legacy_confirmation')==key),None)

def peer_problem(r,p,db):
    if not pair_id(r,db):return ''
    partner=mate(r,db)
    if not partner:return '两版需成对交接。另一版还没完成或已移除，请检查另一个渠道。'
    if not approved(partner,db):return '此版已核对。请切换到另一渠道核完另一版，两版才可交接。'
    try: integrity(partner,p,db)
    except Problem as e:return '另一版需要重新检查。'+str(e)
    return binding_limit(p,partner['plan'])

def approved(r,db):
    row=one('handoff',r['id'],db,False)
    return bool(row and row.get('seal')==token(r) and row.get('state')=='accepted')

def current_issue(r,p,db):
    """Fast header check for the library. Read and hash the bytes at each actual handoff."""
    from . import legacy, evidence, notebook
    from .render import OUTPUTS
    plan=r["plan"]
    if not r.get("file_hashes") or any(not (OUTPUT/r["id"]/f).is_file() for f in OUTPUTS.values()):
        return "本版交付文件不全，请重新制作。"
    try:
        if plan.get("account"):
            a=plan["account"]
            qs=[notebook.owned("proof",i,p["id"],db) for i in a["proofs"]]
            goods=[notebook.owned("product",i,p["id"],db) for i in a["products"]]
            if (not a.get("no_pitch") and evidence.no_pitch(a,p=p)) or a["source_hash"]!=fp([notebook.profile_signature(p),qs,goods]):
                return "本版引用的商品、账号或许可已经更新，请建立修订。"
            if any(not notebook.usable(q,one("asset",q["asset"],db)) for q in qs):
                return "有镜头已经停用或撤回，请重新核准。"
            if p.get("industry")=="apparel" and a.get("topic")=="light":
                from . import light_check
                if (a.get("light_review") or {}).get("algorithm")!=light_check.VERSION:
                    try:
                        light_check.legacy_hint(accounts.light_ranges(p["id"],plan["clips"],db))
                    except Problem as exc:
                        return str(exc)
        else:
            snapshot=plan.get("legacy_snapshot")
            if not snapshot or not plan.get("legacy_confirmation"):
                return "旧版成片缺少核准记录，请重新生成。"
            current,_=legacy._snapshot(plan,db,verify=False)
            if current!=snapshot:
                return "商品资料或镜头许可已更新，请核对当前版本再制作。"
            rec=one("legacy_confirmation",plan["legacy_confirmation"],db,False)
            if not rec or rec["plans"].get(plan["mode"],{}).get("legacy_snapshot")!=snapshot:
                return "原有确认与这一版不一致，请重新审片。"
    except (Problem,KeyError,IndexError,TypeError,ValueError,OSError):
        return "找不到对应的核准资料，请重新核对。"
    return ""

def status(r,p,db):
    """Cheap UI hints, never a substitute for re-reading files at the point of use."""
    stale=current_issue(r,p,db)
    issue=stale or binding_limit(p,r['plan'])
    exercise=demo(p)
    signed=approved(r,db)
    peer=mate(r,db) if not exercise and pair_id(r,db) else None
    paired=not exercise and bool(pair_id(r,db))
    peer_ok=bool(peer and approved(peer,db) and not current_issue(peer,p,db) and not binding_limit(p,peer['plan']))
    ready=signed and not issue and (not paired or peer_ok)
    return dict(seal=token(r),demo=exercise,signed=signed,allowed=not stale and bool(exercise or ready),stale=stale,
                internal=issue,paired=paired,peer=peer['id'] if peer else '',checks=CHECKS)

def integrity(r,p,db):
    if r['project']!=p['id'] or r['plan']['project']!=p['id']:raise Problem('成片与当前账号不符。',409)
    if not (r['plan'].get('account') or r['plan'].get('legacy_snapshot')) or not r.get('file_hashes'):
        raise Problem('此旧版没有可复核的确认记录。请另建草稿重新核准。',409)
    delivery.validate(r['plan'],db)
    accounts.verify_render(r)
    from .render import OUTPUTS
    data=json.loads((OUTPUT/r['id']/OUTPUTS['timeline']).read_text(encoding='utf-8'))
    if data.get('edits')!=r.get('segments') or data.get('title')!=r['plan']['title']:raise Problem('实际分镜记录与该版标题或时间不符。',409)
    if len(r['segments'])!=len(r['plan']['clips']):raise Problem('分镜数量不一致，请重剪。',409)
    for i,(seg,c) in enumerate(zip(r['segments'],r['plan']['clips']),1):
        if c['text']!=seg['text'] or c['asset']!=seg['asset_id'] or c.get('proof_id')!=seg.get('proof_id'):
            raise Problem(f'第 {i} 镜与确认记录不符。',409)
        if c.get('proof_id'):
            q=one('proof',c['proof_id'],db)
            end=(q.get('check') or {}).get('endpoint')
            if end is not None and not seg['source_in']<=end<=min(seg['source_out'],seg['source_in']+seg['frames']/30)-1.999:
                raise Problem(f'第 {i} 镜动作终点未保留足够时间，先回剪原片，缺镜再补拍。',409)

def verify_for_post(render,db):
    p=one('project',render['project'],db)
    r=one('render',render['id'],db)
    if token(r)!=token(render):raise Problem('作品版本已更新，请重新打开。',409)
    integrity(r,p,db)
    if not demo(p):
        issue=binding_limit(p,r['plan'])
        if issue:raise Problem(issue,409)
        if not approved(r,db):raise Problem('请先看听最终试片并逐镜核准，再交接这一版。',409)
        issue=peer_problem(r,p,db)
        if issue:raise Problem(issue,409)
    return token(r)

def checked(pid,rid,seal,db):
    r=one('render',rid,db)
    if r['project']!=pid or not seal or token(r)!=seal:raise Problem('账号或版本不一致，请回到成片页刷新。',409)
    return r

def authorize(r,pid,seal,db):
    p=one('project',r['project'],db)
    if pid or seal or not demo(p):checked(pid,r['id'],seal,db)
    return verify_for_post(r,db)

def usage_summary(segments,others):
    """Count other saved versions with overlapping source time. Never infer that reuse is licensed."""
    def same(s,t):
        if not s.get('sha256') or s['sha256']!=t.get('sha256'):return False
        if s['kind']=='image':return t.get('kind')=='image'
        end=lambda c:min(c['source_out'], c['source_in']+c['frames']/30)
        return (t.get('kind')=='video' and all(k in t for k in ('source_in','source_out','frames'))
                and min(end(s),end(t))-max(s['source_in'],t['source_in'])>1e-5)
    result=[]
    for s in segments:
        overlaps=sum(any(same(s,t) for t in other.get('segments',[])) for other in others)
        hold=round(max(0,s['frames']/30-(s['source_out']-s['source_in'])),3) if s['kind']=='video' else 0
        result.append(dict(reuse=overlaps,hold=hold))
    return result

def inspection_data(r,db):
    accepted=one('handoff',r['id'],db,False) if approved(r,db) else None
    record={k:accepted[k] for k in ['reviewer','marks','reviewed']} if accepted else None
    others=[t for t in many('render',r['project'],db) if t['id']!=r['id']]
    seg=r['segments']
    cfg=r['plan']['options']
    return dict(record=record,usage=usage_summary(seg,others),
        media=dict(frames=sum(s['frames'] for s in seg),duration=r['duration'],size=[r['width'],r['height']],
                   voice=cfg.get('voice'),subtitle=cfg.get('style'),music=cfg.get('music'),fit=cfg.get('fit')))

def audit_rows(r,p,db):
    from . import attest
    pl=r['plan'];ac=pl.get('account')
    products=([one('product',k,db) for k in ac['products']] if ac else [{**p,**(p.get('sale_binding') or {})}])
    proofs=[one('proof',k,db) for k in ac['proofs']] if ac else []
    subjects=[[v for v in products if v['id'] in q['products']] for q in proofs] if proofs else None
    rows=attest.audit(products,[c['text'] for c in pl['clips']],{k:pl.get(k,'') for k in ('title','caption','tags','keywords')},pl['mode'],pl.get('options'),subjects) if products else []
    return dict(claims=rows,proofs=[{k:q.get(k) for k in ('id','start','end','fact','source','reference','check','event')} for q in proofs],
                products=[{k:v.get(k) for k in ('sku','name','color','price','price_scope','price_channel','valid_from','valid_until','version')} for v in products])

@router.post('/{pid}/{rid}/inspect')
def inspect(pid:str,rid:str,raw:dict):
    with conn() as db:
        db.execute('BEGIN')
        r=checked(pid,rid,raw.get('seal'),db);p=one('project',pid,db)
        integrity(r,p,db)
        return dict(status=status(r,p,db),files=r['file_hashes'],**audit_rows(r,p,db),**inspection_data(r,db))

@router.post('/{pid}/{rid}/approve')
def approve(pid:str,rid:str,raw:dict):
    with conn(True) as db:
        r=checked(pid,rid,raw.get('seal'),db);p=one('project',pid,db)
        integrity(r,p,db)
        issue=binding_limit(p,r['plan'])
        if issue:raise Problem(issue,409)
        if approved(r,db):return status(r,p,db)
        if not isinstance(raw.get('checks'),dict) or any(raw['checks'].get(k)!=True or type(raw['checks'].get(k)) is not bool for k in CHECKS):
            raise Problem('请分别核对标题、封面、口播、字幕、来源与本次用途。')
        reviewer=txt(raw.get('reviewer'),32)
        if not reviewer:raise Problem('请留下审核人的称呼，便于找回。')
        marks=raw.get('marks')
        if not isinstance(marks,list) or len(marks)!=len(r['segments']):raise Problem('请按每个镜头记录能看清关键信息的秒点。')
        points=[]
        for m,s in zip(marks,r['segments']):
            v=number(m,s['start_sec'],s['end_sec'],'片中秒点')
            if v>=s['end_sec']:raise Problem('秒点不能落在下一镜或片尾。')
            if s.get('proof_id'):
                q=one('proof',s['proof_id'],db)
                at=(q.get('check') or {}).get('endpoint')
                if at is not None and not at-.034<=v-s['start_sec']+s['source_in']<s['source_out']:
                    raise Problem(f"第 {s['index']} 镜请选择动作到位后、定格之前的可见秒点。")
            points.append(v)
        record=dict(id=rid,project=pid,reviewer=reviewer,reviewed=now(),marks=points,checks=CHECKS,seal=token(r),state='accepted',demo=demo(p))
        save('handoff',record,db)
        save('handoff_log',{**record,'id':uid(),'render':rid},db)
        return status(r,p,db)

@router.post('/{pid}/{rid}/copy')
def copy(pid:str,rid:str,raw:dict):
    with conn() as db:
        db.execute('BEGIN')
        r=checked(pid,rid,raw.get('seal'),db)
        verify_for_post(r,db)
        return dict(copy='\n'.join(r['plan'][k] for k in ('title','caption','tags') if r['plan'].get(k)),seal=token(r))

