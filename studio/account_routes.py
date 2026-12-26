"""Only loopback. This router manages local content workspaces, never platform sessions."""
from __future__ import annotations
from pathlib import Path
import shutil
from datetime import date
from fastapi import APIRouter,UploadFile,File
from . import accounts,jobs,catalog,notebook,drafting,evidence,phone,media,intelligence
from .core import (Problem,uid,conn,save,one,many,remove,MEDIA,ROOT,OUTPUT,txt,VOICE,MUSIC,safeid)
from .notebook import account,owned,version

router=APIRouter(prefix="/api/accounts")

@router.get("")
def home():
    with conn() as db:
        ps=[x for x in many("project",c=db) if x.get("entity")=="account" and not x.get("preparing")]
        for p in ps:
            pid=p["id"];entries=many("entry",pid,db);renders=many("render",pid,db)
            p.update(n_entries=len(entries),n_assets=len(many("asset",pid,db)),n_renders=len(renders))
    return dict(accounts=ps,catalog=catalog.catalog(),today=date.today().isoformat(),vision=intelligence.ready(),
                voices={k:v for k,v in VOICE.items() if k!="qwen" or intelligence.TTS_AVAILABLE},music=MUSIC)
@router.post("")
def create(raw:dict):
    if "demo" in raw:raise Problem("请单独载入演示账号。")
    return save("project",notebook.profile(raw))
@router.post("/practice")
def practice(raw:dict):
    """An empty, permanently simulated workspace, without a preloaded inventory."""
    return save("project",notebook.profile(raw,demo=True))
@router.post("/examples/{industry}")
def demo(industry:str,raw:dict):
    from . import examples
    return examples.prepare(industry,raw)
@router.get("/{pid}")
def state(pid:str):
    with conn() as db:
        db.execute("BEGIN")
        p=account(pid,db);assets=many("asset",pid,db);products=many("product",pid,db)
        p["editorial"]=notebook.editorial.preferences(p)
        table={a["id"]:a for a in assets};proofs=many("proof",pid,db)
        entries=sorted(many("entry",pid,db),key=lambda e:(e["date"],e["time"]))
        tasks=[jobs.public(j) for j in many("job",pid,db)]
        candidates=many("candidate",pid,db)
        from . import release
        notebook.plan_coverage(p,entries,proofs,table)
        seen_sources={}
        for e in entries:
            e["sales_blocked"]=evidence.no_pitch(e,p=p)
            if e["coverage"]["ready"]:
                selected=tuple(r["proof"] for r in e["coverage"]["shots"])
                if selected in seen_sources:e["repeat_of"]=seen_sources[selected]
                else:seen_sources[selected]=e["date"]+" "+e["time"]
            current=next((d for d in candidates if d["entry_id"]==e["id"] and d["entry_version"]==e["version"]),None)
            if current:e["candidate_id"]=current["id"]
        movies=many("render",pid,db)
        for r in movies:
            r["handoff"]=release.status(r,p,db)
            r["stale"]=bool(r["handoff"]["stale"])
        ready={r["id"] for r in movies if not r["stale"]}
        for e in entries:
            if e["status"]=="ready":e["delivery_stale"]=e.get("render_id") not in ready
        studies=[dict(id=case['id'],name=case['name'],sku=case['sku'],changed=case['updated'])
                 for case in many('detailcase',c=db) if case.get('link',{}).get('account')==pid]
        return dict(account=p,assets=assets,products=products,proofs=proofs,entries=entries,jobs=tasks,renders=movies,studies=studies)
@router.put("/{pid}")
def update(pid:str,raw:dict):
    with conn(True) as db:
        p=account(pid,db);version(p,raw)
        return save("project",notebook.profile(raw,p),db)
@router.post("/{pid}/products")
def add_product(pid:str,raw:dict):
    with conn(True) as db:return notebook.new_product(pid,raw,db)
@router.put("/{pid}/products/{product_id}")
def patch_product(pid:str,product_id:str,raw:dict):
    with conn(True) as db:return notebook.new_product(pid,raw,db,owned("product",product_id,pid,db))
@router.post("/{pid}/import")
def ingest(pid:str,file:UploadFile=File(...)):
    account(pid)
    if Path(file.filename or "").suffix.lower() in media.AUDIO_EXT:raise Problem("拍摄清单支持图片或视频。音频请在单品工作台使用。")
    a,duplicate=phone.import_file(file,pid)
    return dict(asset=a,duplicate=duplicate)
@router.post("/{pid}/assets/{aid}/vision")
def assist(pid:str,aid:str,raw:dict):
    from .frames import grid
    return grid(pid,aid,raw,True)
@router.post("/{pid}/assets/{aid}/frames")
def frames(pid:str,aid:str,raw:dict):
    from .frames import grid
    return grid(pid,aid,raw)
@router.post("/{pid}/assets/{aid}/withdraw")
def disable(pid:str,aid:str,raw:dict):
    if raw.get("confirmed") is not True:raise Problem("请先确认停止使用。")
    with conn(True) as db:
        account(pid,db);a=owned("asset",aid,pid,db)
        if not a["enabled"]:return a
        a.update(enabled=False,review_revision=a.get("review_revision",1)+1)
        for q in many("proof",pid,db):
            if q["asset"]==aid and q["enabled"]:
                q.update(enabled=False,rights=False,version=q["version"]+1);save("proof",q,db)
        return save("asset",a,db)
@router.post("/{pid}/assets/{aid}/enable")
def enable(pid:str,aid:str,raw:dict):
    if raw.get("confirmed") is not True:raise Problem("请确认继续使用原件。")
    with conn(True) as db:
        account(pid,db);a=owned("asset",aid,pid,db)
        if a["enabled"]:return a
        media.verify_work(a);a.update(enabled=True,review_revision=a.get("review_revision",1)+1)
        return save("asset",a,db)
@router.post("/{pid}/proofs")
def proofs(pid:str,raw:dict):return evidence.add_proof(pid,raw)
@router.post("/{pid}/proofs/{id}/withdraw")
def withdraw(pid:str,id:str,raw:dict):
    account(pid);return evidence.revoke(pid,id,raw)
@router.post("/{pid}/week")
def new_week(pid:str,raw:dict):return notebook.week(pid,raw)
@router.post("/{pid}/entries")
def new_entry(pid:str,raw:dict):return notebook.save_entry(pid,raw)
@router.put("/{pid}/entries/{id}")
def update_entry(pid:str,id:str,raw:dict):return notebook.save_entry(pid,raw,id)
@router.post("/{pid}/entries/{id}/revision")
def revision(pid:str,id:str,raw:dict):return accounts.revise(pid,id,raw)
@router.get("/{pid}/entries/{id}/history")
def history(pid:str,id:str):
    account(pid);owned("entry",id,pid)
    return dict(versions=[x for x in many("entry_history",pid) if x["entry_id"]==id],
                candidates=[x for x in many("candidate",pid) if x["entry_id"]==id])
@router.post("/{pid}/entries/{id}/adopt")
def adopt(pid:str,id:str,raw:dict):return accounts.adopt(pid,id,raw)
@router.delete("/{pid}/entries/{id}")
def archive(pid:str,id:str,raw:dict):
    with conn(True) as db:
        account(pid,db);e=owned("entry",id,pid,db);version(e,raw)
        if e["status"]!="draft" or raw.get("confirmed") is not True:raise Problem("只能明确移除尚未确认的草稿。")
        notebook.archive(e,db,"用户移出排期");remove("entry",id,db);return dict(ok=True)
@router.post("/{pid}/entries/{id}/draft")
def draft(pid:str,id:str,raw:dict):return drafting.build(pid,id,raw)
@router.get("/{pid}/candidates/{id}")
def candidate(pid:str,id:str):
    with conn() as db:
        account(pid,db);d=owned("candidate",id,pid,db);drafting.check_candidate(pid,d,db);return d
@router.put("/{pid}/candidates/{id}")
def edit_candidate(pid:str,id:str,raw:dict):return drafting.edit(pid,id,raw)
@router.post("/{pid}/candidates/{id}/confirm")
def confirm(pid:str,id:str,raw:dict):return accounts.confirm(pid,id,raw)
@router.post("/{pid}/renders/{id}/verify")
def verify(pid:str,id:str,raw:dict):
    account(pid);r=owned("render",id,pid)
    accounts.validate(r["plan"]);accounts.verify_render(r)
    return dict(verified=True,files=list(r.get("file_hashes",{})))
@router.post("/{pid}/renders/{id}/remove")
def delete(pid:str,id:str,raw:dict):
    if raw.get("confirmed") is not True:raise Problem("请先确认移除。")
    with conn(True) as db:
        account(pid,db);r=owned("render",id,pid,db)
        for task in many("job",pid,db):
            if (task.get("result") or {}).get("render")==id:
                task.update(status="deleted",message="成片已移除");task.pop("result",None);save("job",task,db)
            elif task.get("account_plan")==r["plan_id"] and task.get("status") in ("queued","running"):
                raise Problem("成片还在收尾，请稍候。",409)
        accounts.removed(r,db);remove("render",id,db)
        plan=one("plan",r["plan_id"],db)
        plan.pop("render_id",None);plan["status"]="removed";save("plan",plan,db)
    shutil.rmtree(OUTPUT/id,ignore_errors=True)
    return dict(ok=True)

