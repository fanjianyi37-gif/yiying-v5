"""Manual, CSV or reviewed screenshot metrics. No platform credentials or calls."""
from __future__ import annotations
import csv,io,math,re,statistics
from datetime import date, timedelta
from .core import uid,save,many,one,number,txt,day,pick,MODES,Problem,conn,now
from . import core
LABELS={"date":"发布日期","title":"作品标题","views":"播放量","finish":"完播率","bounce":"2秒跳出率","hold":"5秒留存率","avg":"平均播放秒数","leads":"有效咨询","visits":"到店数","clicks":"商品点击","orders":"订单数","topic":"内容角度","source_id":"作品编号"}
PERCENT={"finish","bounce","hold"}
COUNTS={"views","leads","visits","clicks","orders"}
def num(value,k):
    if value is None or value=="":return None
    s=str(value).strip()
    if not s:return None
    if k in PERCENT:s=re.sub("[%％]$","",s).strip()
    if k=="avg":s=re.sub("秒$","",s).strip()
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?",s):
        raise Problem("请核对"+LABELS[k]+"的数值和单位。")
    s=s.replace(",","")
    return number(s,0,100 if k in PERCENT else (86400 if k=="avg" else 10**12),LABELS[k],k in COUNTS)
def validate(raw,project,mode,source):
    if not isinstance(raw,dict):raise Problem("数据格式错误。")
    unknown=set(raw)-set(LABELS)-{"project","mode","source","related","replace_id"}
    if unknown:
        raise Problem("单品复盘无法区分这些字段："+ "、".join(sorted(unknown))[:140]+"。跨账号、平台或时窗请使用账号复盘。")
    if raw.get("project",project)!=project or raw.get("mode",mode)!=mode:
        raise Problem("数据不属于当前商品与渠道。")
    out=dict(project=project,mode=pick(mode,MODES,"渠道"),source=source)
    out["date"]=day((raw.get("date") or date.today().isoformat()))
    if out["date"]>date.today().isoformat():raise Problem("不能给未来的作品录入历史成效。")
    for k,n in {"title":100,"topic":70,"source_id":100}.items():out[k]=txt(raw.get(k,""),n)
    if not out["title"]:raise Problem("请填写作品标题。")
    for k in [*COUNTS,*PERCENT,"avg"]:out[k]=num(raw.get(k),k)
    if out["views"] is None:raise Problem("请填写播放量，其他未知项可以留空。")
    keyed=("leads","visits") if mode=="store" else ("clicks","orders")
    other=("clicks","orders") if mode=="store" else ("leads","visits")
    if source=="CSV" and all(out[k] is None for k in keyed) and any(out[k] is not None for k in other):
        raise Problem("本行只有另一渠道的经营指标，请确认已切到"+("服饰电商" if mode=="store" else "实体门店")+"。")
    if not out["views"] and any(out[k] for k in (*PERCENT,*COUNTS,"avg")):raise Problem("播放量为零，请核对其他指标。")
    out["source_id"]=out["source_id"] or ""
    return out
def ident(r):
    return r["source_id"] or (r["date"] or date.today().isoformat(),r["title"])
def batch_guard(rows):
    seen=set();titles={}
    for i,r in enumerate(rows):
        key=ident(r);title=(r["date"] or date.today().isoformat(),r["title"])
        if key in seen:raise Problem(f"第 {i+1} 条与本批其他记录重复，请先合并同一作品再导入。")
        if title in titles and (not r["source_id"] or not titles[title]):
            raise Problem(f"第 {i+1} 条同日同标题数据混用了空编号与作品编号，请统一。")
        seen.add(key);titles[title]=r["source_id"]
def csv_template():
    f=io.StringIO()
    csv.writer(f).writerow(LABELS.values())
    return "\ufeff"+f.getvalue()
def parse_csv(data,project,mode):
    try:s=data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:s=data.decode("gb18030")
        except UnicodeDecodeError:raise Problem("请将文件另存为 UTF-8 编码的 CSV。")
    rows=csv.DictReader(io.StringIO(s))
    cols={v:k for k,v in LABELS.items()}
    cols.update({"视频标题":"title","标题":"title","播放次数":"views","播放":"views","平均播放时长":"avg","2s跳出率":"bounce","5s留存率":"hold","私信咨询":"leads","咨询数":"leads","商品点击量":"clicks","日期":"date"})
    def key(k):
        name=re.sub(r"[\s()%（）％]","",str(k))
        return cols.get(name,name)
    if not rows.fieldnames or not {"views","title"}.issubset({key(x) for x in rows.fieldnames}):raise Problem("CSV 至少要有「作品标题」和「播放量」两列，建议下载模板。")
    normalized=[key(n) for n in rows.fieldnames]
    if any(x not in LABELS for x in normalized):
        raise Problem("单品 CSV 存在未支持或含义不明确的列："+ "、".join(x or "空列名" for x in normalized if x not in LABELS)[:140]+"。请使用单品模板，或改用账号复盘。")
    if len(normalized)!=len(set(normalized)):raise Problem("CSV 含重复或含义相同的列名，请只保留一列。")
    out=[]
    try:
        for j,raw in enumerate(rows):
            if j>=500:raise Problem("一次最多导入 500 条记录。")
            if None in raw:raise Problem("出现多余列。含逗号的标题请放在双引号内。")
            try:
                clean={key(k):v for k,v in raw.items()}
                row=validate(clean,project,mode,"CSV")
                if not clean.get("date"):row["date"]=""
                out.append(row)
            except Problem as ex:raise Problem(f"第 {j+2} 行，{ex}")
    except csv.Error:raise Problem("CSV 格式异常，检查分隔符和列。")
    if not out:raise Problem("CSV 没有数据行。")
    batch_guard(out)
    return out
def store_all(rows,project,mode,source):
    if not isinstance(rows,list) or not 1<=len(rows)<=500:raise Problem("请至少录入一项，最多 500 条。")
    if not all(isinstance(x,dict) for x in rows):raise Problem("数据格式错误。")
    validated=[validate(raw,project,mode,source) for raw in rows]
    created=0
    with conn(True) as c:
        if one("project",project,c).get("entity")=="account":
            raise Problem("请在内容账号使用分窗复盘。")
        known={ident(r):r for r in many("metric",project,c) if r["mode"]==mode}
        renders=[v for v in many("render",project,c) if v["mode"]==mode]
        for raw,r in zip(rows,validated):
            _bind_legacy(raw,r,known,renders,c)
        batch_guard(validated)
        for raw,r in zip(rows,validated):
            k=ident(r)
            if raw.get("replace_id"):
                prev=one("metric",raw.get("replace_id"),c)
                if prev["mode"]!=mode or prev["project"]!=project:raise Problem("只能修改当前商品与渠道内的数据。")
                if k in known and known[k]["id"]!=prev["id"]:raise Problem("新编号与已有记录冲突。")
                if ident(prev)!=k:
                    known.pop(ident(prev),None);known[k]=prev
            if k not in known:
                collisions=[x for x in known.values() if (x["date"],x["title"])==(r["date"],r["title"]) and
                   (not x.get("source_id") or not r["source_id"])]
                if collisions:raise Problem("同日同标题的作品已存在，编号不一致。请在原记录点编辑补上编号再导入。")
            if k not in known:
                r["id"]=uid();created+=1
            else:
                prev=known[k]
                if prev.get("related") and r.get("related") != prev["related"]:
                    raise Problem("该编号已关联另一支成片，不能覆盖。")
                if not raw.get("date"):r["date"]=prev["date"]
                missing={col for col in COUNTS|PERCENT|{"avg"} if r[col] is None}
                for col in [*COUNTS,*PERCENT,"avg","topic"]:
                    if r[col] in (None,""):r[col]=prev[col]
                r.update(id=prev["id"],created=prev["created"])
                r["stale_fields"]=[col for col in sorted(COUNTS|PERCENT|{"avg"}) if prev[col] is not None
                  and col in missing and (prev["views"]!=r["views"] or col in prev.get("stale_fields",[]))]
                r["partial_update"]=bool(r["stale_fields"])
                if not r["views"] and any(r[col] for col in (*COUNTS,*PERCENT,"avg")):raise Problem("播放量为零，与先前记录矛盾，请核对。")
            known[k]=save("metric",r,c)
    return dict(created=created,updated=len(rows)-created)
def insight(rows,mode):
    """Compare recent works with the preceding window. Missing is different from zero."""
    datestr=date.today()
    data=[r for r in rows if r["mode"]==mode and not r.get("withdrawn")]
    def period(lo,hi):return [r for r in data if lo<=(datestr-date.fromisoformat(r["date"])).days<hi]
    current=period(0,7);prior=period(7,14)
    target,second=("leads","visits") if mode=="store" else ("clicks","orders")
    def compute(rs):
        views=sum(x["views"] for x in rs)
        d={"count":len(rs),"views":views}
        for f in [target,second]:
            group=[r for r in rs if r[f] is not None and r["views"] and f not in r.get("stale_fields",[])]
            den=sum(r["views"] for r in group)
            d[f]=sum(r[f] for r in group) if den else None
            d[f+"_rate"]=round(d[f]*1000/den,2) if den else None
            d[f+"_n"]=len(group)
        for f in ("bounce","finish","hold","avg"):
            values=[r[f] for r in rs if r[f] is not None and r["views"] and f not in r.get("stale_fields",[])]
            d[f]=round(statistics.median(values),2) if values else None
            d[f+"_n"]=len(values)
        return d
    a,b=compute(current),compute(prior)
    ok=lambda k:a.get(k+"_n",0)>=3 and b.get(k+"_n",0)>=3
    direction="base";topic="";reason="先用不同角度收集首周样本。看留存，也记录"+LABELS[target]+"和"+LABELS[second]+"。"
    if a["count"]:
        reason="目前样本有限，暂不调整排序。请给每条作品填同一统计窗口的数据，两周各至少 3 条可比记录。"
    if ok("bounce") and a["bounce"]-b["bounce"]>=5:
        direction="hook";reason=f"近 7 天的 2 秒跳出率中位数从 {b['bounce']}% 升到 {a['bounce']}%。下一轮先试上身动作开场，保留其他条件。"
    elif ok("hold") and b["hold"]-a["hold"]>=5:
        direction="detail";reason=f"近 7 天的 5 秒留存中位数从 {b['hold']}% 降至 {a['hold']}%。下一轮把关键细节移到前两镜。"
    elif ok(target) and a[target+"_rate"]<b[target+"_rate"]*.85:
        direction="action";reason=f"每千次播放的{LABELS[target]}从 {b[target+'_rate']} 降至 {a[target+'_rate']}。下一轮用具体试穿问题或选码动作收尾。"
    elif ok("finish") and b["finish"]-a["finish"]>=5:
        direction="short";reason=f"完播率中位数从 {b['finish']}% 降至 {a['finish']}%。下一轮缩短开头，超过三镜时再减少一个解释镜头。"
    elif a["count"]>=3:
        reason="暂未观察到应调整开头、时长或行动提示的稳定变化。保持两种不同选题，再积累可比数据。"
    if direction=="base" and a[target+"_n"]>=6:
        groups={r["topic"]:[t for t in current if t.get("topic")==r["topic"] and t[target] is not None and t["views"]>=100 and target not in t.get("stale_fields",[])] for r in current if r.get("topic")}
        groups={k:compute(g)[target+"_rate"] for k,g in groups.items() if len(g)>=3}
        if len(groups)>1 and max(groups.values())>min(groups.values()):
            topic=max(groups,key=groups.get)
            reason=f"同款同渠道里，“{topic}”的每千播放{LABELS[target]}较高（{groups[topic]}）。下周优先复测这个角度，保留对照。"
            direction="topic"
    if direction=="topic":
        from .planning import ANGLES
        if topic not in [t[0] for t in ANGLES[mode]]:
            direction="base"
            reason=f"自定义角度「{topic}」每千播放的{LABELS[target]}较高。请手动复测，七天模板保持原顺序。"
    if ok(second) and a[second+"_rate"]<b[second+"_rate"]*.85:
        prev,cur=b[second+"_rate"],a[second+"_rate"]
        tip="核对预约时段、店址说明、现货和到店统计" if mode=="store" else "核对商品页尺码、价格、库存和订单归因"
        reason=f"每千播放{LABELS[second]}从 {prev} 降到 {cur}。先{tip}，不要直接归因于视频。"+reason
    return {"current":a,"previous":b,"primary":target,"secondary":second,"direction":direction,"topic":topic,"reason":reason,
            "caution":"以今天为界对比两个 7 天。百分比取作品中位数，转化按有记录的播放量计算。单次观察不能证明因果。"}



def _bind_legacy(raw, row, known, renders, db):
    """Only bind an explicitly selected movie or its unique local/platform alias."""
    linked = raw.get("related")
    previous = None
    if raw.get("replace_id"):
        previous = one("metric",raw["replace_id"],db)
        if previous.get("related"):
            if linked and linked != previous["related"]:
                raise Problem("不能把原记录改绑到另一支成片。")
            linked = previous["related"]
    number = row["source_id"]
    matches = [r for r in renders if (linked and r["id"]==linked) or
               (number and number in (r["id"],r.get("platform_id")))]
    if len(matches)>1 or linked and (not matches or matches[0]["id"]!=linked):
        raise Problem("成片归属不明确，请核对当前商品、渠道和编号。")
    if not matches:
        if any(v.get("related") and v["source_id"]!=number and v["title"]==row["title"]
               and (not raw.get("date") or v["date"]==row["date"]) for v in known.values()):
            raise Problem("同名成片已有数据。请在成片详情补号或明确选择另一版，避免重复统计。",409)
        return
    movie = matches[0]
    canonical = movie.get("platform_id") or movie["id"]
    if movie["status"]!="published":
        raise Problem("请先在成片详情手动登记发布，再关联数据。")
    if number and number not in (canonical,movie["id"]):
        raise Problem("请先在成片详情补上作品号，再录入该版本的数据。")
    old = known.get(canonical)
    if old and old.get("related")!=movie["id"]:
        raise Problem("已有同号的未关联记录，核对后再录入，避免错误合并。",409)
    row.update(related=movie["id"],source_id=canonical,withdrawn=False)


def mark_legacy(rid,raw):
    """Single-product local marks preserve the render key through undo and late numbering."""
    from . import accounts,delivery
    if set(raw)-{"status","platform_id","version"}:
        raise Problem("单品不支持多账号或多平台登记，请改用账号复盘。")
    state = pick(raw.get("status"),("ready","published"),"发布状态")
    requested = txt(raw.get("platform_id",""),100)
    with conn(True) as db:
        r=one("render",rid,db)
        p=one("project",r["project"],db)
        if p.get("entity")=="account" or r["plan"].get("account"):
            raise Problem("账号版请使用投稿记录。")
        if "version" in raw and raw["version"]!=r.get("mark_version",0):
            raise Problem("发布记录已更新，请刷新后核对。",409)
        old = r.get("platform_id") or ""
        if state=="published":
            if p.get("sample"):
                raise Problem("示例不能作为真实发布，请新建自己的商品。")
            from .release import verify_for_post
            verify_for_post(r,db)
            file=core.OUTPUT/rid/"成片.mp4"
            if file.is_symlink() or not file.is_file() or not file.stat().st_size:
                raise Problem("成片文件已移走，不能标记发布。")
            accounts.verify_render(r,"movie")
            if old and requested and old!=requested:
                raise Problem("已有平台作品号，不能改成另一条。",409)
            external = requested or old
            if external and (external==rid or any(v["id"]!=rid and v["mode"]==r["mode"]
                    and external in (v["id"],v.get("platform_id")) for v in many("render",r["project"],db))):
                raise Problem("此作品号与其他成片或本地编号冲突。",409)
            r["platform_id"] = external
            r["published_at"] = r.get("published_at") or r.get("first_marked") or now()
            r["first_marked"] = r["published_at"]
        else:
            if requested:
                raise Problem("撤销标记时不能更改作品号。")
            r["published_at"] = None
        aliases = {v for v in [rid,old,r.get("platform_id")] if v}
        rows = [v for v in many("metric",r["project"],db) if v["mode"]==r["mode"]]
        for record in rows:
            if record.get("related")==rid:
                record["source_id"]=r.get("platform_id") or rid
                record["withdrawn"]=state!="published"
                save("metric",record,db)
            elif state=="published" and record["source_id"] in aliases:
                raise Problem("原有同编号的其他记录，不能自动关联。请先核对编号。",409)
        r.update(status=state,mark_version=r.get("mark_version",0)+1)
        return save("render",r,db)

