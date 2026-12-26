"""店主主路：一件衣服一个项目。旧入口仍可从 /accounts、/products、/details 打开。"""
from __future__ import annotations
from copy import deepcopy
from fastapi import APIRouter, File, UploadFile
from .core import Problem, one, many, save, safeid, txt, pick, project_info, uid, now
from . import apparel, phone, jobs, planning, render
from .core import OUTPUT, MEDIA
from pathlib import Path
import numpy as np
from PIL import Image

router = APIRouter()

LABELS = {
    "flat": "平铺",
    "close": "特写",
    "tag": "吊牌",
    "size": "尺码",
    "worn": "上身",
    "other": "其他",
}
KIND_TO_LABEL = {
    "display": "other",
    "detail": "close",
    "cuff": "close",
    "front": "worn",
    "side": "worn",
    "look": "worn",
    "other": "other",
}
LABELS_EXTRA = {"display": "陈列"}
LOCKED = {"tag", "size"}

REASONS = {
    "shirt": [
        {"id": "cuff", "text": "袖口落在手腕哪里", "why": "顾客要看袖子会不会挡住手，或者挽起来什么样。"},
        {"id": "hem", "text": "下摆是直的还是有弧度", "why": "塞进裤子还是放在外面，先看下摆。"},
        {"id": "cloth", "text": "料子和做工经不经得起近看", "why": "成分只能看吊牌，做工要看领口、袖口和缝线。"},
    ],
    "coat": [
        {"id": "shoulder", "text": "肩线和前襟扣上后什么样", "why": "外套先看肩，再看扣上会不会拉扯。"},
        {"id": "move", "text": "抬手时肩膀和袖口怎么动", "why": "站着好看，抬手不一定合适。"},
        {"id": "cloth", "text": "领子、口袋和缝线近看清不清", "why": "做工要有近景，厚度不能直接当成保暖等级。"},
    ],
    "pants": [
        {"id": "waist", "text": "腰头和裤脚落在哪里", "why": "裤子先看腰和裤脚，不靠体重报尺码。"},
        {"id": "sit", "text": "坐下、走动时会不会绷", "why": "要有坐下或走两步的画面，才能谈这个。"},
        {"id": "cloth", "text": "面料和口袋做工近看什么样", "why": "成分看吊牌，弹性不能靠拉扯一次来证明。"},
    ],
    "dress": [
        {"id": "length", "text": "裙长和腰线落在哪里", "why": "先看站着的长度，再看走动。"},
        {"id": "walk", "text": "走动时裙摆怎么动", "why": "转身不能代替日常走动。"},
        {"id": "cloth", "text": "面料、内衬和开衩近看什么样", "why": "没打开内衬，就不能说内衬怎样。"},
    ],
    "knit": [
        {"id": "knit", "text": "织纹和收边近看什么样", "why": "毛衫先看织纹、袖口和衣摆。"},
        {"id": "shape", "text": "垂下来以后轮廓怎样", "why": "平铺和挂起来、穿上，看起来会不一样。"},
        {"id": "cloth", "text": "成分和洗护能不能对上吊牌", "why": "扎肤、掉毛、起球，不能只看图下结论。"},
    ],
    "general": [
        {"id": "look", "text": "整件看起来是什么样", "why": "先看全貌，再看顾客会问的那一处。"},
        {"id": "detail", "text": "做工和面料近看清不清", "why": "远看容易漏掉边缘和缝线。"},
        {"id": "size", "text": "尺码能不能对上实测", "why": "没有实测，就不推荐具体尺码。"},
    ],
}


def _garments():
    return [p for p in many("project") if p.get("entity") != "account"]


def _cover(assets):
    pics = [a for a in assets if a.get("thumbnail") and a.get("enabled", True)]
    front = next((a for a in pics if a.get("kind") in ("front", "display", "look")), None)
    return (front or (pics[0] if pics else {})).get("thumbnail")


def _label_of(asset):
    raw = asset.get("boss_label")
    if raw in LABELS:
        return raw
    text = (asset.get("description") or "") + (asset.get("name") or "")
    if any(k in text for k in ("吊牌", "洗标", "成分", "水洗标")):
        return "tag"
    return KIND_TO_LABEL.get(asset.get("kind"), "other")


def _shot(sid, title, where, seconds, *, locked=False, optional=False):
    return dict(id=sid, title=title, where=where, seconds=seconds, need=not optional,
                optional=optional, locked=locked or sid in LOCKED, got=False)


def default_sheet(project):
    key = apparel.category(project)
    measure = apparel.BOOKS[key]["measure"].replace("和洗护说明", "").replace("、洗护说明", "")
    shots = [
        _shot("flat_front", "平铺正面", "整件摊平，正面朝上，衣服占满画面", 6),
        _shot("flat_back", "平铺反面", "翻过来，看后背和后领", 6),
        _shot("tag", "吊牌正反面", "拍清成分和洗标，避开姓名电话等个人信息", 5, locked=True),
        _shot("fabric", "面料特写", "靠近拍织纹或布面，不要只拍一个扣子", 4),
        _shot("work", "做工特写", "领口、袖口、腰头或缝线，选顾客会问的那一处", 4),
        _shot("size", "尺码实测", "平铺测量" + measure + "，尺子上的数字要看清", 8, locked=True),
        _shot("stand", "正面站立", "有人能穿再拍。放松站好，从头到脚，不要只拍半身", 6, optional=True),
    ]
    if key == "pants":
        shots[0]["where"] = "裤子摊平，正面朝上，腰头到裤脚都在画面里"
        shots[1]["where"] = "翻过来，看后袋、后腰和裤脚"
        shots[4]["where"] = "腰头、口袋或裤脚，选顾客会问的那一处"
        shots[6]["where"] = "有人能穿再拍。正面站好，再走两步，腰头到裤脚都在画面里"
    if key == "dress":
        shots[0]["where"] = "裙子摊平，正面朝上，肩到裙摆都在画面里"
        shots[1]["where"] = "翻过来，看后背和裙摆"
        shots[6]["where"] = "有人能穿再拍。正面站好，再走两步，看到裙摆落在哪里"
    return dict(reasons=deepcopy(REASONS[key]), shots=shots, category=key,
                note="没有吊牌，后面就不能报成分。没有尺码实测，后面就不能推荐具体尺码。")


def ensure_sheet(project):
    sheet = project.get("boss_sheet")
    if sheet and sheet.get("shots"):
        return sheet
    sheet = default_sheet(project)
    project["boss_sheet"] = sheet
    project["boss_reasons"] = sheet["reasons"]
    save("project", project)
    return sheet


def _confirmed(assets):
    return [a for a in assets if a.get("type") == "video" and a.get("enabled", True)
            and not a.get("boss_reject") and a.get("boss_ok")]


def _guess_shot(asset, shots):
    text = ((asset.get("name") or "") + " " + (asset.get("description") or "") + " " + (asset.get("boss_label") or ""))
    label = _label_of(asset)
    rules = [
        ("tag", ("吊牌", "洗标", "tag")),
        ("size", ("尺码", "软尺", "测量", "size")),
        ("fabric", ("面料", "织纹", "布面")),
        ("work", ("做工", "缝线", "口袋", "领口", "袖口")),
        ("flat_back", ("反面", "后背", "后袋")),
        ("flat_front", ("平铺正面", "正面平铺", "摊平")),
        ("stand", ("上身", "站立", "试穿")),
    ]
    for sid, keys in rules:
        if any(k in text for k in keys) and any(s["id"] == sid for s in shots):
            return sid
    fallback = {"tag": "tag", "size": "size", "flat": "flat_front", "worn": "stand", "close": "fabric"}
    sid = fallback.get(label)
    return sid if sid and any(s["id"] == sid for s in shots) else ""


def _mark_got(sheet, assets, sample=False):
    # 没看过的视频不算拍到。一段只对应拍摄单上的一条。
    videos = _confirmed(assets)
    used = {a.get("boss_shot") for a in videos if a.get("boss_shot")}
    for shot in sheet.get("shots", []):
        if sample or not videos:
            shot["got"] = False
            continue
        shot["got"] = shot["id"] in used
    return sheet


def _next_step(project, assets, renders):
    sheet = _mark_got(deepcopy(project.get("boss_sheet") or {"shots": []}), assets, sample=bool(project.get("sample")))
    videos = [a for a in assets if a.get("type") == "video" and a.get("enabled", True)]
    if not sheet.get("shots"):
        return {"key": "shoot", "text": "先看今晚拍哪几段", "hint": "先看这件衣服为什么有人买，再按单子去拍。"}
    if not videos:
        return {"key": "shoot", "text": "先看今晚拍哪几段", "hint": "按下面的单子拍。拍完后，把视频放进这件衣服。"}
    pending = [a for a in videos if not a.get("boss_ok") and not a.get("boss_reject")]
    if pending:
        return {"key": "check", "text": "先看过每段视频", "hint": "软件只是按文件名猜分类。你看过画面，这段才能算数。"}
    missing = [x for x in sheet.get("shots", []) if x.get("need") and not x.get("got")]
    if missing:
        return {"key": "reshoot", "text": "还缺 " + missing[0]["title"], "hint": missing[0].get("where") or "按单子补上这一段。"}
    unused = [a for a in assets if a.get("boss_reject")]
    ready = [r for r in renders if r.get("duration")]
    if not ready:
        hint = "先选今天要证明的那一句。"
        if unused:
            hint = "有的片段不能用，做片子时不会拿它们证明卖点。先选今天要证明的那一句。"
        return {"key": "make", "text": "做一条片子", "hint": hint}
    return {"key": "watch", "text": "看做好的片子", "hint": "看完才能下载。软件不会替你发到平台。"}


def _card(project):
    assets = many("asset", project["id"])
    renders = many("render", project["id"])
    videos = sum(1 for a in assets if a.get("type") == "video")
    images = sum(1 for a in assets if a.get("type") == "image")
    nxt = _next_step(project, assets, renders)
    color = project.get("color") or ""
    return dict(
        id=project["id"],
        name=project["name"],
        color=color,
        sample=bool(project.get("sample")),
        category=apparel.strategy(project)["label"],
        thumb=_cover(assets),
        videos=videos,
        images=images,
        films=len(renders),
        next=nxt,
    )


def _asset_view(asset):
    label = _label_of(asset)
    desc = asset.get("description") or ""
    return dict(
        id=asset["id"],
        name=asset.get("name") or "",
        type=asset.get("type"),
        kind=asset.get("kind"),
        label=label,
        label_text=("陈列" if asset.get("kind")=="display" and label=="other" else LABELS[label]),
        description=desc,
        title=desc or (asset.get("name") or LABELS[label]),
        thumbnail=asset.get("thumbnail"),
        duration=asset.get("duration") or 0,
        enabled=asset.get("enabled", True),
        usable=bool(asset.get("enabled", True) and not asset.get("boss_reject") and asset.get("boss_ok")),
        reject=asset.get("boss_reject") or "",
        ok=bool(asset.get("boss_ok")),
        shot=asset.get("boss_shot") or "",
        proof=_proof_text(asset),
        play=("/media/" + asset["id"] + "/original") if asset.get("type") == "video" else "",
    )


PROOF = {
    "flat": "你已确认：这段能看整件正面或反面。",
    "close": "你已确认：这段能看近处的面料或做工。",
    "tag": "你已确认：这段能看到吊牌上的成分和洗标。",
    "worn": "你已确认：这段能看穿上以后的位置和动作。",
    "size": "你已确认：这段能看到尺码实测，尺子数字清楚。",
    "other": "你已确认分类，但这条还要再对一下能说明什么。",
}
GUESS = {
    "flat": "平铺",
    "close": "特写",
    "tag": "吊牌",
    "worn": "上身",
    "size": "尺码实测",
    "other": "其他",
}


def _proof_text(asset):
    if asset.get("boss_reject"):
        return "这段不能拿去证明卖点：" + asset["boss_reject"]
    if not asset.get("boss_ok"):
        kind = GUESS.get(_label_of(asset), "其他")
        return "软件只根据文件名猜这是「" + kind + "」。请你自己看画面，看不清就不要确认。"
    return PROOF.get(_label_of(asset), PROOF["other"])


def classify_asset(asset):
    text = ((asset.get("name") or "") + " " + (asset.get("description") or "")).lower()
    label = None
    if any(k in text for k in ("吊牌", "洗标", "成分", "水洗", "合格证")):
        label = "tag"
    elif any(k in text for k in ("尺码", "软尺", "测量", "肩宽", "胸围", "腰围", "裤长")):
        label = "size"
        asset["description"] = asset.get("description") or "尺码实测"
    elif any(k in text for k in ("平铺", "摊平", "铺平")):
        label = "flat"
    elif any(k in text for k in ("特写", "近看", "面料", "织纹", "做工", "缝线", "领口", "袖口")):
        label = "close"
    elif any(k in text for k in ("上身", "试穿", "站立", "抬手", "走动", "坐下", "正面站")):
        label = "worn"
    else:
        label = _label_of(asset)
    reject = asset.get("boss_reject") or ""
    score = 100
    shots = asset.get("shots") or []
    if shots:
        score = min(s.get("score", 100) for s in shots)
    if not reject and score < 38:
        reject = "拍糊了"
    if not reject and asset.get("type") == "video" and (asset.get("duration") or 0) < 2:
        reject = "动作没拍全"
    asset["boss_label"] = label
    asset["boss_reject"] = reject
    asset["boss_ok"] = False
    project = one("project", asset["project"])
    sheet = project.get("boss_sheet") or default_sheet(project)
    asset["boss_shot"] = _guess_shot(asset, sheet.get("shots") or [])
    asset["boss_proof"] = _proof_text(asset)
    save("asset", asset)
    return asset


def _film_view(item):
    return dict(
        id=item["id"],
        title=item.get("title") or "未命名成片",
        duration=item.get("duration") or 0,
        status=item.get("status") or "",
        created=item.get("created") or "",
        watched=bool(item.get("boss_watched")),
        play="/api/boss/films/" + item["id"] + "/movie",
        reason=item.get("boss_reason") or "",
        checks=item.get("boss_checks") or [],
        ai=bool(item.get("boss_ai")),
    )


def _project(pid):
    p = one("project", safeid(pid))
    if p.get("entity") == "account":
        raise Problem("这不是一件衣服。", 404)
    return p


@router.get("/api/boss")
def home():
    items = [_card(p) for p in _garments()]
    items.sort(key=lambda x: (x["sample"], x["name"]))
    films = []
    for p in _garments():
        for r in many("render", p["id"]):
            films.append({**_film_view(r), "garment": p["name"], "pid": p["id"]})
    films.sort(key=lambda x: x.get("created") or "", reverse=True)
    return dict(
        garments=items,
        films=films[:12],
        local=True,
        publish=False,
        note="资料保存在本机。软件不会替你发到任何平台。",
    )


@router.get("/api/boss/garments/{pid}")
def garment(pid: str):
    p = _project(pid)
    raw_assets = [a for a in many("asset", pid) if a.get("type") != "audio"]
    if not p.get("sample"):
        sheet_now = p.get("boss_sheet") or default_sheet(p)
        for asset in raw_assets:
            text = ((asset.get("name") or "") + " " + (asset.get("description") or ""))
            changed = False
            if any(k in text for k in ("尺码", "软尺", "测量")) and asset.get("boss_label") != "size":
                asset["boss_label"] = "size"
                changed = True
            if not asset.get("boss_shot"):
                asset["boss_shot"] = _guess_shot(asset, sheet_now.get("shots") or [])
                changed = True
            if "boss_ok" not in asset:
                asset["boss_ok"] = False
                changed = True
            if asset.get("boss_ok") and _too_plain(asset):
                asset["boss_ok"] = False
                changed = True
            if changed:
                save("asset", asset)
    sheet = _mark_got(ensure_sheet(p), raw_assets, sample=bool(p.get("sample")))
    assets = [_asset_view(a) for a in raw_assets]
    renders = [_film_view(r) for r in many("render", pid)]
    missing = [s for s in sheet.get("shots", []) if s.get("need") and not s.get("got")]
    p = one("project", pid)
    return dict(
        garment=_card(p),
        facts=p.get("facts") or "",
        sizes=p.get("sizes") or "",
        price=p.get("price") or "",
        assets=assets,
        films=renders,
        sheet=sheet,
        missing=missing,
        reasons=sheet.get("reasons") or [],
        next=_next_step(p, raw_assets, many("render", pid)),
        sample_note="这是示例衣服，画面不能当店里的货，也不能拿去发。" if p.get("sample") else "",
        can_say_fabric=any(_label_of(a) == "tag" and a.get("boss_ok") and a.get("enabled", True) and not a.get("boss_reject") and a.get("type") == "video" for a in raw_assets),
        can_say_size=any(s["id"] == "size" and s.get("got") for s in sheet.get("shots", [])),
    )


@router.post("/api/boss/garments")
def create_garment(raw: dict):
    name = txt(raw.get("name", ""), 32)
    if not name:
        raise Problem("先写下这件衣服店里怎么叫。")
    color = txt(raw.get("color", ""), 24)
    category = raw.get("category") or "auto"
    p = project_info(dict(name=name, category=category, facts=("颜色：" + color) if color else ""))
    p["color"] = color
    p["boss"] = True
    p["boss_sheet"] = default_sheet(p)
    p["boss_reasons"] = p["boss_sheet"]["reasons"]
    return save("project", p)


@router.post("/api/boss/garments/{pid}/sheet")
def edit_sheet(pid: str, raw: dict):
    p = _project(pid)
    if p.get("sample"):
        raise Problem("示例衣服的拍摄单只供查看。请添加店里自己的衣服。")
    sheet = ensure_sheet(p)
    shots = sheet["shots"]
    action = raw.get("action") or "update"
    if action == "update":
        sid = txt(raw.get("id", ""), 40)
        shot = next((s for s in shots if s["id"] == sid), None)
        if not shot:
            raise Problem("没有这一条。")
        if "title" in raw:
            shot["title"] = txt(raw.get("title"), 24) or shot["title"]
        if "where" in raw:
            shot["where"] = txt(raw.get("where"), 80) or shot["where"]
        if "seconds" in raw:
            try:
                seconds = int(raw.get("seconds"))
            except (TypeError, ValueError):
                raise Problem("请填写拍几秒。")
            if seconds < 2 or seconds > 20:
                raise Problem("每段请拍 2 到 20 秒。")
            shot["seconds"] = seconds
        if "need" in raw and shot.get("optional"):
            shot["need"] = bool(raw.get("need"))
    elif action == "add":
        title = txt(raw.get("title", ""), 24)
        where = txt(raw.get("where", ""), 80)
        if not title or not where:
            raise Problem("补一条时，要写拍哪里。")
        try:
            seconds = int(raw.get("seconds") or 5)
        except (TypeError, ValueError):
            raise Problem("请填写拍几秒。")
        if seconds < 2 or seconds > 20:
            raise Problem("每段请拍 2 到 20 秒。")
        shots.append(_shot("extra_" + uid()[:8], title, where, seconds))
    elif action == "remove":
        sid = txt(raw.get("id", ""), 40)
        shot = next((s for s in shots if s["id"] == sid), None)
        if not shot:
            raise Problem("没有这一条。")
        if shot.get("locked") or shot["id"] in LOCKED:
            raise Problem("吊牌和尺码实测不能删。没有这两段，后面就不能报成分和尺码。")
        sheet["shots"] = [s for s in shots if s["id"] != sid]
    else:
        raise Problem("这一步还不能这样做。")
    p["boss_sheet"] = sheet
    save("project", p)
    return garment(pid)


@router.post("/api/boss/garments/{pid}/import")
def import_files(pid: str, file: UploadFile = File(...)):
    p = _project(pid)
    if p.get("sample"):
        raise Problem("示例衣服不能放进店里的视频。请先添加自己的衣服。")
    asset, dup = phone.import_file(file, pid)
    if asset.get("type") == "audio":
        raise Problem("这里先放衣服的照片和视频。配乐下一步再选。")
    if not dup:
        classify_asset(asset)
    return garment(pid)


@router.post("/api/boss/assets/{aid}")
def edit_asset(aid: str, raw: dict):
    asset = one("asset", safeid(aid))
    p = _project(asset["project"])
    if p.get("sample"):
        raise Problem("示例素材只供查看。")
    if "label" in raw:
        asset["boss_label"] = pick(raw.get("label"), LABELS, "这段画面的分类")
        asset["boss_ok"] = False
    if "shot" in raw:
        sid = txt(raw.get("shot") or "", 40)
        sheet = ensure_sheet(p)
        if sid and sid not in {s["id"] for s in sheet.get("shots", [])}:
            raise Problem("拍摄单上没有这一条。")
        asset["boss_shot"] = sid
        asset["boss_ok"] = False
    if "reject" in raw:
        reason = txt(raw.get("reject") or "", 20)
        if reason and reason not in ("不是这件衣服", "拍糊了", "没拍全", "动作没拍全"):
            raise Problem("请选择这段为什么不能用。")
        asset["boss_reject"] = "动作没拍全" if reason == "没拍全" else reason
        asset["boss_ok"] = False
    if raw.get("ok") is True:
        if asset.get("boss_reject"):
            raise Problem("这段已经标成不能用。要改，先点「这段能用」。")
        if asset.get("type") != "video":
            raise Problem("今晚要拍的是视频。照片只能参考。")
        if not asset.get("boss_shot"):
            raise Problem("请先选这段对应拍摄单上的哪一条。")
        if _too_plain(asset):
            raise Problem("这段画面里看不出衣服，不能确认。请换一段能看清衣服的实拍。")
        asset["boss_ok"] = True
    if raw.get("ok") is False:
        asset["boss_ok"] = False
    asset["boss_proof"] = _proof_text(asset)
    save("asset", asset)
    return garment(p["id"])


@router.post("/api/boss/garments/{pid}/phone")
def phone_in(pid: str):
    p = _project(pid)
    if p.get("sample"):
        raise Problem("示例衣服不能从手机传入。请先添加自己的衣服。")
    return phone.start(pid)


REASON_NEED = {
    "cuff": ["work"],
    "hem": ["flat_front", "flat_back"],
    "cloth": ["tag", "fabric"],
    "shoulder": ["flat_front", "work"],
    "move": ["stand"],
    "waist": ["flat_front", "work"],
    "sit": ["stand"],
    "length": ["flat_front"],
    "walk": ["stand"],
    "knit": ["fabric"],
    "shape": ["flat_front"],
    "look": ["flat_front"],
    "detail": ["fabric", "work"],
    "size": ["size"],
}
SHOT_LINE = {
    "flat_front": "先看整件正面。",
    "flat_back": "再看反面。",
    "tag": "吊牌上的字，请你对着画面看。",
    "fabric": "拉近看面料。",
    "work": "拉近看做工。",
    "size": "尺子上的数字，请对着画面看。",
    "stand": "再看穿上以后的样子。",
}


def _too_plain(asset):
    thumb = MEDIA / asset["id"] / "0.jpg"
    if not thumb.is_file():
        return False
    try:
        arr = np.asarray(Image.open(thumb).convert("RGB"), dtype="float32")
    except OSError:
        return False
    mean = arr.mean(axis=(0, 1))
    dist = np.linalg.norm(arr - mean, axis=2)
    return float((dist < 18).mean()) > 0.92


def _confirmed_by_shot(pid):
    found = {}
    for asset in many("asset", pid):
        if asset.get("type") == "video" and asset.get("boss_ok") and not asset.get("boss_reject") and asset.get("boss_shot"):
            found.setdefault(asset["boss_shot"], asset)
    return found


def _line_for(shot_id, can_fabric, can_size):
    if shot_id == "tag" and not can_fabric:
        return ""
    if shot_id == "size" and not can_size:
        return ""
    return SHOT_LINE.get(shot_id, "请看这一段实拍。")


def _check_plan(plan, assets):
    flags = []
    by_id = {a["id"]: a for a in assets}
    can_fabric = any(a.get("boss_ok") and a.get("boss_shot") == "tag" and not a.get("boss_reject") for a in assets)
    can_size = any(a.get("boss_ok") and a.get("boss_shot") == "size" and not a.get("boss_reject") for a in assets)
    for i, clip in enumerate(plan.get("clips") or [], 1):
        text = clip.get("text") or ""
        asset = by_id.get(clip.get("asset"), {})
        if any(k in text for k in ("成分", "棉", "涤纶", "羊毛", "真丝")) and asset.get("boss_shot") != "tag":
            if "不报成分" not in text and "请看" not in text:
                flags.append({"clip": i, "text": text, "reason": "这句在报成分，但画面不是已确认的吊牌。"})
        if any(k in text for k in ("尺码", "选码", "腰围", "胸围", "肩宽")) and not can_size:
            flags.append({"clip": i, "text": text, "reason": "还没有确认尺码实测，不能报具体尺码。"})
        if any(k in text for k in ("不勒", "很透", "显瘦", "不起球")):
            flags.append({"clip": i, "text": text, "reason": "画面证明不了这种感受或效果。"})
        if any(k in text for k in ("肚脐", "鞋面", "厘米", "公分", "刚好", "正好盖")):
            flags.append({"clip": i, "text": text, "reason": "这句写了画面里未必看得见的具体位置，请改成请顾客自己看。"})
        if asset and _too_plain(asset):
            flags.append({"clip": i, "text": text, "reason": "这镜画面里看不出衣服，不能用来证明卖点。"})
        if not asset.get("boss_ok"):
            flags.append({"clip": i, "text": text, "reason": "这镜还没确认，不能用来证明卖点。"})
    return flags


def _build_plan(project, reason, voice="none", music="none"):
    confirmed = _confirmed_by_shot(project["id"])
    need = REASON_NEED.get(reason["id"], ["flat_front"])
    missing = [sid for sid in need if sid not in confirmed]
    if missing:
        titles = {s["id"]: s["title"] for s in (project.get("boss_sheet") or {}).get("shots", [])}
        raise Problem("还缺 " + "、".join(titles.get(s, s) for s in missing) + "。没有依据的句子不能写进片子。")
    can_fabric = "tag" in confirmed
    can_size = "size" in confirmed
    order = []
    for sid in [*need, "size"]:
        if sid in confirmed and sid not in order:
            order.append(sid)
    if not order:
        raise Problem("还没有能证明这句的画面。")
    clips = []
    lines = ["今天先证明一句：" + reason["text"]]
    for sid in order[1:]:
        lines.append(_line_for(sid, can_fabric, can_size))
    ending = "选码前先对照尺码实测。" if can_size else "这条不报具体尺码。"
    if len(order) == 1:
        lines.append(ending)
    else:
        lines[-1] = ending if lines[-1] else ending
        if lines[-1] != ending:
            lines.append(ending)
            order.append(order[-1])
    # Keep one clip per confirmed shot used, plus opening on the first shot.
    used = order[: max(2, min(6, len(order)))]
    if len(lines) < len(used):
        lines += [""] * (len(used) - len(lines))
    lines = lines[: len(used)]
    lines[0] = "今天先证明一句：" + reason["text"]
    lines[-1] = ending
    for i, sid in enumerate(used):
        asset = confirmed[sid]
        shot = (asset.get("shots") or [{}])[0]
        seconds = min(6, max(2, (asset.get("duration") or 3) - 0.1))
        clips.append(dict(
            asset=asset["id"], shot=0, kind=shot.get("kind") or "other", expected=shot.get("kind") or "other",
            description=shot.get("description") or asset.get("name") or "",
            text=lines[i], seconds=round(seconds, 2), start=shot.get("start") or 0,
            role="开场" if i == 0 else ("行动" if i == len(used) - 1 else "观察"),
        ))
    plan = dict(
        id=uid(), project=project["id"], mode="shop", version=1, status="draft",
        title=(project["name"] + "｜" + reason["text"])[:64],
        topic=reason["text"], caption=reason["text"] + " " + ending,
        tags="", keywords="", brief="一条片子只证明一个购买理由。",
        date=now()[:10], time="19:30", engine="店主主路",
        clips=clips, options=planning.options(dict(voice=voice, music=music, style="plain", resolution="720"), project["id"]),
        boss_reason=reason["id"],
    )
    return plan


@router.post("/api/boss/garments/{pid}/film")
def make_film(pid: str, raw: dict):
    p = _project(pid)
    if p.get("sample"):
        raise Problem("示例衣服不能当成店里的货出片。请用自己的衣服。")
    ensure_sheet(p)
    p = one("project", pid)
    reasons = (p.get("boss_sheet") or {}).get("reasons") or []
    rid = txt(raw.get("reason") or "", 20)
    reason = next((r for r in reasons if r["id"] == rid), None)
    if not reason:
        raise Problem("先选今天要证明的那一句。")
    voice = raw.get("voice") or "none"
    music = raw.get("music") or "none"
    if voice not in ("none", "ting"):
        raise Problem("旁白只能选仅字幕，或本机婷婷。")
    if music not in ("none", "linen", "soda"):
        raise Problem("配乐只能用软件自带的曲子，或先不配乐。")
    pending = [r for r in many("render", pid) if not r.get("boss_watched")]
    if pending:
        raise Problem("先把上一条样片看完，再做下一条。")
    plan = _build_plan(p, reason, voice, music)
    flags = _check_plan(plan, many("asset", pid))
    if flags:
        raise Problem(flags[0]["reason"])
    planning.commit([plan])
    job = jobs.submit("render", pid, {"plan": plan, "mode": "shop"}, "做一条 · " + reason["text"])
    return {"job": job, "plan": plan, "checks": flags}


@router.get("/api/boss/jobs/{jid}")
def film_job(jid: str):
    job = jobs.public(one("job", safeid(jid)))
    out = dict(job)
    rid = (job.get("result") or {}).get("render")
    if rid:
        item = one("render", rid)
        item["boss_checks"] = _check_plan(item.get("plan") or {}, many("asset", item["project"]))
        item["boss_reason"] = (item.get("plan") or {}).get("boss_reason") or item.get("boss_reason") or ""
        item["boss_ai"] = bool((item.get("plan") or {}).get("boss_ai") or item.get("boss_ai"))
        save("render", item)
        out["film"] = _film_view(item)
    return out


@router.get("/api/boss/films/{rid}")
def film_page(rid: str):
    item = one("render", safeid(rid))
    p = _project(item["project"])
    checks = _check_plan(item.get("plan") or {}, many("asset", p["id"]))
    item["boss_checks"] = checks
    save("render", item)
    return dict(film=_film_view(item), garment=_card(p), clips=(item.get("plan") or {}).get("clips") or [],
                can_download=bool(item.get("boss_watched")) and not checks,
                notice="软件不会替你发到平台。下载后请自己发，并按平台要求声明。")


@router.post("/api/boss/films/{rid}/watched")
def mark_watched(rid: str):
    item = one("render", safeid(rid))
    item["boss_watched"] = True
    save("render", item)
    return film_page(rid)


@router.get("/api/boss/films/{rid}/{key}")
def film_file(rid: str, key: str, download: bool = False):
    from fastapi.responses import FileResponse
    item = one("render", safeid(rid))
    if key not in render.OUTPUTS:
        raise Problem("找不到这个文件。", 404)
    if download:
        if not item.get("boss_watched"):
            raise Problem("请先把成片从头看到尾，才能下载。")
        if item.get("boss_checks"):
            raise Problem("还有对不上的句子，改完才能下载。")
    path = OUTPUT / item["id"] / render.OUTPUTS[key]
    if not path.is_file():
        raise Problem("文件已移走。", 404)
    name = (item.get("title") or "成片")[:30] + "-" + path.name
    return FileResponse(path, filename=name if download else None,
                        content_disposition_type="attachment" if download else "inline")


@router.post("/api/boss/films/{rid}/edit")
def edit_film(rid: str, raw: dict):
    item = one("render", safeid(rid))
    p = _project(item["project"])
    plan = dict(item["plan"])
    clips = [dict(c) for c in plan.get("clips") or []]
    if "text" in raw:
        idx = int(raw.get("clip") or 0)
        if idx < 0 or idx >= len(clips):
            raise Problem("没有这一句。")
        clips[idx]["text"] = txt(raw.get("text"), 40)
    if "asset" in raw:
        idx = int(raw.get("clip") or 0)
        asset = one("asset", safeid(raw.get("asset")))
        if asset["project"] != p["id"] or not asset.get("boss_ok") or asset.get("boss_reject"):
            raise Problem("只能换成已经确认过的这段衣服视频。")
        shot = (asset.get("shots") or [{}])[0]
        clips[idx].update(asset=asset["id"], shot=0, kind=shot.get("kind") or "other",
                          expected=shot.get("kind") or "other", description=shot.get("description") or "",
                          start=shot.get("start") or 0)
    if "music" in raw:
        plan.setdefault("options", {})["music"] = pick(raw.get("music"), ["none", "linen", "soda"], "配乐")
    plan["clips"] = clips
    plan["id"] = uid()
    plan["version"] = 1
    flags = _check_plan(plan, many("asset", p["id"]))
    if flags:
        raise Problem(flags[0]["reason"])
    planning.commit([plan])
    job = jobs.submit("render", p["id"], {"plan": plan, "mode": plan.get("mode") or "shop"}, "改完重做 · " + plan["title"])
    return {"job": job}


@router.post("/api/boss/films/{rid}/human")
def digital_human(rid: str, raw: dict):
    item = one("render", safeid(rid))
    p = _project(item["project"])
    confirmed = _confirmed_by_shot(p["id"])
    if not confirmed:
        raise Problem("还没有确认过的实拍。数字人不能代替这件衣服的画面。")
    facts = []
    if "tag" in confirmed:
        facts.append("成分和洗护，请看后面吊牌实拍。")
    else:
        facts.append("这条不报成分，因为还没有确认吊牌。")
    if "size" in confirmed:
        facts.append("尺码请看后面的实测画面。")
    else:
        facts.append("这条不报具体尺码。")
    facts.append("下面都是这件衣服的实拍，不是数字人穿上的样子。")
    # Keep the original film, and make a labeled explainer version that still uses real clips.
    plan = dict(item["plan"])
    clips = [dict(c) for c in plan.get("clips") or []]
    if not clips:
        raise Problem("先有一条实拍成片，才能加讲解。")
    clips[0]["text"] = "讲解由 AI 生成。" + facts[0]
    if len(clips) > 1:
        clips[1]["text"] = facts[1]
    clips[-1]["text"] = "衣服请看实拍。内容含 AI 生成讲解。"
    plan["clips"] = clips
    plan["id"] = uid()
    plan["version"] = 1
    plan["title"] = (p["name"] + "｜AI 讲解加实拍")[:64]
    plan["caption"] = "讲解由 AI 生成，衣服为实拍。发布时请声明。"
    plan["boss_ai"] = True
    planning.commit([plan])
    job = jobs.submit("render", p["id"], {"plan": plan, "mode": "shop"}, "AI 讲解 · " + p["name"])
    return {"job": job, "ai_notice": "成片会标明讲解由 AI 生成。数字人不会穿上这件待售衣服。", "facts": facts}
