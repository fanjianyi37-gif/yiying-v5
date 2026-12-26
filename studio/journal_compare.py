"""Independent checks for exact-window observations and manual column experiments."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from fractions import Fraction

from . import journal as j


def _rate(rows,key):
    usable=[x for x in rows if x[key] is not None]
    views=sum(x["views"] for x in usable)
    total=sum(x[key] for x in usable) if usable else None
    return dict(n=len(usable),total=total,views=views,
                rate=round(total*1000/views,3) if views else None)


def _exact(group):
    return Fraction(group["total"],group["views"])


def _describe(works,common,stamp):
    metric=common["metric"]
    other=j.SECONDARY[metric]
    main=_rate(works,metric)
    aux=_rate(works,other)
    warnings=[]
    if aux["n"]<len(works):
        warnings.append(f"{j.PRIMARY[other]}缺 {len(works)-aux['n']} 条，未知不作零。")
    if aux["total"]==0:
        warnings.append(f"有记录的{j.PRIMARY[other]}合计为零。")
    cutoff=(stamp.date()-timedelta(days=13)).isoformat()
    recent=_rate([x for x in works if x["published_at"][:10]>=cutoff],other)
    previous=_rate([x for x in works if x["published_at"][:10]<cutoff],other)
    if recent["views"] and previous["views"] and _exact(recent)<_exact(previous):
        warnings.append(f"近 14 天每千播{j.PRIMARY[other]}从 {previous['rate']:g} 降至 {recent['rate']:g}，先核对归因。")
    # Once a creative and all its versions have been reduced to one observation,
    # omitting that observation removes the entire independent unit.
    omitted=[]
    for row in works:
        total=main["total"]-row[metric]
        views=main["views"]-row["views"]
        omitted.append(dict(post_id=row["post_id"],total=total,views=views,n=len(works)-1,
                            rate=round(1000*total/views,3) if views else None))
    return dict(**common,**main,column_id=works[0]["column_id"],column=works[0]["column"],
                evidence=works,secondary=other,secondary_summary=aux,warnings=warnings,
                eligible=len(works)>=j.MIN_WORKS,omissions=omitted)


def _coalesce(work):
    """Union duplicates transitively. Exclude ambiguous cross-column reuse on both sides."""
    parents={}
    def find(k):
        parents.setdefault(k,k)
        while parents[k]!=k:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k

    for post,row in work:
        own=("post",post["id"])
        keys=[("entry",post["entry_id"]),("movie",post["movie_sha"])]
        keys.extend((kind,digest) for kind,digest in post["creative"].items() if digest)
        for key in keys:
            parents[find(key)]=find(own)
    clusters=defaultdict(list)
    for post,row in work:
        clusters[find(("post",post["id"]))].append((post,row))
    for versions in clusters.values():
        if len({p["column_id"] for p,_ in versions})!=1:
            for _,row in versions:
                row["reason"]="同一创意跨栏目，归属有歧义，暂不比较"
            continue
        for post,row in versions[1:]:
            match="相同成片文件" if post["movie_sha"]==versions[0][0]["movie_sha"] else "同卡或同组创意"
            row["reason"]=match+"重复，只保留最近合格的一次"
        post,row=versions[0]
        row["versions"]=len(versions)
        yield post,row


def _row(post,row):
    info={k:post.get(k) for k in (*j.META,"external_id","title","render_id","published_at","version")}
    info.update(post_id=post["id"],observation_id=row["id"],as_of=row["as_of"],traffic=row["traffic"],
                obs_version=row["version"],receipt=row.get("receipt",{}).get("sha256"),
                release=post.get("release_version"),pending=row["pending"],versions=row.get("versions",1),
                context={k:post.get(k) for k in ("products","main_product","no_pitch","topic")},
                **{k:row[k] for k in j.FIELDS})
    return info


def _provenance(post,row,demo,check):
    if demo:return "演示数据只供练习，不作为真实建议"
    if not post["external_id"]:return "还没有平台作品号，请先补号再核凭据"
    if row["traffic"]=="unknown":return "流量来源未区分，暂不比较"
    if not post.get("release_version") or not all(post.get(k) for k in j.META):return "没有交接版本，仅作历史登记"
    if not post.get("creative"):return "没有可核对的原片与创意，无法确认独立性"
    if not row.get("receipt"):return "未附核对凭据，仅作手动记录"
    if row["receipt"]["binding"]!=j._binding(row,post):
        return "核对依据与当前记录版本不符，需重新核对"
    return check(post,row)


def _conflicts(posts,history,demo,check):
    """Only compare two certified cumulative play counts for the same traffic.

    An unconfirmed value, paid traffic or a current counter must not suppress a
    valid organic report. Never infer cumulative monotonicity for rates.
    """
    pairs=defaultdict(dict)
    for row in history:
        if row["status"]=="active" and not row["window_note"] and row.get("receipt"):
            pairs[row["post_id"],row["traffic"]][row["window"]]=row
    conflicts=set()
    for key,pair in pairs.items():
        if 24 not in pair or 72 not in pair or pair[24]["views"]<=pair[72]["views"]:continue
        post=posts[key[0]]
        if post["active"] and not any(_provenance(post,r,demo,check) for r in pair.values()):
            conflicts.add(key)
    return conflicts


def _proposal(project,common,local,stamp,single_owner,locked,conflict=False):
    """Never infer that a garment or a metric caused the observed difference."""
    local.sort(key=_exact,reverse=True)
    best,control=local[:2]
    if _exact(best)==_exact(control):
        return None,"领先栏目的千播率并列，只补样，不调整。"
    low=min(x["n"] for x in local)<4
    unstable=False
    rounded_tie=best["rate"]==control["rate"]
    for group in local:
        for omit in group["omissions"]:
            stable=(_exact(omit)>_exact(control) if group is best else _exact(best)>_exact(omit))
            omit["same_direction"]=stable
            omit["display_tie"]=omit["rate"]==(control["rate"] if group is best else best["rate"])
            if omit["display_tie"]:rounded_tie=True
            if not stable:unstable=True
    if unstable:
        return None,"去掉一套内容后打平或反转，请补样，不调整。"
    all_rows=[r for group in local for r in group["evidence"]]
    warnings=list(best["warnings"])
    metric=common["metric"]
    other=j.SECONDARY[metric]
    a,b=best["secondary_summary"],control["secondary_summary"]
    if a["views"] and b["views"] and _exact(a)<_exact(b):
        warnings.append(f"该栏目的每千播{j.PRIMARY[other]}低于对照，请同时核对后续表现。")
    blockers=[]
    if low: blockers.append("有栏目只有三组，保留复测。每栏至少四组且去一仍同向才可申请。")
    if not single_owner: blockers.append("当前项目有多个平台或账号，不能确定未来排期归属。")
    if locked: blockers.append("同口径还有更正待核，复核后再比较。")
    if conflict: blockers.append("同口径有 72 小时累计播放低于首日的记录。先核对两份报告。")
    if rounded_tie: blockers.append("按页面精度，原始对照或逐组剔除后显示并列。差别过小，只保留复测。")
    if common["traffic"]!="organic":blockers.append("付费作品只在同来源内比较，不据此改排期。")
    if len({j._digest(x["context"]) for x in all_rows})>1:
        blockers.append("两侧题材、销售用途或款色角色不一致，不能替换栏目。")
    if any(len({x["column"] for x in g["evidence"]})>1 for g in local):
        blockers.append("同一栏目有不同名称，需先核实归属。")
    first=best["evidence"][0]
    source={k:first[k] for k in (*j.META,"render_id","post_id","context") if k not in common}
    def printed(group):return f"{group['rate']:.3f}".rstrip("0").rstrip(".")
    reason=(f"「{best['column']}」每千播{j.PRIMARY[metric]} {printed(best)}，"
            f"对照「{control['column']}」为 {printed(control)}。只作下次复测参考。")
    return dict(**common,**source,project=project,demo=False,reason=reason,warnings=warnings,
                can_apply=not blockers,blockers=blockers,source_ids=[x["render_id"] for x in best["evidence"]],
                evidence=local,fingerprint=j._digest([project,common,local,blockers])),None


def summarize(posts,observations,window,stamp,demo,check):
    start=stamp.date()-timedelta(days=j.DAYS-1)
    end=stamp.date()
    by_id={x["id"]:x for x in posts}
    history=[]
    by_post=defaultdict(list)
    pending={x["prior"] for x in observations if j._state(x)=="pending" and x["demo"]==demo}
    for raw in observations:
        pid=raw["post_id"]
        if pid not in by_id or raw["demo"]!=demo:continue
        row=j._detail(by_id[pid],raw)
        row.update(reason=row["window_note"],pending=row["id"] in pending)
        history.append(row)
        if row["window"]==window:
            by_post[pid].append(row)
    # Informational totals and evidence-backed comparisons are intentionally distinct:
    # an on-time manual value cannot invalidate or replace a verified cohort.
    declared=defaultdict(list)
    sources=defaultdict(list)
    paused=set()
    conflicts=_conflicts(by_id,history,demo,check)
    conflicted_scopes=set()
    latest={}
    latest_rows={}
    excluded=[]
    owners={(p["platform"],p["platform_account"]) for p in posts if p["active"]}
    counted=set()
    for p in sorted(posts,key=lambda x:(x["published_at"],x["id"]),reverse=True):
        k=p["id"]
        reason=""
        if not p["active"]:reason="本地记录已撤销"
        elif not start.isoformat()<=p["published_at"][:10]<=end.isoformat():
            reason=f"不在近 {j.DAYS} 天的发布样本内"
        elif not by_post[k]:reason=f"缺少 {window} 小时观测"
        if reason:
            excluded.append(dict(post_id=k,title=p["title"],reason=reason))
            continue
        exact=[]
        for row in by_post[k]:
            if row["status"]!="active":
                row["reason"]={"pending":"更正待核","replaced":"旧版已替代","rejected":"更正未采纳"}.get(row["status"],"历史")
            if row["reason"]: continue
            exact.append(row)
            scope=tuple(p[key] for key in ("platform","platform_account","channel","goal","metric"))+(row["traffic"],)
            if row["pending"]:paused.add(scope)
            declared[(scope,p["column_id"])].append(_row(p,row))
            if (k,row["traffic"]) in conflicts:
                row["reason"]="同一流量来源的 72 小时累计播放低于 24 小时。仅留手记，请核对两份报告并更正。"
                conflicted_scopes.add(scope)
            elif row["views"]<j.MIN_VIEWS:
                row["reason"]=f"低于 {j.MIN_VIEWS} 播"
            elif row[p["metric"]] is None:
                row["reason"]=f"主指标「{j.PRIMARY[p['metric']]}」未填"
            else:
                row["reason"]=_provenance(p,row,demo,check)
            if not row["reason"]:
                sources[scope].append((p,row))
        if exact:
            latest_rows[k]=sorted(exact,key=lambda r:(bool(r["reason"]),r["traffic"]!="organic",r["traffic"]))
            latest[k]=latest_rows[k][0]

    def common(key):
        platform,account,channel,goal,metric,traffic=key
        return dict(platform=platform,platform_account=account,channel=channel,goal=goal,
                    metric=metric,window=window,traffic=traffic)

    notes,groups,suggestions=[],[],[]
    raw_groups=[]
    for (scope,cid),works in sorted(declared.items()):
        raw_groups.append(dict(**common(scope),**_rate(works,scope[4]),column_id=cid,
                               column=works[0]["column"],evidence=works))
    for scope,work in sorted(sources.items()):
        columns=defaultdict(list)
        for p,row in _coalesce(work):
            columns[p["column_id"]].append(_row(p,row))
            counted.add(p["id"])
        local=[]
        for cid,works in sorted(columns.items()):
            g=_describe(works,common(scope),stamp)
            groups.append(g)
            if g["eligible"]:local.append(g)
        if len(local)<2:
            notes.append(dict(**common(scope),reason="需同口径两个栏目，每栏至少 3 套不同内容。"))
            continue
        suggestion,why=_proposal(posts[0]["project"],common(scope),local,stamp,len(owners)==1,
                                 scope in paused,scope in conflicted_scopes)
        if suggestion:suggestions.append(suggestion)
        else:notes.append(dict(**common(scope),reason=why))
    seen={x["post_id"] for x in excluded}
    for p in posts:
        k=p["id"]
        if k in counted or k in seen:continue
        rows=latest_rows.get(k) or by_post[k]
        reasons=list(dict.fromkeys(x["reason"] for x in rows if x["reason"]))
        excluded.append(dict(post_id=k,title=p["title"],reason="。".join(reasons) or "仅作记录"))
    return dict(posts=posts,observations=history,window=window,demo=demo,since=start.isoformat(),
                until=end.isoformat(),min_views=j.MIN_VIEWS,min_works=j.MIN_WORKS,labels=j.FIELDS,
                traffic=j.TRAFFIC,basis=j.BASIS,latest=latest,latest_rows=latest_rows,
                raw_groups=raw_groups,groups=groups,suggestions=suggestions,excluded=excluded,notices=notes)

