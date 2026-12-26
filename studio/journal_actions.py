"""Change one column membership atomically. Never import a different card's products."""
from __future__ import annotations

import copy

from . import journal as j, notebook as nb, evidence, media, core
from .core import Problem, conn, many, one, save, uid


def _writeable(pid,proposal,db):
    fresh=j.suggestion(pid,proposal,db)
    if fresh["demo"] or not fresh["can_apply"]:
        raise Problem("这组数据仅可查看和复测，暂不能调整排期。",409)
    # A recommendation is about an existing column, never a rename of one.
    if not any(e.get("column_id")==fresh["column_id"] and e.get("column")==fresh["column"]
               and e.get("topic")==fresh["topic"] for e in many("entry",pid,db)):
        raise Problem("来源栏目当前不存在或已改名。请在运营计划中先核实。",409)
    return fresh


def _material(p,e,db,marker_version=2):
    """Bind the exact role, garment, permissions, window and manual choice."""
    pid=p["id"]
    goods=j._catalog(pid,e["products"],db)
    main=e.get("main_product") or (goods[0]["id"] if len(goods)==1 else "")
    if len(goods)==2 and (e.get("pair_ok") is not True or main not in [g["id"] for g in goods]):
        raise Problem("搭配稿需先自行确认联展与主推款，复盘不会替你勾选。",409)
    if goods and main not in [x["id"] for x in goods]:
        raise Problem("请先核对主推款与配件。",409)
    selected=[]
    for i,proof_id in e.get("selected",{}).items():
        proof=nb.owned("proof",proof_id,pid,db)
        asset=nb.owned("asset",proof["asset"],pid,db)
        if (not nb.fits(p,e,proof,int(i)) or not nb.usable(proof,asset)
                or media.verify_work(asset)!=proof["work_sha"]):
            raise Problem("手选镜头与当前款色、授权或题材不符。请先回选题核实。",409)
        selected.append(proof)
    context=dict(products=goods,main_product=main,no_pitch=evidence.no_pitch(e,p=p),topic=e["topic"])
    # A scheduling default does not change rights. Legacy changes still use
    # their original conservative account version until reviewed.
    identity=p.get("version") if marker_version==1 else {
        k:p.get(k) for k in ("id","name","industry","city","identity","facts","avoid",
                              "ban_sales","instructions","demo","sample")}
    return context,j._digest([identity,context,selected])


def _draft_hash(e,db):
    candidates=[x for x in many("candidate",e["project"],db)
                if x["entry_id"]==e["id"] and x["entry_version"]==e["version"]]
    return j._digest([e,candidates])


def _future(e):
    return (e.get("status")=="draft" and not any(e.get(k) for k in ("approved","current_job","render_id"))
            and e["date"]>j._now().date().isoformat())


def _eligible(e,s):
    return (_future(e) and e["column_id"]!=s["column_id"] and e["column"]!=s["column"]
            and all(e[k]==s[k] for k in ("goal","metric","channel","topic")))


def _preview(p,e,s,db):
    if not _eligible(e,s):
        raise Problem("请选择同一题材、目标、渠道和指标的未来草稿，已确认或同栏目不可改。",409)
    control=s["evidence"][1]
    if e["column_id"]!=control["column_id"] or e["column"]!=control["column"]:
        raise Problem(f"只可调整本次对照栏目「{control['column']}」的草稿。其他栏目未参与这组对照。",409)
    context,marker=_material(p,e,db)
    if context!=s["context"]:
        raise Problem("主推、配件、款色或销售用途有差别。保留原题，可另建待核草稿。",409)
    out=dict(target=e["id"],version=e["version"],before=e["column"],after=s["column"],
             before_id=e["column_id"],after_id=s["column_id"],date=e["date"],time=e["time"],
             context=context,channel=e["channel"],goal=e["goal"],metric=e["metric"],marker=marker,
             selected=len(e.get("selected",{})),locked=e.get("manual",{}).get("locked",[]),
             ending=e.get("ending",""),form=e["form"],audience=e["audience"],platform=s["platform"],
             platform_account=s["platform_account"],traffic=s["traffic"],
             suggestion={"project":p["id"],"fingerprint":s["fingerprint"],"window":s["window"]})
    out["token"]=j._digest([out,_draft_hash(e,db),p.get("version")])
    return out


def preview(pid,raw):
    j._keys(raw,{"suggestion"})
    with conn() as db:
        db.execute("BEGIN")
        p=nb.account(pid,db)
        s=_writeable(pid,raw.get("suggestion"),db)
        options,reasons=[],[]
        for target in sorted(many("entry",pid,db),key=lambda e:(e["date"],e["time"])):
            if not _future(target) or target["column_id"]==s["column_id"]:
                continue
            try:options.append(_preview(p,target,s,db))
            except Problem as error:
                reasons.append(dict(date=target["date"],time=target["time"],reason=str(error)))
        return dict(options=options,reasons=reasons)


def apply(pid,target,raw):
    j._keys(raw,{"version","suggestion","confirmed","confirmed_account","preview"})
    if type(raw.get("version"))!=int or raw.get("confirmed") is not True or raw.get("confirmed_account") is not True:
        raise Problem("请核对唯一平台账号，比较前后栏目并单独确认采纳。")
    with conn(True) as db:
        p=nb.account(pid,db)
        e=nb.owned("entry",target,pid,db)
        proposal=raw.get("suggestion")
        s=_writeable(pid,proposal,db)
        existing=next((c for c in many("journal_change",pid,db) if c["token"]==raw.get("preview")),None)
        if existing:
            if (existing["state"]=="applied" and existing["entry_id"]==target
                and existing["suggestion"]["fingerprint"]==s["fingerprint"]
                and raw.get("version")==existing["before"]["version"]
                and _draft_hash(e,db)==existing["after_hash"] and _future(e)
                and _material(p,e,db)[1]==existing["marker"]):
                return e
            raise Problem("这次采纳已处理。请刷新，不会重复调整。",409)
        nb.version(e,raw)
        diff=_preview(p,e,s,db)
        if diff["token"]!=raw.get("preview"):
            raise Problem("排期、候选或证据已变化，请刷新比较。",409)
        # Work exclusively from a full copy of the destination. The only two
        # business fields that can change are the name and ID of its column.
        new=dict(e,column=s["column"],column_id=s["column_id"],version=e["version"]+1)
        if _material(p,new,db)[1]!=diff["marker"]:
            raise Problem("新栏目不能沿用原题的素材与许可。",409)
        nb.archive(e,db,"复盘 · 切换一条草稿的栏目")
        save("entry",new,db)
        modified={k for k in e.keys()|new.keys() if e.get(k)!=new.get(k)}
        if not {"column","column_id"}<=modified<={"column","column_id","version","updated"}:
            raise Problem("变更超出栏目范围，已撤销。",409)
        save("journal_change",dict(id=uid(),project=pid,entry_id=target,token=diff["token"],
             state="applied",before=e,after_hash=_draft_hash(new,db),after_version=new["version"],
             marker=diff["marker"],marker_version=2,column=new["column"],column_id=new["column_id"],
             suggestion=diff["suggestion"],platform=s["platform"],platform_account=s["platform_account"],
             source_ids=[r["render_id"] for g in s["evidence"] for r in g["evidence"]]),db)
        return new


def _check_original(p,row,db):
    # Reverting only restores the target draft. The recommendation's other
    # films are never read into it and need not remain licensed for this step.
    try:
        marker=_material(p,row["before"],db,row.get("marker_version",1))[1]
    except (Problem,OSError,KeyError) as exc:
        raise Problem("原稿的款色、手选镜头或许可已失效。请核实后另建新稿。",409) from exc
    if marker!=row["marker"]:
        raise Problem("原稿的账号资料、商品或许可已变化。请重新建稿核准。",409)


def _unchanged(pid,row,db):
    e=one("entry",row["entry_id"],db,False)
    return bool(e and e["project"]==pid and _future(e) and _draft_hash(e,db)==row["after_hash"])


def changes(pid,reports,db):
    valid={x["fingerprint"] for s in reports for x in s.get("suggestions",[]) if x["can_apply"]}
    result=[]
    account=nb.account(pid,db)
    for x in many("journal_change",pid,db):
        before=x["before"]
        reason=""
        available=x["state"]=="applied"
        if available:
            try:_check_original(account,x,db)
            except Problem as exc:
                reason=str(exc)
                available=False
        undo=available and _unchanged(pid,x,db)
        result.append(dict(id=x["id"],entry_id=x["entry_id"],created=x["created"],state=x["state"],
                           before=before["column"],after=x["column"],before_id=before["column_id"],
                           after_id=x["column_id"],date=before["date"],time=before["time"],
                           version=x["after_version"],window=x["suggestion"]["window"],
                           stale=x["suggestion"]["fingerprint"] not in valid,
                           undo=undo,copy=x.get("copy",""),can_copy=available and not x.get("copy"),
                           recovery_reason=reason))
    return result


def recover(pid,key,raw):
    j._keys(raw,{"op","confirmed","version","date","time"})
    if raw.get("confirmed") is not True:
        raise Problem("请确认撤销或另存。")
    op=core.pick(raw.get("op"),("undo","copy"),"操作")
    with conn(True) as db:
        row=nb.owned("journal_change",key,pid,db)
        p=nb.account(pid,db)
        if row["state"]!="applied" or type(raw.get("version"))!=int or raw["version"]!=row["after_version"]:
            raise Problem("这项变更已处理或版本不符。",409)
        _check_original(p,row,db)
        before=copy.deepcopy(row["before"])
        if op=="undo":
            if not _unchanged(pid,row,db):
                raise Problem("采纳后又改过或排期已过，请另存旧稿，不覆盖当前版本。",409)
            current=nb.owned("entry",row["entry_id"],pid,db)
            nb.archive(current,db,"复盘 · 撤销上次栏目切换")
            before["version"]=current["version"]+1
            row["state"]="undone"
        else:
            if row.get("copy"):
                raise Problem("已另存找回，查看原有副本。",409)
            before.update(id=uid(),date=core.day(raw.get("date")),time=core.clock(raw.get("time")),
                          batch=uid(),version=1)
            for k in ("created","updated","reason","recommendation"):
                before.pop(k,None)
            if not _future(before):
                raise Problem("请为另存稿选择未来日期。")
            nb.ensure_free(before,db)
            row["copy"]=before["id"]
        save("journal_change",row,db)
        return save("entry",before,db)

