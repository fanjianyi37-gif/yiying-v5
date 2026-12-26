"""Local account journal. No automated publishing, analytics, or platform credentials.

A post identifies an approved render. Each observation is immutable data for a
particular declared interval. Corrections and supporting receipts have their
own explicit actions. The operator, not this module, reads platform reports.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import base64, csv, hashlib, io, json, math, re, unicodedata
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import Response
from . import core, metrics
from .core import Problem, conn, many, one, pick, save, txt, uid

router = APIRouter(prefix="/api/journal")
TZ = timezone(timedelta(hours=8))
DAYS, MIN_VIEWS, MIN_WORKS = 28, 100, 3
PRIMARY = {"follows":"新增关注", "saves":"收藏", "leads":"有效咨询", "visits":"到店数",
           "clicks":"商品点击", "orders":"订单数"}
SECONDARY = {"follows":"saves","saves":"follows","leads":"visits","visits":"leads",
             "clicks":"orders","orders":"clicks"}
FIELDS = {"views":"播放量", **PRIMARY, "avg":"平均播放秒数","finish":"完播率",
          "bounce":"2秒跳出率", "hold":"5秒留存率"}
HEADERS = {"post_id":"本地投稿号","platform":"平台","platform_account":"平台账号",
           "external_id":"平台作品号","window":"累计窗口","as_of":"统计截至时间",
           "basis":"统计口径","traffic":"流量来源",**FIELDS}
BASIS = {"report":"平台分窗报告", "counter":"当时累计", "unknown":"口径不明"}
TRAFFIC = {"organic":"自然", "paid":"付费", "unknown":"来源不明"}
META = ("entry_id","revision","topic","column_id","column","goal","metric","channel")


def _now():
    return datetime.now(TZ).replace(microsecond=0)


def _scope(pid, db):
    account = one("project", pid, db)
    if account.get("entity") != "account":
        raise Problem("请在内容账号中登记投稿。单品请使用原有复盘入口。")
    return bool(account.get("demo") or account.get("sample"))


def _text(raw, label, size=90, optional=False):
    value = txt(raw, size)
    if (not optional and not value) or (raw is not None and value != raw.strip()) or any(c in value for c in '\r\n\t'):
        raise Problem("请核对"+label+"，不能包含换行或不可见字符。")
    return value


def _keys(data, allowed):
    if not isinstance(data, dict):
        raise Problem("请按模板填写。")
    unknown = sorted(set(data)-set(allowed))
    if unknown:
        raise Problem("无法识别的字段："+"、".join(unknown)[:160]+"。请使用当前账号的模板。")


def _time(value, label):
    try:
        if not isinstance(value,str) or len(value)>48:
            raise ValueError
        # datetime silently truncates beyond six decimals. Do not let subsecond
        # observations or unusual offset syntax pass an exact window check.
        cleaned=value.strip()
        if not re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.0{1,6})?)?(?:Z|[+-]\d\d:?[0-5]\d)",cleaned):
            raise ValueError
        d = datetime.fromisoformat(cleaned.replace("Z","+00:00"))
        if d.tzinfo is not None and d.year >= 1970 and not d.microsecond:
            return d.astimezone(TZ)
    except (ValueError, OverflowError):
        pass
    raise Problem(label+"须精确到秒并带时区，例如 2026-12-18T18:30:00+08:00。")


def _window(raw):
    s = str(raw).lower().strip().removesuffix('小时').removesuffix('h')
    if s not in ("24","72"):
        raise Problem("请选择发布后 24 或 72 小时累计数据。")
    return int(s)


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",",":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _render(pid, rid, db):
    from . import accounts, delivery
    render = one("render",rid,db)
    plan = render["plan"]
    a = plan.get("account")
    if render["project"] != pid or plan.get("project") != pid or not isinstance(a,dict):
        raise Problem("只能选择当前内容账号下的成片。")
    if any(k not in a or a[k] in ("",None) for k in META):
        raise Problem("这支成片没有完整的栏目和目的记录，请从原卡重新确认。")
    pick(a["goal"],("life","learn","convert"),"目的")
    pick(a["metric"],PRIMARY,"主指标")
    pick(a["channel"],core.MODES,"渠道")
    delivery.validate(plan,db)
    file = core.OUTPUT/rid/"成片.mp4"
    if file.is_symlink() or not file.is_file() or not file.stat().st_size:
        raise Problem("本地成片文件已移走，不能登记或恢复。")
    if not render.get("file_hashes",{}).get("movie"):
        raise Problem("成片缺少核准的文件摘要，请从原卡重新制作。",409)
    accounts.verify_render(render,"movie")
    return render


def _released(render,db,demo):
    # Missing or invalid release receipts can never supply real results.
    from . import release
    value = release.verify_for_post(render,db)
    if not isinstance(value,str) or not value:
        raise Problem("请先在成片与任务中完成这版作品的交接复核。",409)
    return value


def _catalog(pid, ids, db):
    goods=[]
    for key in ids:
        item=one("product",key,db)
        if item["project"]!=pid:
            raise Problem("请核对本次展示的款色。",409)
        goods.append({k:item[k] for k in ("id","sku","name","color","version")})
    return goods


def _clean(s):
    return re.sub(r"[\W_]","",unicodedata.normalize("NFKC",s).casefold())


def _creative(render,db):
    """Deliberately ignore captions, post title, music, captions style and export size.

    Two keys let us collapse the same excerpt with rewritten facts and the
    same fact set with lightly trimmed excerpts. Missing evidence is unknown.
    """
    pid=render["project"]
    proofs=render["plan"]["account"].get("proofs",[])
    if not proofs:
        return {}
    shots=[]
    for key in proofs:
        row=one("proof",key,db)
        if row["project"]!=pid or not row.get("sha") or not _clean(row.get("fact","")):
            return {}
        shots.append((row["sha"],row.get("start"),row.get("end"),_clean(row["fact"])))
    result=dict(subjects=_digest(sorted((x[0],x[3]) for x in shots)))
    idea=render["plan"]["account"].get("idea")
    if idea:
        result["idea"]=idea if isinstance(idea,str) else _digest(idea)
    else:
        result["segments"]=_digest(sorted([x[:3] for x in shots],key=str))
    return result


def _external_owner(posts, platform, account, external):
    if not external:
        return None
    return next((p for p in posts if (p["platform"],p["platform_account"],p["external_id"]) ==
                 (platform,account,external)),None)


@router.post("/{pid}/posts")
def new_post(pid:str, raw:dict):
    _keys(raw,{"render_id","platform","platform_account","external_id","published_at","repeat","main_product","seal"})
    rid = core.safeid(raw.get("render_id",""))
    platform = _text(raw.get("platform"),"平台",32)
    account = _text(raw.get("platform_account"),"平台账号")
    external = _text(raw.get("external_id"),"平台作品号",100,True)
    published = _time(raw.get("published_at"),"发布时刻")
    if published > _now():
        raise Problem("请填写实际发布时刻，未来排期不能记为已发。")
    with conn(True) as db:
        demo = _scope(pid,db)
        render = _render(pid,rid,db)
        release_version = _released(render,db,demo)
        if (not demo or raw.get("seal")) and raw.get("seal")!=release_version:
            raise Problem("这版成片的交接凭据已变化，请刷新后重新选择。",409)
        if not demo:
            receipt=one("handoff",rid,db,False)
            if receipt and datetime.fromisoformat(receipt["reviewed"]).astimezone(TZ)>published:
                raise Problem("发布时间早于这版作品的交接核准。请核对是否选错了版本或时区。")
        a = render["plan"]["account"]
        products=_catalog(pid,a.get("products",[]),db)
        main=raw.get("main_product") or a.get("main_product") or (products[0]["id"] if len(products)==1 else "")
        if not isinstance(main,str) or products and main not in [x["id"] for x in products] or main and not products:
            raise Problem("请明确这次展示的主推款。搭配款不会计作主推商品。")
        if a.get("main_product") and a["main_product"]!=main:
            raise Problem("主推款与已核成片的角色不符。",409)
        posts = many("journal_post",pid,db)
        same = [p for p in posts if (p["platform"],p["platform_account"],p["render_id"]) ==
                (platform,account,rid)]
        for p in same:
            if p["published_at"] == published.isoformat():
                if (p["active"] and p["external_id"] == external and p.get("main_product","")==main
                        and p.get("release_version")==release_version):
                    return p
                raise Problem("此时刻已有同片记录。请在原记录补号或恢复，避免重复。",409)
        if _external_owner(posts,platform,account,external):
            raise Problem("该平台账号的作品号已登记。请核对原记录，不能转给另一版。",409)
        if same and raw.get("repeat") is not True:
            raise Problem("这支成片已有记录。补号或恢复请使用原记录；确为另一次投稿才勾选另发。",409)
        a = render["plan"]["account"]
        duration = render.get("duration")
        if not isinstance(duration,(int,float)) or not math.isfinite(duration) or duration <= 0:
            duration = None
        entry = dict(id=uid(),project=pid,demo=demo,render_id=rid,title=render["title"],
                     platform=platform,platform_account=account,external_id=external,
                     duration=duration,movie_sha=render["file_hashes"]["movie"],
                     release_version=release_version,products=products,main_product=main,
                     no_pitch=a.get("no_pitch",a["goal"]!="convert"),creative=_creative(render,db),
                     raw_published_at=raw["published_at"],
                     published_at=published.isoformat(),active=True,version=1,
                     events=[dict(op="register",at=_now().isoformat(),external_id=external)],
                     **{key:a[key] for key in META})
        return save("journal_post",entry,db)


@router.post("/{pid}/posts/{post_id}")
def change_post(pid:str,post_id:str,raw:dict):
    _keys(raw,{"op","version","external_id"})
    action = pick(raw.get("op"),("withdraw","restore","bind"),"操作")
    with conn(True) as db:
        demo = _scope(pid,db)
        post = one("journal_post",post_id,db)
        if post["project"] != pid or post["demo"] != demo:
            raise Problem("该记录不属于当前账号。")
        if type(raw.get("version")) is not int or raw["version"] != post["version"]:
            raise Problem("记录已变化，请先刷新复盘。",409)
        if action == "withdraw":
            if raw.get("external_id"):
                raise Problem("撤销不能同时更改作品号。")
            if not post["active"]:
                return post
            post["active"] = False
        else:
            if action == "bind" and not post["active"]:
                raise Problem("请先恢复本地记录。")
            if action == "restore" and post["active"]:
                raise Problem("此记录尚未撤销。")
            film=_render(pid,post["render_id"],db)
            if _released(film,db,demo)!=post.get("release_version"):
                raise Problem("该投稿与当前交接版本不符，仅保留历史。",409)
            external = _text(raw.get("external_id"),"平台作品号",100,action=="restore")
            if external and post["external_id"] and post["external_id"] != external:
                raise Problem("原记录已有作品号，不能把它换成另一条作品。",409)
            if external:
                owner = _external_owner(many("journal_post",pid,db),post["platform"],
                                        post["platform_account"],external)
                if owner and owner["id"] != post_id:
                    raise Problem("作品号已属于其他投稿，请核对平台账号与成片版本。",409)
                post["external_id"] = external
            post["active"] = True
        post["events"].append(dict(op=action,at=_now().isoformat(),external_id=post["external_id"]))
        post["version"] += 1
        return save("journal_post",post,db)


def _parse_csv(data):
    if len(data)>2_000_000:
        raise Problem("请将 CSV 拆成每份 2 MB 以内。")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("gb18030")
        except UnicodeDecodeError:
            raise Problem("请另存为 UTF-8 CSV。")
    names = {label:key for key,label in HEADERS.items()}
    names.update({k:k for k in HEADERS})
    names.update({"统计窗口":"window","作品编号":"external_id","账号":"platform_account",
                  "内容账号ID":"project","project":"project","统计截至":"as_of",
                  "关注":"follows","收藏数":"saves","平均播放时长":"avg"})
    try:
        rd = csv.reader(io.StringIO(text,newline=""),strict=True)
        keys = []
        for name in next(rd,[]):
            k = names.get(name.strip())
            if not k:
                raise Problem("模板不支持此列："+(name[:60] or "空列名")+"。请核对。")
            if k in keys:
                raise Problem("表头重复或同义，请只留一列。")
            keys.append(k)
        if not {"window","as_of","views"} <= set(keys) or (
                "post_id" not in keys and not {"platform","platform_account","external_id"} <= set(keys)):
            raise Problem("缺少投稿标识、累计窗口、统计截至时间或播放量。")
        rows = []
        for line,cells in enumerate(rd,2):
            if not cells:
                continue
            if len(cells) != len(keys):
                raise Problem(f"第 {line} 行列数不匹配。")
            if len(rows)>=500:
                raise Problem("每次最多导入 500 行。")
            rows.append(dict(zip(keys,cells)))
        return rows
    except csv.Error:
        raise Problem("表格无法解析，请检查引号和分隔符。")


@router.get("/{pid}/template.csv")
def template(pid:str):
    with conn() as db:
        _scope(pid,db)
    out = io.StringIO()
    csv.writer(out).writerow(HEADERS.values())
    return Response('\ufeff'+out.getvalue(),media_type="text/csv",
                    headers={"Content-Disposition":"attachment; filename=observations.csv"})


def _value(raw,key):
    if key not in ("saves","follows"):
        return metrics.num(raw,key)
    if raw is None or isinstance(raw,str) and not raw.strip():
        return None
    value = str(raw).strip()
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.0+)?",value):
        raise Problem("请检查"+FIELDS[key]+"，应为非负整数。")
    return core.number(value.replace(",",""),0,10**12,FIELDS[key],True)


def _observation(raw,posts,demo,stamp):
    _keys(raw, set(HEADERS)|{"project"})
    identity = _text(raw.get("post_id"),"本地投稿号",45,True)
    if identity:
        post = posts.get(identity)
    else:
        post = _external_owner(posts.values(),_text(raw.get("platform"),"平台",32),
                              _text(raw.get("platform_account"),"平台账号"),
                              _text(raw.get("external_id"),"平台作品号",100))
    if not post or post["demo"] != demo:
        raise Problem("未找到本账号的投稿。请先登记本地记录，再填写投稿号。")
    if not post["active"]:
        raise Problem("此投稿已撤销，请先确认是否恢复。")
    for k in ("project","platform","platform_account","external_id"):
        if raw.get(k) not in (None,"") and _text(raw[k],k,100) != post[k]:
            raise Problem("投稿号与所填账号、平台或作品号不符。")
    window = _window(raw.get("window"))
    as_of = _time(raw.get("as_of"),"统计截至时间")
    if as_of > stamp or as_of < _time(post["published_at"],"发布时间"):
        raise Problem("统计截至时间须介于发布时刻与当前时刻之间。")
    values = {k:_value(raw.get(k),k) for k in FIELDS}
    if values["views"] is None:
        raise Problem("请填写播放量，未知指标可留空。")
    if not values["views"] and any(values.values()):
        raise Problem("零播放与其他指标不符。")
    def option(name,labels):
        text=_text(raw.get(name),HEADERS[name],22,True) or "unknown"
        return pick({v:k for k,v in labels.items()}.get(text,text),labels,HEADERS[name])
    return dict(project=post["project"],demo=demo,post_id=post["id"],window=window,
                as_of=as_of.isoformat(),raw_as_of=raw["as_of"],basis=option("basis",BASIS),
                traffic=option("traffic",TRAFFIC),**values)


def _key(row):
    return (row["post_id"],row["window"],row["as_of"],
            row.get("basis","unknown"),row.get("traffic","unknown"))


def _same(a,b):
    return all(a[k]==b[k] for k in FIELDS)


def _state(row):
    return row.get("status","active")


def _enter(pid,rows,source,preview=False,expected=None):
    """A batch either commits as previewed or changes nothing, including pending edits."""
    if not isinstance(rows,list) or not 1<=len(rows)<=500:
        raise Problem("一次请提交 1–500 行。")
    with conn(not preview) as db:
        if preview:
            db.execute("BEGIN")
        demo = _scope(pid,db)
        posts = {r["id"]:r for r in many("journal_post",pid,db)}
        known=defaultdict(list)
        for item in many("journal_obs",pid,db):
            known[_key(item)].append(item)
        stamp = _now()
        prepared, seen, details = [], {}, []
        for index, raw in enumerate(rows,1):
            try:
                row = _observation(raw,posts,demo,stamp)
                key = _key(row)
                active=next((x for x in known[key] if _state(x)=="active"),None)
                pending=next((x for x in known[key] if _state(x)=="pending"),None)
                if key in seen and not _same(row,seen[key]):
                    raise Problem("同批次中有两组数值指向同一次取数。请先保留一组。",409)
                # Re-importing an old CSV cannot resurrect a rejected edit or
                # reverse a correction. A deliberate manual correction can
                # re-state an old value, still subject to separate approval.
                duplicate=key in seen or any(_same(row,y) and
                    (source=="CSV" or _state(y) in ("active","pending")) for y in known[key])
                if not duplicate and pending:
                    raise Problem("这一时段已有待核更正。先从投稿记录确认或放弃，再补录。",409)
                seen[key]=row
                row.update(status="pending" if active and not duplicate else "active",version=1)
                if active:
                    row["prior"]=active["id"]
                if not duplicate:
                    prepared.append(row)
                post = posts[row["post_id"]]
                details.append(dict(**row,duplicate=duplicate,title=post["title"],post_version=post["version"],
                                    previous_version=active and active.get("version",1),
                                    platform=post["platform"],platform_account=post["platform_account"],
                                    external_id=post["external_id"]))
            except Problem as ex:
                raise Problem(f"第 {index} 条数据，{ex} 本批未写入。",ex.code)
        token = _digest(details)
        pending_count=sum(x["status"]=="pending" for x in prepared)
        if preview:
            return dict(rows=details,token=token,demo=demo,created=0,
                        proposed=len(prepared),pending=pending_count)
        if expected is not None and token != expected:
            raise Problem("预览已过期或文件有变化，请重新核对。",409)
        saved=[save("journal_obs",dict(row,id=uid(),source=source,collected_at=stamp.isoformat()),db)
               for row in prepared]
        return dict(created=len(saved),duplicates=len(rows)-len(saved),pending=pending_count,
                    observations=saved,demo=demo)


@router.post("/{pid}/observations")
def observe(pid:str,raw:dict):
    _keys(raw,{"rows"})
    return _enter(pid,raw.get("rows"),"手动")


@router.post("/{pid}/csv")
def upload_csv(pid:str,file:UploadFile=File(...),token:str=Form("")):
    rows = _parse_csv(file.file.read(2_000_001))
    return _enter(pid,rows,"CSV",preview=not token,expected=token or None)


def _observation_owner(pid,oid,db,version=...):
    row=one("journal_obs",oid,db)
    post=one("journal_post",row["post_id"],db)
    if row["project"]!=pid or post["project"]!=pid or row["demo"]!=post["demo"] or post["demo"]!=_scope(pid,db):
        raise Problem("这条观测不属于当前账号。",409)
    if version is not ... and (type(version)!=int or row.get("version",1)!=version):
        raise Problem("记录已变化，先刷新再核对。",409)
    return row,post


@router.post("/{pid}/observations/{oid}/review")
def resolve(pid:str,oid:str,raw:dict):
    """Approving a replacement never transfers the superseded numbers' receipt."""
    _keys(raw,{"version","confirmed","op","post_version"})
    action=pick(raw.get("op"),("accept","reject","forget"),"复核动作")
    if raw.get("confirmed") is not True:
        raise Problem("请单独确认这次复核。")
    with conn(True) as db:
        row,p=_observation_owner(pid,oid,db,raw.get("version",0))
        if type(raw.get("post_version"))!=int or raw["post_version"]!=p["version"]:
            raise Problem("投稿记录有变化。请刷新后核对。",409)
        if action=="forget":
            proof=row.get("receipt")
            if not proof:
                raise Problem("这条记录没有当前凭据。",409)
            core.remove("journal_blob",proof["id"],db)
            row.setdefault("old_receipts",[]).append(row.pop("receipt"))
        else:
            if _state(row)!="pending" or not p["active"]:
                raise Problem("当前没有待确认更正，或投稿已经撤销。",409)
            prior=one("journal_obs",row["prior"],db)
            if _key(prior)!=_key(row) or _state(prior)!="active" or prior["project"]!=pid:
                raise Problem("原始数值已变更，不能覆盖。",409)
            if action=="accept":
                prior.update(status="replaced",replaced_by=oid,version=prior.get("version",1)+1)
                save("journal_obs",prior,db)
            row["status"]="active" if action=="accept" else "rejected"
        row.update(version=row.get("version",1)+1,reviewed_at=_now().isoformat())
        return save("journal_obs",row,db)


def _window_error(post,row):
    due=_time(post["published_at"],"发布时间")+timedelta(hours=row["window"])
    cutoff=_time(row["as_of"],"统计截止")
    if cutoff<due:
        return f"未满 {row['window']} 小时，不计入该窗口"
    if cutoff>due:
        return f"已超过 {row['window']} 小时，不用较晚累计替代"
    if row.get("basis")!="report":
        return "缺少平台明确分窗的报告，累计值只留档"
    return ""


def _binding(row,post):
    return _digest([[post.get(k) for k in ("id","version","external_id","render_id","published_at",
                                          "project","platform","platform_account","release_version")],
                    list(_key(row)),[row[k] for k in FIELDS],row["id"]])


def _read_blob(pid,oid,proof,db):
    item=one("journal_blob",proof["id"],db)
    if item["project"]!=pid or item["observation"]!=oid:
        raise Problem("凭据与数据不匹配。",409)
    try:
        body=base64.b64decode(item["bytes"],validate=True)
    except (ValueError,KeyError,TypeError) as e:
        raise Problem("凭据不可用。请重新核对。",409) from e
    if hashlib.sha256(body).hexdigest()!=proof["sha256"]:
        raise Problem("凭据内容有变化。请重新核对。",409)
    return body


@router.post("/{pid}/observations/{oid}/receipt")
def attach_receipt(pid:str,oid:str,file:UploadFile=File(...),version:int=Form(...),
                   post_version:int=Form(...),confirmed:bool=Form(...),reference:str=Form(...),
                   rechecked:bool=Form(False)):
    """An operator's local check, not platform authentication or automatic OCR."""
    from PIL import Image
    if not confirmed:
        raise Problem("请先比对这支作品和平台报告，确认来源和数字。")
    label=_text(reference,"凭据来源与口径",120)
    data=file.file.read(4*1024*1024+1)
    if not data or len(data)>4*1024*1024:
        raise Problem("选择一张已遮盖敏感信息的 PNG 或 JPEG 截图，最多 4 MB。")
    try:
        with Image.open(io.BytesIO(data),formats=["PNG","JPEG"]) as im:
            if im.width*im.height>16_000_000 or getattr(im,"n_frames",1)!=1:
                raise Problem("请使用单张、至多 1600 万像素的截图。")
            mime="image/png" if im.format=="PNG" else "image/jpeg"
            im.verify()
        with Image.open(io.BytesIO(data),formats=["PNG","JPEG"]) as im:
            im.load()
    except (Image.DecompressionBombError,OSError,ValueError,SyntaxError) as ex:
        raise Problem("请使用可以打开的 PNG 或 JPEG 截图。") from ex
    with conn(True) as db:
        row,p=_observation_owner(pid,oid,db,version)
        if type(post_version)!=int or p["version"]!=post_version or not p["active"] or p["demo"] or not p["external_id"]:
            raise Problem("仅可为已补平台作品号的正式有效记录核对凭据。请先刷新。",409)
        if (_state(row)!="active" or row.get("receipt") or row.get("traffic","unknown")=="unknown"
                or _window_error(p,row)):
            raise Problem("需要当前有效、口径和流量来源明确的准时段报告。已有凭据请先撤下。",409)
        film=_render(pid,p["render_id"],db)
        if not p.get("release_version") or _released(film,db,False)!=p["release_version"]:
            raise Problem("登记的成片与交接版本不符。",409)
        digest=hashlib.sha256(data).hexdigest()
        # A typo can be corrected from the original report. Bind a NEW receipt
        # only after explicit reinspection, within the same revision chain.
        related=[]
        records={x["id"]:x for x in many("journal_obs",pid,db)}
        ancestors=set()
        child=row
        while child.get("prior") in records and child["prior"] not in ancestors:
            previous=records[child["prior"]]
            if (_key(previous)!=_key(row) or _state(previous)!="replaced"
                    or previous.get("replaced_by")!=child["id"]):break
            ancestors.add(previous["id"])
            child=previous
        for previous in records.values():
            if previous["id"]==oid:continue
            for prior in [previous.get("receipt",{}),*previous.get("old_receipts",[])]:
                if prior.get("sha256")!=digest:continue
                if (previous["id"] not in ancestors or prior.get("binding")!=_binding(previous,p)):
                    raise Problem("该图已用于其他记录。请按作品、版本、流量来源和时段分别保留报告。",409)
                related.append(previous["id"])
        if related and rechecked is not True:
            raise Problem("更正后的数字需要重新核对。若原图正确而手填有误，请逐项比对后单独勾选原图复核。",409)
        proof=dict(id=uid(),sha256=digest,bytes=len(data),mime=mime,
                   reference=label,binding=_binding(row,p),at=_now().isoformat())
        if related:proof["rechecked_from"]=sorted(set(related))
        save("journal_blob",dict(id=proof["id"],project=pid,observation=oid,
                                bytes=base64.b64encode(data).decode("ascii")),db)
        row.update(receipt=proof,version=version+1)
        save("journal_obs",row,db)
        return proof


@router.get("/{pid}/observations/{oid}/receipt")
def show_receipt(pid:str,oid:str):
    with conn() as db:
        db.execute("BEGIN")
        row,p=_observation_owner(pid,oid,db)
        proof=row.get("receipt")
        if not proof:
            raise Problem("未附凭据或已撤下。",404)
        return Response(_read_blob(pid,oid,proof,db),media_type=proof["mime"])


def _detail(post, observation):
    duration, avg = post.get("duration"), observation["avg"]
    ratio = round(avg*100/duration,2) if duration and avg is not None else None
    row=dict(dict(status="active",version=1,basis="unknown",traffic="unknown"),**observation)
    reason=_window_error(post,row)
    age=(_time(row["as_of"],"截至时间")-_time(post["published_at"],"发布时间")).total_seconds()
    return dict(row,watch_pct=ratio,mature=not reason,window_note=reason,hours=round(age/3600,4))



def _review(pid,window,db):
    from .journal_compare import summarize
    demo=_scope(pid,db)
    posts=[p for p in many("journal_post",pid,db) if p["demo"]==demo]
    checked={}
    def current(post,row):
        rid=post["render_id"]
        if rid not in checked:
            try:
                render=_render(pid,rid,db)
                checked[rid]=(render,_released(render,db,demo),_creative(render,db))
            except (Problem,OSError,KeyError):
                checked[rid]=None
        if not checked[rid]:
            return "成片、交接版本、授权或事实已变化，仅保留历史"
        render,version,creative=checked[rid]
        ac=render["plan"]["account"]
        if (post.get("movie_sha")!=render["file_hashes"]["movie"]
            or post.get("release_version")!=version or post.get("creative")!=creative
            or any(post[k]!=ac[k] for k in META)):
            return "成片版本与原登记不符，仅保留历史"
        try:
            _read_blob(pid,row["id"],row["receipt"],db)
        except Problem:
            return "凭据已丢失或发生变化，需重新核对"
        return ""
    return summarize(posts,many("journal_obs",pid,db),_window(window),_now(),demo,current)


@router.get("/{pid}")
def review(pid:str,window:int=24):
    from . import journal_actions
    with conn() as db:
        db.execute("BEGIN")
        report=_review(pid,window,db)
        reports=[report]
        for w in {x["suggestion"]["window"] for x in many("journal_change",pid,db)
                  if x["state"]=="applied" and x["suggestion"]["window"]!=window}:
            reports.append(_review(pid,w,db))
        report["changes"]=journal_actions.changes(pid,reports,db)
        return report


def suggestion(pid,snapshot,db):
    """Recompute inside the caller's transaction. No authorization fields come from the client."""
    if not isinstance(snapshot,dict) or snapshot.get("project",pid)!=pid:
        raise Problem("建议不属于当前账号。",409)
    fresh=_review(pid,snapshot.get("window"),db)
    for candidate in fresh["suggestions"]:
        if candidate["fingerprint"]==snapshot.get("fingerprint"):
            if any(k not in candidate or candidate[k]!=v for k,v in snapshot.items()):
                raise Problem("候选内容已被更改，请刷新复盘。",409)
            return candidate
    raise Problem("建议依据已变化或样本已过期，请刷新复盘后重试。",409)


@router.post("/{pid}/choices")
def choices(pid:str,raw:dict):
    from . import journal_actions
    return journal_actions.preview(pid,raw)


def apply_selection(pid,target,body):
    from . import journal_actions
    return journal_actions.apply(pid,target,body)


@router.post("/{pid}/changes/{key}")
def recover(pid:str,key:str,raw:dict):
    from . import journal_actions
    return journal_actions.recover(pid,key,raw)



@router.get("/{pid}/ledger")
def ledger(pid:str):
    from .journal_ledger import read
    return read(pid)


@router.post("/{pid}/ledger/{post_id}/terms")
def terms(pid:str,post_id:str,raw:dict):
    from .journal_ledger import set_terms
    return set_terms(pid,post_id,raw)


@router.post("/{pid}/ledger/{post_id}/record")
def bill(pid:str,post_id:str,raw:dict):
    from .journal_ledger import record
    return record(pid,post_id,raw)

