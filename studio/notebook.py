"""Local account records, shooting requests, and atomic schedule changes."""
from __future__ import annotations
import hashlib, json, re, unicodedata
from . import editorial,brief_check,inquiry
from datetime import date,timedelta
from .core import (Problem,one,many,save,conn,now,uid,day,clock,txt,number,pick,safeid)
from .catalog import (template,templates,INDUSTRIES,GOALS,GOAL_METRICS,STYLES,week_topics,required_items)

def fp(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def require(text,n,label):
    value=txt(text,n)
    if not value:raise Problem("请填写"+label+"。")
    return value
def account(pid,db=None):
    p=one("project",pid,db)
    if p.get("entity")!="account":raise Problem("请先选择一个内容账号。")
    return p
def owned(kind,id,pid,db=None):
    x=one(kind,id,db)
    if x["project"]!=pid:raise Problem("这条资料属于其他账号，不能混用。",409)
    return x
def version(old,body):
    if type(body.get("version"))!=int or body["version"]!=old["version"]:
        raise Problem("资料已有新版本。请重新打开后核对，当前操作没有覆盖它。",409)
def profile(raw,old=None,demo=False):
    p={**(old or dict(id=uid(),version=0,sample=False,entity="account",demo=demo))}
    ind=raw.get("industry",p.get("industry"))
    if not isinstance(ind,str) or ind not in INDUSTRIES:raise Problem("目前支持服装店、餐饮、工厂，请明确选择行业。")
    if old and ind!=old["industry"]:raise Problem("切换行业请建独立账号，原有授权和栏目不能直接沿用。")
    p["industry"]=ind
    for k,n in (("name",32),("city",26),("identity",180),("facts",520),("audience",75),("avoid",240),("style",100),("instructions",500)):
        p[k]=txt(raw.get(k,p.get(k,"")),n)
    p["name"]=require(p["name"],32,"账号或门店名称")
    p["time"]=clock(raw.get("time",p.get("time","19:30")))
    p["ban_sales"]=raw.get("ban_sales",p.get("ban_sales",False))
    if not isinstance(p["ban_sales"],bool):raise Problem("请明确账号是否禁止销售引导。")
    p["editorial"]=editorial.preferences(p)
    p["version"]+=1
    return p
def profile_signature(p):
    return fp({k:p[k] for k in ("id","industry","name","city","identity","facts","avoid","demo")})
def new_product(pid,raw,db,old=None):
    p=account(pid,db)
    if p["industry"]!="apparel":raise Problem("衣物档案仅用于服饰账号。")
    item=dict(old or dict(id=uid(),project=pid,version=0))
    if old:version(old,raw)
    for key,limit in (("name",32),("color",20),("sku",32),("facts",360),("sizes",300),("price",70)):
        item[key]=txt(raw.get(key,item.get(key,"")),limit)
    item["price_channel"]=pick(raw.get("price_channel",item.get("price_channel","both")),("both","store","shop"),"适用报价渠道")
    item["price_scope"]=pick(raw.get("price_scope",item.get("price_scope","单件")),("单件","券后","会员","门店","电商"),"报价范围")
    for key in ("valid_from","valid_until"):
        stamp=raw.get(key,item.get(key,""))
        item[key]=day(stamp) if stamp!="" else ""
    if item["valid_from"] and item["valid_until"] and item["valid_from"]>item["valid_until"]:
        raise Problem("报价有效期结束不能早于开始。")
    if (item["price_channel"],item["price_scope"]) in (("store","电商"),("shop","门店")):
        raise Problem("报价渠道与报价范围互相冲突，请核实。")
    require(item["name"],32,"商品名称")
    require(item["color"],20,"颜色或色号")
    require(item["sku"],32,"款号")
    if any(str(o["sku"]).casefold()==item["sku"].casefold() and o["color"]==item["color"] and o["id"]!=item["id"] for o in many("product",pid,db)):
        raise Problem("这个账号已经有相同款号和颜色，请直接选择。",409)
    if old and any(old[k]!=item[k] for k in ("name","sku","color")):
        if any(q.get("enabled") and old["id"] in q.get("products",[]) for q in many("proof",pid,db)):
            raise Problem("这件商品已有镜头核准，名称、款号和颜色不能直接替换。请另建款色，或先撤销关联的片段核准。",409)
    if old and item==old:return old
    item["version"]+=1
    return save("product",item,db)
def checked_ids(ids,pid,db):
    if not isinstance(ids,list) or len(ids)>2 or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):
        raise Problem("请选择零至两件不同的本账号商品。")
    for i in ids:owned("product",i,pid,db)
    return ids
def column_key(topic,name):
    return fp([topic,unicodedata.normalize('NFKC',name).strip().casefold()])[:20]
def choose_goal(t,raw,base):
    choice=pick(raw.get("goal",base.get("goal",t["goal"])),GOALS,"创作目标")
    if choice=="convert" and t["goal"]!="convert":raise Problem("这个题材是非销售内容，若需转化请选择商业题材。")
    return choice
def entry(p,raw,db,old=None):
    topic=raw.get("topic",(old or {}).get("topic"))
    t=template(p,topic);pid=p["id"]
    keep=old if old and old["topic"]==topic else {}
    goal=choose_goal(t,raw,keep)
    metric=pick(raw.get("metric",keep.get("metric") if goal==keep.get("goal") else GOAL_METRICS[goal][0] if t["goal"]!=goal else t["metric"]),GOAL_METRICS[goal],"主要指标")
    channel=pick(raw.get("channel",keep.get("channel","shop" if topic in ("details","light") else "store")),["store","shop"],"经营渠道")
    if p["industry"]!="apparel" and channel=="shop":raise Problem("餐饮与工厂账号请使用本地经营渠道。")
    products=checked_ids(raw.get("products",keep.get("products",[])),pid,db)
    limit=1 if topic=="care" else t["goods"]
    if products and len(products)!=limit:raise Problem("这条内容关联的商品数与题材不符。")
    if len(products)==2 and raw.get("pair_ok",keep.get("pair_ok",False) if products==keep.get("products") else False) is not True:
        raise Problem("请明确同意这两款在一条视频中联合展示。")
    main=raw.get("main_product",keep.get("main_product","") if products==keep.get("products") else "")
    if not isinstance(main,str) or (main and main not in products):
        raise Problem("主推款必须来自这条选题已选的商品。")
    if len(products)==1:main=products[0]
    when=day(raw.get("date",(old or {}).get("date",date.today().isoformat())))
    at=clock(raw.get("time",(old or {}).get("time",p["time"])))
    form=pick(raw.get("form",keep.get("form",t["form"])),STYLES,"呈现形式")
    name=txt(raw.get("column",keep.get("column","")),32) or t["label"]
    audience=txt(raw.get("audience",keep.get("audience","")),75) or p["audience"] or t["who"]
    card=dict(id=old["id"] if old else uid(),project=pid,version=(old or {}).get("version",0)+1,
        topic=topic,industry=p["industry"],form=form,goal=goal,metric=metric,column=name,
        column_id=keep.get("column_id") if keep and raw.get("new_column") is not True else column_key(topic,name),
        audience=audience,date=when,time=at,products=products,pair_ok=len(products)==2,status="draft",
        channel=channel,main_product=main,question=txt(raw.get("question",keep.get("question","")),180),brief=txt(raw.get("brief",keep.get("brief","")),330),
        ending=txt(raw.get("ending",(old or {}).get("ending","")),46),
        ending_lock=raw.get("ending_lock",(old or {}).get("ending_lock",False)) is True,
        selected=keep.get("selected",{}) if products==keep.get("products") else {},manual=keep.get("manual",{}),batch=(old or {}).get("batch") or uid())
    # This explicit prohibition survives a change of topic or a recommendation.
    flag=raw.get("no_pitch",(old or {}).get("no_pitch",False))
    if not isinstance(flag,bool):raise Problem("请明确选择是否禁止销售引导。")
    card["no_pitch"]=flag or editorial.prohibits(card["question"])
    if old:
        if "origin_id" in old:
            card.update(origin_id=old["origin_id"],origin_version=old.get("origin_version"))
            if "origin_summary" in old:card["origin_summary"]=old["origin_summary"]
    elif raw.get("origin_id"):
        if raw.get("change_ok") is not True:
            raise Problem("换题需明确同意另存新题，最初的问题会继续保留。")
        source=owned("entry",raw["origin_id"],pid,db)
        if "origin_version" in raw and raw["origin_version"]!=source["version"]:
            raise Problem("原题刚刚有变动，请重新打开后核实。",409)
        card.update(origin_id=source["id"],origin_version=source["version"],
                    origin_summary={k:source.get(k,"") for k in ("date","time","topic","column","question","brief","channel")},
                    no_pitch=card["no_pitch"] or source.get("no_pitch",False) or editorial.prohibits(source.get("brief","")))
        if source["topic"]==topic and source.get("question","")==card["question"] and source.get("brief","")==card["brief"]:
            raise Problem("请明确新题要展示什么，勿把原问题重复登记为已解决。")
    if keep.get("planning_note"):card["planning_note"]=keep["planning_note"]
    if old and old.get("reason") and keep:
        card['reason']=old['reason']
        if old.get("recommendation"):card['recommendation']=old["recommendation"]
    if card["ending"]:card["ending_lock"]=True
    if "selected" in raw:
        if not isinstance(raw["selected"],dict):raise Problem("镜头选择无效。")
        selected={}
        for k,ref in raw["selected"].items():
            pick(k,["0","1","2"],"分镜序号")
            if ref:
                proof=owned("proof",ref,pid,db)
                if not fits(p,card,proof,int(k)) or not usable(proof,owned("asset",proof["asset"],pid,db)):raise Problem(f"第 {int(k)+1} 镜的用途、款色、授权或角色不符。")
                selected[k]=ref
        card["selected"]=selected
    return card
def ensure_free(card,db):
    for row in many("entry",card["project"],db):
        if row["id"]!=card["id"] and (row["date"],row["time"])==(card["date"],card["time"]):
            raise Problem(row["date"]+" "+row["time"]+" 已有「"+row["column"]+"」，请调整时间或编辑已有题。",409)
def archive(e,db,reason):
    save("entry_history",dict(id=uid(),project=e["project"],entry_id=e["id"],reason=reason,previous=e),db)
def save_entry(pid,raw,id=None):
    with conn(True) as db:
        p=account(pid,db);old=owned("entry",id,pid,db) if id else None
        if old:
            version(old,raw)
            if old["status"]!="draft":raise Problem("已确认的片子请先建修订版，旧成片仍会保留。",409)
            if old.get("manual") and raw.get("topic",old["topic"])!=old["topic"] and raw.get("reset_manual") is not True:
                raise Problem("换题会解绑旧镜头与手写内容，请先确认另存原稿。",409)
            archive(old,db,"编辑计划")
        card=entry(p,raw,db,old);ensure_free(card,db)
        return save("entry",card,db)
def week(pid,raw):
    with conn(True) as db:
        p=account(pid,db)
        if "version" in raw:version(p,raw)
        start=date.fromisoformat(day(raw.get("start")))
        # Explicit week composition has priority over an inferred subject. The
        # account prohibition itself cannot be lifted by a weekly checkbox.
        pref=editorial.preferences(p)
        exclusive=pref["exclusive"] and not raw.get("days") and raw.get("mix") is not True
        focus=raw.get("focus",pref["focus"])
        qty=raw.get("counts",dict(life=3,learn=2,convert=2))
        if not isinstance(qty,dict) or set(qty)!=set(GOALS):raise Problem("请设置三类目的的条数。")
        qty={k:number(n,0,7,"每周条数",True) for k,n in qty.items()}
        if raw.get("channel") is not None:pick(raw["channel"],["","store","shop"],"经营渠道")
        if "no_pitch" in raw and type(raw["no_pitch"]) is not bool:raise Problem("请明确选择是否禁止销售引导。")
        if exclusive:
            key=pref["focus"];target=template(p,key)["goal"]
            expected={k:7 if k==target else 0 for k in GOALS}
            if ("counts" in raw and qty!=expected) or focus!=key:
                raise Problem("常驻要求只讲一个题材。若要改题或调整配比，请明确改用本周设置。")
            qty=expected
        if sum(qty.values())!=7:raise Problem("本周的三个目的合计应为 7 条。")
        topics=[focus]*7 if exclusive else week_topics(p,qty,focus)
        day_specs=raw.get("days")
        if day_specs is not None:
            if not isinstance(day_specs,list) or len(day_specs)!=7 or any(not isinstance(d,dict) for d in day_specs):
                raise Problem("自定计划需要七个选题。")
        saved=[];batch=uid()
        if start.year>9998:raise Problem("请选择可用的日期。")
        for i,topic in enumerate(topics):
            spec=dict(topic=topic,date=(start+timedelta(days=i)).isoformat(),time=raw.get("time",p["time"]),brief=raw.get("brief",""))
            if raw.get("channel"):spec["channel"]=raw["channel"]
            if raw.get("question"):spec["question"]=raw["question"]
            if raw.get("audience"):spec["audience"]=raw["audience"]
            if "no_pitch" in raw:spec["no_pitch"]=raw["no_pitch"]
            if day_specs:spec.update({k:v for k,v in day_specs[i].items() if k not in ("date","id","project")})
            if raw.get("no_pitch") is True or editorial.prohibits(txt(raw.get("brief",""),330)):spec["no_pitch"]=True
            curr=entry(p,spec,db);curr["batch"]=batch
            if exclusive:curr["planning_note"]="本周只排"+template(p,topic)["label"]+"。每条都需不同的经历或镜头，避免重复使用同一组证据。"
            elif i==0 and pref["focus"]==topic and not day_specs:curr["planning_note"]="根据常驻要求，首条优先安排"+template(p,topic)["label"]+"。"
            ensure_free(curr,db);saved.append(save("entry",curr,db))
        return saved
def fits(p,e,q,i):
    req=required_items(e["topic"],e["products"],i)
    t=template(p,e["topic"])
    return (q.get("project")==p["id"] and q.get("topic")==e["topic"] and q.get("role")==i
        and q.get("enabled") is True and q.get("rights") is True and q.get("verified") is True
        and (q.get("use")=="both" or q.get("use")=="neutral" and e["goal"]!="convert"
             or q.get("use")=="commercial" and e["goal"]=="convert" and not (editorial.protected(p) or e.get("no_pitch") or editorial.prohibits(e.get("brief",""))))
        and (q.get("person")=="none" or q.get("consent") is True)
        and (e["topic"]!="customer" or q["person"]=="guest" and q.get("consent") is True)
        and len(e["products"])>=t["goods"] and sorted(q.get("products",["?"]))==sorted(req))
def usable(q,a):
    return (bool(a) and a.get("enabled") is True and q.get("asset_version",1)==a.get("review_revision",1)
            and q.get("sha")==a.get("sha") and q.get("work_sha")==a.get("work_sha",a.get("sha")))
def _triples(rows, pool):
    """Try matched takes first. Never join different events or cycle clips just to fill a week."""
    from itertools import product
    groups=[]
    for row in rows:
        choices=[row["proof"]] if row["locked"] else row["choices"]
        group={}
        for gid in choices:
            q=pool[gid]
            c=q.get("check") or {}
            key=(q.get("event",""),c.get("kind",""),c.get("take","").casefold(),c.get("size","").casefold())
            group.setdefault(key,[]).append(gid)
        groups.append(group)
    seen=set()
    shared=[k for k in groups[0] if k in groups[1] and k in groups[2]]
    for k in shared:
        for triple in zip(*(g[k] for g in groups)):
            seen.add(triple)
            yield triple,True
    # Missing take metadata on one clip may still support a generic visual
    # display, never a fit or transparency conclusion. Try a bounded fallback.
    alternatives=[[r["proof"]] if r["locked"] else r["choices"] for r in rows]
    for opts in [*[[g[k] for g in groups] for k in shared],alternatives]:
        for triple in product(*opts):
            if triple in seen:continue
            seen.add(triple)
            yield triple,False
            if len(seen)>=2048:return


def coverage(p,e,proofs,assets,*,extra="",used=None):
    from .evidence import overlapping
    t=template(p,e["topic"]);needs=[];rows=[]
    request=inquiry.intent(p,e,extra)
    keys=brief_check.requirements(p,e,extra)
    pool={q["id"]:q for q in proofs}
    used=used or {}
    if t["goods"]>len(e["products"]):needs.append("先选本片要展示的"+("上衣和下装" if t["goods"]==2 else "款色"))
    for i,role in enumerate(t["roles"]):
        allow=[r for r in proofs if fits(p,e,r,i) and usable(r,assets.get(r["asset"]))]
        chosen=e.get("selected",{}).get(str(i))
        if keys:
            allow.sort(key=lambda u:-sum(brief_check.supported(k,u) for k in keys))
        pick_id=chosen if chosen and any(u["id"]==chosen for u in allow) else (allow[0]["id"] if allow and not chosen else None)
        if not pick_id:needs.append(("重新确认 · " if chosen else "待拍 · ")+role)
        rows.append(dict(index=i,role=role,choices=[u["id"] for u in allow],proof=pick_id,locked=bool(chosen)))
    best=None
    repeat_of=""
    if not needs:
        for trio,matched in _triples(rows,pool):
            clips=[pool[g] for g in trio]
            if any(overlapping(clips[i],clips[j]) for i,j in ((0,1),(0,2),(1,2))):
                continue
            result=inquiry.assess(p,e,clips,extra,request)
            ok=result["action"]=="ready"
            hit=used.get(result["idea"],"") if ok else ""
            # A different recombination of already selected unnamed scenes does
            # not count as a new experience, regardless of wording or channel.
            if not hit and ok and not matched and used and not all(r["locked"] for r in rows):
                hit=next((data for data in used.values() if data["topic"]==e["topic"] and
                          any(g in data["proofs"] for g in trio) and data["kind"]==result["kind"]),None)
            omitted=brief_check.missing(keys,clips)
            score=(ok and not omitted and not hit,ok and not omitted,-len(omitted),matched)
            if best is None or score>best:
                best=score;repeat_of=hit
                for row,g in zip(rows,trio):row["proof"]=g
            if score[0]:break
        if best is None:needs.append("镜头时段重复，请另选独立片段或解除选镜限制。")
    picked=[pool.get(r["proof"]) for r in rows]
    gaps=brief_check.missing(keys,picked)
    result=inquiry.assess(p,e,picked,extra,request)
    if repeat_of:
        reason=repeat_of["when"]+" 已安排相同内容。请再提供一件不同的事或一个有新依据的答案，勿仅换标题、渠道或结尾。"
        result.update(action="repeat",answer="",advice=reason,repeat_of=repeat_of["id"])
    if result["action"]!="ready":
        if result["advice"] not in gaps:gaps.insert(0,result["advice"])
    elif gaps or needs:
        result.update(action="verify",answer="",advice=(gaps+needs)[0],idea="")
    points=[brief_check.label(k) for k in keys]
    if request["kind"] not in ("event","display"):
        points.insert(0,request["label"])
    return dict(ready=not needs and not gaps,needs=list(dict.fromkeys(needs+gaps)),shots=rows,
                points=points,gaps=gaps,inquiry=result)


def plan_coverage(p,entries,proofs,assets,*,requests=None):
    """Resolve a week identically when displaying, writing and confirming a draft.

    A separately entered card may knowingly reuse material. The automatic week
    reserves one independent answer per slot. Already confirmed versions take
    precedence. Never change the order of the list supplied by the caller.
    """
    requests=requests or {}
    groups={}
    def order(e):
        return (e.get("status")=="draft",not bool(e.get("_original_locks",e.get("selected"))),e["date"],e["time"],e["id"])
    for e in sorted(entries,key=order):
        used=groups.setdefault(e.get("batch") or e["id"],{})
        c=coverage(p,e,proofs,assets,extra=requests.get(e["id"],""),used=used)
        e["coverage"]=c
        if c["ready"]:
            info=c["inquiry"]
            used[info["idea"]]=dict(id=e["id"],when=e["date"]+" "+e["time"],topic=e["topic"],
                                     kind=info["kind"],proofs=[r["proof"] for r in c["shots"]])
    return entries


def coverage_for_draft(p,e,db,extra="",ids=None):
    # Use only entries from this job's week and the same project. The actual
    # draft must pass the same allocation that powers the calendar.
    pid=p["id"]
    siblings=[x for x in many("entry",pid,db) if x.get("batch")==e.get("batch") and x["id"]!=e["id"]]
    target=dict(e)
    if ids is not None:
        target["_original_locks"]=e.get("selected",{})
        target["selected"]={str(i):value for i,value in enumerate(ids)}
    proofs=many("proof",pid,db)
    assets={a["id"]:a for a in many("asset",pid,db)}
    if not siblings:return coverage(p,target,proofs,assets,extra=extra)
    plan_coverage(p,[*siblings,target],proofs,assets,requests={e["id"]:extra})
    return target["coverage"]

