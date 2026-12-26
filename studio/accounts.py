"""Confirmation receipts for the account desk. A schedule entry has one current version."""
from __future__ import annotations
from datetime import date
import copy, json, os
from . import jobs, media, drafting, evidence, brief_check
from .core import (Problem,one,many,save,conn,uid,number,txt,now,remove,safeid,OUTPUT,MODES)
from .notebook import (account,owned,fp,profile_signature,version,archive,entry,coverage,ensure_free)
from .catalog import template,INDUSTRIES

def material_plan(p,e,d,proofs,items,db):
    pid=p["id"];t=template(p,e["topic"]);clips=[]
    for i,(q,line) in enumerate(zip(proofs,d["lines"])):
        a=owned("asset",q["asset"],pid,db);s=a["shots"][q["shot"]]
        if q["motion"] and q["end"]-q["start"]>12:
            raise Problem("动作镜头请限定在 12 秒内并确认全程可见。")
        sec=min(12,max(2.6,round(0.45+len(line)/4.6,2)))
        if q["motion"]:sec=round(q["end"]-q["start"],3)
        elif a["type"]=="video":sec=min(sec,round(q["end"]-q["start"],3))
        c=dict(asset=q["asset"],shot=q["shot"],proof_id=q["id"],start=q["start"],seconds=sec,
               description=q["view"],role=t["roles"][i],text=line,kind=s["kind"],expected=s["kind"])
        if a["type"]=="video":c["proof_end"]=q["end"]
        clips.append(c)
    ac={k:e[k] for k in ("topic","goal","channel","column_id","column","metric","industry","products","form","audience","ending","ending_lock","selected")}
    ac.update(question=e.get("question",""),brief=e.get("brief",""),request=d.get("brief",""),
              idea=(d.get("inquiry") or {}).get("idea",""),main_product=e.get("main_product",""),
              origin_id=e.get("origin_id",""),date=e["date"])
    ac["required_points"]=brief_check.requirements(p,e,d.get("brief",""))
    ac.update(no_pitch=evidence.no_pitch(e,d.get("brief",""),p),entry_id=e["id"],revision=e["version"],badge=t["badge"],candidate=d["id"],
              method=d["method"],edited=d["edited"],locked=d["locked"],demo=p.get("demo",False),
              channel_label=MODES[e["channel"]] if p["industry"]=="apparel" else {"food":"餐饮门店","factory":"工厂业务"}[p["industry"]],
              source_hash=fp([profile_signature(p),proofs,items]),proofs=d["proofs"])
    return dict(id=uid(),project=pid,mode=e["channel"],version=e["version"],topic=e["column"],date=e["date"],
                time=e["time"],engine=drafting.METHODS[d["method"]]+(" · 已编辑" if d["edited"] else ""),
                status="approved",clips=clips,options=d["options"],account=ac,**d["fields"])
def important(plan):
    return fp({k:v for k,v in plan.items() if k not in ("created","updated","status","render_id")})
def validate(plan,db=None):
    if db is None:
        with conn() as db:
            db.execute("BEGIN");return validate(plan,db)
    ac=plan["account"];pid=plan["project"];p=account(pid,db)
    approval=owned("approval",plan["id"],pid,db)
    if not approval.get("confirmed") or approval["fingerprint"]!=important(plan):
        raise Problem("交付文件对应的文稿或制作选项不再符合本次确认。",409)
    if not ac.get("no_pitch") and evidence.no_pitch(ac,p=p):
        raise Problem("账号已限制销售引导，旧商业稿需建立修订并重新核准。",409)
    qs=[owned("proof",id,pid,db) for id in ac["proofs"]]
    items=[owned("product",id,pid,db) for id in ac["products"]]
    if fp([profile_signature(p),qs,items])!=ac["source_hash"]:
        raise Problem("素材许可、账号资料或商品依据已变化。请建立修订，核准后再交付。",409)
    if len(qs)!=3 or len(plan["clips"])!=3:raise Problem("分镜依据不完整。")
    if not all(q["rights"] and q["verified"] and q["enabled"] for q in qs):raise Problem("片段授权失效。",409)
    ranges=[]
    for q,c in zip(qs,plan["clips"]):
        a=owned("asset",q["asset"],pid,db)
        if (not a["enabled"] or a.get("review_revision",1)!=q.get("asset_version",1) or q["asset"]!=c["asset"] or q["id"]!=c["proof_id"] or c["start"]!=q["start"]
            or a["sha"]!=q["sha"] or c.get("proof_end",0)!=q["end"] or c["shot"]!=q["shot"] or media.verify_work(a)!=q["work_sha"]):
            raise Problem("素材字节、核准区间或镜头已失效。",409)
        from .render import source_range
        ranges.append((a,*source_range(c,a)))
    if p["industry"]=="apparel" and ac["topic"]=="light":
        from . import light_check
        light_check.check(ranges[1:],verified=True)
    faults=evidence.evaluate(p,ac,qs,items,[x["text"] for x in plan["clips"]],{k:plan[k] for k in drafting.FIELDS},options=plan["options"])
    from . import inquiry
    faults.extend(inquiry.check_copy(p,ac,qs,[x["text"] for x in plan["clips"]],{k:plan[k] for k in drafting.FIELDS},ac.get("request","")))
    faults.extend(brief_check.check_copy(ac.get("required_points",[]),qs,[x["text"] for x in plan["clips"]],plan,p["industry"],ac["topic"]))
    if faults:raise Problem("。".join(faults))
def issues(plan):
    try:validate(plan)
    except Problem as exc:return dict(warnings=[],block=[str(exc)])
    return dict(warnings=[],block=[])
def seal_render(rid,db):
    from .render import OUTPUTS,OUTPUT
    dest=OUTPUT/rid
    digests={k:media.checksum(dest/f) for k,f in OUTPUTS.items()}
    return digests
def verify_render(r,key=None):
    from .render import OUTPUTS,OUTPUT
    if not r.get("file_hashes"):
        if r.get("plan",{}).get("account"):raise Problem("此版本缺少交付校验信息，请重新制作。",409)
        return
    for k in ([key] if key else OUTPUTS):
        if k not in OUTPUTS:raise Problem("找不到文件。",404)
        file=OUTPUT/r["id"]/OUTPUTS[k]
        if not file.is_file() or file.is_symlink() or media.checksum(file)!=r["file_hashes"].get(k):
            raise Problem("交付文件已移走或发生变化，请从核准资料重新制作。",409)
def completed(plan,result,db):
    pid=plan["project"];e=owned("entry",plan["account"]["entry_id"],pid,db)
    if e.get("approved")!=plan["id"] or e["version"]!=plan["version"]:raise Problem("正在制作的版本已过期。",409)
    e.update(status="ready",render_id=result["id"]);save("entry",e,db)
def removed(r,db):
    e=one("entry",r["plan"]["account"]["entry_id"],db,False)
    if e and e.get("render_id")==r["id"]:
        e.pop("render_id",None);e["status"]="removed";save("entry",e,db)
def _job(plan,db):
    jid=uid();pid=plan["project"]
    if sum(j["status"] in ("queued","running") for j in many("job",pid,db))>=60:raise Problem("待处理任务较多，请稍等再提交。")
    task=dict(id=jid,project=pid,type="render",mode=plan["mode"],name="本地出片 · "+plan["title"],status="queued",
              progress=0,message="等待本机制作",account_plan=plan["id"],payload=dict(plan=plan))
    return save("job",task,db)
def light_ranges(pid,clips,db):
    from .render import source_range
    pair=[]
    for c in clips[1:]:
        a=owned("asset",c["asset"],pid,db)
        pair.append((a,*source_range(c,a)))
    return pair
def _light_preflight(pid,id,raw,token):
    """Decode actual cuts in a read snapshot. Commit rechecks all versions and working files."""
    from . import light_check
    with conn() as db:
        db.execute("BEGIN")
        if one("account_confirm",token,db,False):return
        d=owned("candidate",id,pid,db)
        e=owned("entry",d["entry_id"],pid,db)
        if e.get("topic")!="light" or e.get("industry")!="apparel":return
        version(d,raw)
        p,e,qs,items=drafting.check_candidate(pid,d,db)
        # check_candidate just verified both inputs in the same read snapshot.
        plan=material_plan(p,e,d,qs,items,db)
        return light_check.check(light_ranges(pid,plan["clips"],db),verified=True)
def confirm(pid,id,raw):
    token=safeid(raw.get("confirm_id",""))
    if any(raw.get(k) is not True for k in ("confirmed","source_review","copy_review")):
        raise Problem("请分别确认画面、原声与人物授权，以及三镜事实、字幕和发布材料。")
    ref=fp([pid,id,raw])
    optical=_light_preflight(pid,id,raw,token)
    with conn(True) as db:
        signed=one("account_confirm",token,db,False)
        if signed:
            if signed["project"]!=pid or signed["ref"]!=ref:raise Problem("本次确认内容已变化，请重新核准。",409)
            return jobs.public(owned("job",signed["job"],pid,db))
        d=owned("candidate",id,pid,db);version(d,raw)
        p,e,qs,items=drafting.check_candidate(pid,d,db)
        if raw.get("proofs")!=d["proofs"]:raise Problem("镜头清单已变化，请重新核准。",409)
        if d["method"]=="ai" and raw.get("accept_ai") is not True:raise Problem("请先确认采纳本地 AI 候选。")
        warnings=drafting.quality(p,e,qs,items,d)
        if warnings:raise Problem("。".join(warnings))
        plan=material_plan(p,e,d,qs,items,db)
        if optical:plan["account"]["light_review"]=optical
        save("approval",dict(id=plan["id"],project=pid,confirmed=True,fingerprint=important(plan),
             entry=e["id"],candidate=id,revision=d["version"],review=raw,version=e["version"]),db)
        validate(plan,db)
        save("plan",plan,db);task=_job(plan,db)
        e.update(status="approved",approved=plan["id"],current_job=task["id"],
                 manual=dict(fields=d["fields"],locked=d["locked"],options=d["options"]),
                 selected={str(i):v for i,v in enumerate(d["proofs"])})
        save("entry",e,db)
        save("account_confirm",dict(id=token,project=pid,ref=ref,job=task["id"],plan=plan["id"]),db)
    jobs._main.put(task["id"])
    return jobs.public(task)
def retry(jid,raw):
    if raw.get("confirmed") is not True:raise Problem("请确认重试本支。")
    with conn(True) as db:
        j=one("job",jid,db)
        if j.get("retried_by"):return jobs.public(one("job",j["retried_by"],db))
        if j["status"] not in ("error","cancelled") or not j.get("account_plan"):raise Problem("仅可重试未完成的任务。")
        plan=owned("plan",j["account_plan"],j["project"],db)
        e=owned("entry",plan["account"]["entry_id"],j["project"],db)
        if e.get("current_job")!=jid or e.get("approved")!=plan["id"]:raise Problem("此任务有更新版本。",409)
        validate(plan,db);task=_job(plan,db)
        j["retried_by"]=task["id"];e["current_job"]=task["id"]
        save("entry",e,db);save("job",j,db)
    jobs._main.put(task["id"])
    return jobs.public(task)
def revise(pid,id,body):
    with conn(True) as db:
        old=owned("entry",id,pid,db);version(old,body)
        if old.get("status")=="draft":raise Problem("当前已有待审草稿。",409)
        job=one("job",old["current_job"],db)
        if job["status"] in ("queued","running"):raise Problem("请先等待当前任务结束或取消排队。")
        archive(old,db,"用户明确修订")
        e=copy.deepcopy(old);e.update(status="draft",version=old["version"]+1)
        for k in ("current_job","approved","render_id"):e.pop(k,None)
        return save("entry",e,db)
def adopt(pid,target,body):
    """Allow the journal only a reviewed column switch. Never copy a source entry."""
    from . import journal
    return journal.apply_selection(pid,target,body)
