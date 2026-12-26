"""已授权单品的逐镜复核、确认和重试。仅在提交后向渲染队列投递任务编号。"""
from __future__ import annotations
from copy import deepcopy
import hashlib
import json
import re
from . import core, media
from .core import MODES, MUSIC, Problem, conn, one, many, save, safeid, uid

_FIELDS = ("title", "caption", "tags", "keywords")
_PRODUCT = ("id", "name", "brand", "facts", "price", "sizes", "avoid", "category")
_ACTION = re.compile(
    r"抬(?:起|一抬|抬|一下|高)?(?:双|左|右)?(?:手|臂|胳膊)|举(?:起|一举)?(?:双|左|右)?手|"
    r"转(?:一|个|过|一下|过来|一圈)?身|转一圈|走(?:动|两步|几步|一圈)|"
    r"挥(?:手|臂)|蹲下|坐下|跑动|跳起|拉(?:开|上)拉链|做一个.{0,8}动作|动一动|动起来|"
    r"举(?:高|起)?(?:左|右|双)?臂|(?:把|将)?(?:手|胳膊|手臂)抬(?:高|起来|起)|"
    r"转到侧面|侧过身|后退一步|退后一步|走起路|行走|往前走|向前走|"
    r"解开(?:纽扣|扣子)|扣(?:一下|起|上)(?:纽扣|扣子)|拉开衣襟|弯腰|抬腿"
)


def _digest(value):
    # JSON transports 0 and 0.0 interchangeably; treat them as one value.
    def same_num(v):
        if isinstance(v, dict):
            return {k: same_num(x) for k, x in v.items()}
        if isinstance(v, (tuple, list)):
            return [same_num(x) for x in v]
        if isinstance(v, float) and v.is_integer():
            return int(v)
        return v
    try:
        raw = json.dumps(same_num(value), sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise Problem("确认内容包含无效数据。") from exc
    return hashlib.sha256(raw.encode()).hexdigest()


def _product(pid, db=None):
    p = one("project", pid, db)
    if p.get("entity") == "account":
        raise Problem("账号内容请从账号工作台创建。", 409)
    return p


def update_project(pid, raw):
    """Compare against the version displayed when the edit form was opened."""
    with conn(True) as db:
        current = _product(pid, db)
        expected = current.get("version", 1)
        version = raw.get("version")
        if type(version) is not int or version != expected:
            raise Problem("档案已变更或缺少版本，请刷新后核对售价、尺码等资料再保存。", 409)
        p = core.project_info(raw, current)
        if 'sale_binding' in raw:
            from .release import binding
            b = binding(raw['sale_binding'],dict(p,version=expected+1))
            if not b:p.pop('sale_binding',None)
            else:
                old=current.get('sale_binding') or {}
                if any(k not in ('version','confirmed_at') and old.get(k)!=v for k,v in b.items()):
                    p['sale_binding']=b
        elif any(p.get(k)!=current.get(k) for k in ('price','name','facts','sizes','category')):
            p.pop('sale_binding',None)
        for mode in MODES:
            if product_ref(p, mode) != product_ref(current, mode):
                key = "facts_revision_" + mode
                p[key] = current.get(key, 1) + 1
        p["version"] = expected + 1
        return save("project", p, db)


def product_ref(product, mode):
    relevant = [*_PRODUCT, mode + "_cta", "facts_revision_" + mode]
    if product.get("sale_binding"):relevant.append("sale_binding")
    if mode == "store":
        relevant.append("city")
    return _digest({k: product.get(k, "") for k in relevant})


def bind(plan, p, pool, own_copy=False):
    plan["source_scope"] = sorted({a["id"] for a, _, _ in pool})
    plan["product_ref"] = product_ref(p, plan["mode"])
    plan["product_version"] = p.get("version", 1)
    if own_copy or p.get(plan["mode"] + "_cta"):
        plan["locked_tail"] = plan["clips"][-1]["text"]
    return plan


def _first_and_last(plan, p):
    first = plan["clips"][0]["text"]
    last = plan["clips"][-1]["text"] if len(plan["clips"]) > 1 else ""
    prefix = p["name"] if p["name"] not in first else ""
    region = p.get("city", "") if plan["mode"] == "store" else ""
    if region and region not in first:
        prefix = region + prefix
    title = p["name"] + "｜" + (first or plan["topic"])
    caption = " ".join(t for t in (first, last) if t)
    return {"title": title[:64], "caption": ((prefix + "，" if prefix else "") + caption)[:400]}


def edited(old, plan, data):
    """A hand-edited field survives later writing. It is never silently reapproved."""
    p = _product(plan["project"])
    mode = plan["mode"]
    plan.pop("legacy_snapshot", None)
    plan.pop("legacy_confirmation", None)
    changed_text = [c["text"] for c in old["clips"]] != [c["text"] for c in plan["clips"]]
    changed_source = [(c["asset"], c["shot"], c["start"], c["seconds"]) for c in old["clips"]] != [
        (c["asset"], c["shot"], c["start"], c["seconds"]) for c in plan["clips"]]
    manual = set(old.get("manual_fields", []))
    touched = {k for k in _FIELDS if plan[k] != old[k]}
    pending = set(old.get("review_fields", []))
    if changed_text or changed_source:
        pending.update(manual)
    if changed_text:
        for k, v in _first_and_last(plan, p).items():
            if k not in manual and k not in touched:
                plan[k] = v
        if (old["clips"][-1]["text"] != plan["clips"][-1]["text"]
                and ("locked_tail" not in old or not changed_source or data.get("replace_tail") is True)):
            plan["locked_tail"] = plan["clips"][-1]["text"]
    # A previous manual field may only be cleared by reviewing this saved revision.
    if not changed_text and not changed_source and data.get("ack_copy") is True:
        pending.clear()
    pending -= touched
    if data.get("replace_tail") is True:
        plan["locked_tail"]=plan["clips"][-1]["text"]
    if (data.get("ack_profile") is True and
            data.get("profile_version") == p.get("version", 1) and
            type(data.get("profile_version")) is int):
        plan["product_ref"] = product_ref(p, mode)
        plan["product_version"] = p.get("version", 1)
    plan["manual_fields"] = sorted(manual | touched)
    plan["review_fields"] = sorted(pending)
    return plan


def preserve_director(old, new):
    """Protect manual edits even if an AI candidate or its postprocessor rewrites them."""
    manual = old.get("manual_fields", [])
    for k in manual:
        new[k] = old[k]
    if "locked_tail" in old:
        new["clips"][-1]["text"] = old["locked_tail"]
        new.setdefault("editorial", []).append("已保留指定的末句，请核对标题和简介。")
    new["review_fields"] = sorted(set(old.get("review_fields", [])) | set(manual))
    return new


def _evidence(a, index):
    shot = a["shots"][index]
    return {
        "id": a["id"], "project": a["project"], "sha": a.get("sha"),
        "work": a.get("work_sha"), "type": a["type"], "file": a.get("file"),
        "enabled": a.get("enabled"), "shot": index, "revision": a.get("review_revision", 1),
        "cuts":a.get("hard_cuts",[]), "duration":a.get("duration"),"fps":a.get("fps"),
        "segment": {k: shot.get(k) for k in ("kind", "description", "locked", "start", "end")}
    }


def _reviews(plan, p, assets):
    from .render import source_range
    rows = []
    for i, clip in enumerate(plan["clips"]):
        a = assets.get(clip["asset"])
        if a is None or not 0 <= clip["shot"] < len(a.get("shots", [])):
            return []
        evidence = _evidence(a, clip["shot"])
        interval = source_range(clip,a)
        proof = _digest((product_ref(p, plan["mode"]), plan["mode"], i, evidence,
                         clip["start"], clip["seconds"],interval))
        rows.append({"proof": proof, "text": clip["text"]})
    return rows


def _action(text):
    text = re.sub(r"(?:不必|不要|无需|没有|不能|不是|未见|请勿|无需再)(?:抬手|转身|走动)", "", text)
    return bool(_ACTION.search(text))


_SHOT = re.compile(r"第([1-9]\d?|十一|十二|[一二三四五六七八九十])(?:个|段)?(?:镜头?|画面|段)"
                   r"|(?P<last>最后一?(?:个)?(?:镜头?|画面|段)|末镜|片尾|尾镜|结尾)"
                   r"|(?:首(?:个)?镜头?|开头|开场|片头)")
_SHOT_NUMBERS = {num: i for i, num in enumerate([*"一二三四五六七八九十", "十一", "十二"])}
_NOT_SHOWN = re.compile(r"(?:未|没有|没|不能|无法|不必|无需|不要|请勿|不是|不)(?:能|见|出现|有|拍到|展示|拍|提供|证明|看到|演示|呈现|完整|再){0,4}$"
                        r"|(?:建议|可以|请)?(?:到店|来店|试穿时|试衣时)(?:再|自己|亲自|试着|可以|先){0,3}$")


def _motion_refs(plan):
    """Resolve an explicit shot against this cut. Without one, require at least one moving clip."""
    count = len(plan["clips"])
    labels = {"caption": "简介", "title": "发布标题", "keywords": "搜索词", "tags": "话题"}
    for key, field in labels.items():
        for part in re.split(r"[。；;!?！？#\n]", re.sub(r"[^\S\n]+", "", plan.get(key, ""))):
            markers = list(_SHOT.finditer(part))
            for action in _ACTION.finditer(part):
                before = part[:action.start()]
                if _NOT_SHOWN.search(before):
                    continue
                target = next((m for m in reversed(markers) if m.end() <= action.start()), None)
                if not target:
                    target = next((m for m in markers if m.start() >= action.end()
                                   and re.fullmatch(r"(?:动作|过程|展示|画面)?(?:在|见|请看|放在|出现在)",
                                                    part[action.end():m.start()])), None)
                if not target:
                    indexes = tuple(range(count))
                elif target[1]:
                    num = target[1]
                    index = int(num)-1 if num.isdigit() else _SHOT_NUMBERS[num]
                    indexes = (index,)
                else:
                    indexes = (count-1 if target["last"] else 0,)
                yield field, action[0], indexes


def public_motion_issues(plan, assets, slices=None):
    """Check public fields as well as narration. Movement is necessary, never proof of a specific action."""
    errors = []
    moving = {}
    for field, action, indexes in _motion_refs(plan):
        note = field+"中的“"+action+"”"
        if not indexes or any(i < 0 or i >= len(plan["clips"]) for i in indexes):
            errors.append(note+"指向不存在的镜头，请核对本版分镜。")
            continue
        for i in indexes:
            asset = assets.get(plan["clips"][i]["asset"])
            if not asset or asset.get("type") != "video":
                continue
            if slices is None:
                break
            if i not in moving:
                moving[i] = media.has_motion(asset, slices[i]["in"], slices[i]["out"])
            if moving[i]:
                break
        else:
            errors.append(note+"缺少对应的连续动作画面。静态照片不能证明动作，请换镜或改写。")
    return list(dict.fromkeys(errors))


def supplement(plan, p, assets, checks):
    if plan.get("account"):
        return checks
    from .attest import legacy_issues
    from .release import binding_limit
    checks["block"].extend(legacy_issues(plan,p))
    issue=binding_limit(p,plan)
    if issue:checks["warnings"].append(issue)
    try:
        checks["review"] = _reviews(plan, p, assets)
    except Problem as exc:
        checks["review"]=[]
        checks["block"].append(str(exc))
    if not checks["review"]:
        if not checks["block"]:checks["block"].append("存在无可用画面的镜头，请核对起点、素材和片段。")
    else:
        from .render import source_range
        checks["ranges"] = [source_range(c,assets[c["asset"]]) for c in plan["clips"]]
    if plan.get("product_ref") and product_ref(p, plan["mode"]) != plan["product_ref"]:
        checks["profile_stale"] = True
        checks["block"].append("生成后商品资料已变更，请重新核对画面、标题、价格与搜索词，再确认新档案。")
    if plan.get("review_fields"):
        names = {"caption": "简介", "title": "标题", "keywords": "搜索词", "tags": "话题"}
        checks["block"].append("改稿后保留了手写内容，请复核：" + "、".join(names[k] for k in plan["review_fields"]))
    if plan.get("locked_tail") is not None and plan["clips"][-1]["text"] != plan["locked_tail"]:
        checks["block"].append("镜头变化影响了指定结尾，请恢复原句或明确确认替换。原句：" + plan["locked_tail"])
        checks["tail_conflict"]=True
    severity = "block" if plan.get("created") or plan.get("legacy_preview") else "warnings"
    checks[severity].extend(public_motion_issues(plan, assets))
    for i, clip in enumerate(plan["clips"], 1):
        a = assets.get(clip["asset"])
        if not a:
            continue
        if "source_scope" in plan and a["id"] not in plan["source_scope"]:
            checks["block"].append(f"第 {i} 镜不在初选范围。")
        if _action(clip["text"]) and a["type"] == "image":
            # A persisted draft or an explicit check cannot pass off a photo as motion.
            checks[severity].append(
                f"第 {i} 镜是静态照片，不能证明所写动作。请改为可见状态或补拍。")
    return checks


def remember_preview(pid, settings, result):
    """A pair is edited against the exact preview, even if later history changes ranking."""
    ref = uid()
    for item in result.values():
        item["plan"]["legacy_preview"] = ref
    with conn(True) as db:
        _product(pid, db)
        save("legacy_preview", {"id": ref, "project": pid, "settings": settings,
                                "plans": {m: item["plan"] for m, item in result.items()}}, db)
        # Completed confirmations retain their own snapshots and never need old previews.
        stale = db.execute("SELECT id FROM records WHERE kind='legacy_preview' AND project=? ORDER BY seq DESC LIMIT -1 OFFSET 80", (pid,)).fetchall()
        for (key,) in stale:
            core.remove("legacy_preview", key, db)


def _plan_digest(plan):
    ignored = {"legacy_snapshot", "legacy_confirmation", "created", "updated", "status", "render_id"}
    return _digest({k: v for k, v in plan.items() if k not in ignored})


def _snapshot(plan, db, verify=True):
    from .render import source_range
    p = _product(plan["project"], db)
    chosen = {}
    rows = []
    for i, clip in enumerate(plan["clips"], 1):
        aid, idx = clip["asset"], clip["shot"]
        if aid not in chosen:
            chosen[aid] = one("asset", aid, db)
        a = chosen[aid]
        if (a["project"] != p["id"] or not a.get("enabled") or
                a["type"] == "audio" or not 0 <= idx < len(a["shots"]) or
                ("source_scope" in plan and aid not in plan["source_scope"])):
            raise Problem(f"第 {i} 镜不在原授权范围或素材已停用。", 409)
        s = a["shots"][idx]
        if clip["kind"] != s["kind"] or clip["description"] != s["description"]:
            raise Problem(f"第 {i} 镜的说明已更新，重新选择并确认镜头。", 409)
        start,end = source_range(clip, a)
        if a["duration"] and (clip["start"] < s["start"] - .0001 or start >= end):
            raise Problem(f"第 {i} 镜起点落在选定片段之外。")
        rows.append({"evidence": _evidence(a, idx), "in": start, "out": end})
    music = plan["options"]["music"]
    if music not in MUSIC:
        track = one("asset", music, db)
        if not track.get("enabled") or track["project"] != p["id"] or track["type"] != "audio":
            raise Problem("原配乐已不可用。", 409)
        chosen[music] = track
    files = {k: [a.get("sha"), media.verify_work(a) if verify else a.get("work_sha")]
             for k, a in chosen.items()}
    snapshot = dict(product=product_ref(p, plan["mode"]), content=_plan_digest(plan),
                    files=files, slices=rows)
    # Older approvals covered spoken actions only. Recheck affected public
    # claims once, without decoding every video at each subsequent download.
    if any(_motion_refs(plan)):
        snapshot["public_motion_review"] = 1
    return snapshot, chosen


def validate(plan, db=None):
    """Called on start, persistence, clone, mark and subsequent downloads."""
    if db is None:
        with conn() as c:
            return validate(plan, c)
    from .attest import legacy_issues
    faults=legacy_issues(plan,_product(plan["project"],db))
    if faults: raise Problem("。".join(faults),409)
    approved = plan.get("legacy_snapshot")
    if not approved or not plan.get("legacy_confirmation"):
        raise Problem("分镜缺少确认快照，请重新审阅。", 409)
    snapshot, _ = _snapshot(plan, db)
    if approved != snapshot:
        raise Problem("商品事实、镜头授权或原文件已变化。请重新核对后生成。", 409)
    record = one("legacy_confirmation", plan["legacy_confirmation"], db, False)
    if not record or record["plans"].get(plan["mode"], {}).get("legacy_snapshot") != approved:
        raise Problem("没有对应的单品确认记录。", 409)
    # Completed versions retain their own immutable history. During rendering,
    # a concurrently edited draft must not silently receive a stale result.
    mode = plan["mode"]
    job_id = next((i for i in record["jobs"] if one("job", i, db)["mode"] == mode), None)
    while job_id:
        active = one("job", job_id, db)
        if active["status"] in ("running", "queued"):
            if _plan_digest(plan) != _plan_digest(one("plan", plan["id"], db)):
                raise Problem("任务执行中稿件已经改变，请确认新版本。", 409)
            break
        job_id = active.get("retry_id")
    return True


def _seal(plan, raw, key, pair=False):
    settings = raw.get("review")
    if pair and isinstance(settings, dict):
        settings = settings.get(plan["mode"])
    with conn() as db:
        p = _product(plan["project"], db)
        snapshot, sources = _snapshot(plan, db)
        expected = _reviews(plan, p, sources)
    if p.get("sample") and not raw.get("confirm_id") and settings is None:
        approval = "sample"
    elif not raw.get("confirm_id") and settings is None and all(
            sources[c["asset"]]["type"] == "image" and
            sources[c["asset"]]["shots"][c["shot"]].get("locked") and
            c["kind"] != "other" and not _action(c["text"]) and
            not re.search("其他款|错款|另[一款]|[A-Za-z]款|未授权|未同意|顾客|模特|人物|真人", c["description"])
            for c in plan["clips"]):
        approval = "legacy_locked_photos"
    elif expected and expected == settings:
        approval = "individual"
    else:
        raise Problem("请逐镜确认同一款色、可用时段、人物及素材授权、原声与字幕，再核对本次使用的商品事实。", 409)
    motion_errors = public_motion_issues(plan, sources, snapshot["slices"])
    if motion_errors:
        raise Problem("。".join(motion_errors))
    for i, (clip, proof) in enumerate(zip(plan["clips"], snapshot["slices"]), 1):
        if _action(clip["text"]):
            a = sources[clip["asset"]]
            if not media.has_motion(a, proof["in"], proof["out"]):
                raise Problem(f"第 {i} 镜没有足够的连续动作画面，请换片或改写。")
    plan["legacy_snapshot"] = snapshot
    plan["legacy_confirmation"] = key
    return {"method": approval, "clips": expected}


def _identity(project, kind, fallback, raw):
    token = raw.get("confirm_id")
    if token is not None:
        safeid(token)
    key = _digest(("explicit", token) if token is not None else ("compat", project, kind, fallback))[:40]
    return key, _digest((project, kind, fallback, raw))


def _job(plan, key, db, previous=None):
    row = dict(id=uid(), project=plan["project"], mode=plan["mode"], type="render",
               name=MODES[plan["mode"]] + " · " + plan["title"], status="queued",
               progress=0, message="等待处理", payload={"plan": plan}, legacy_confirm=key)
    if previous:
        row["retry_of"] = previous
    return save("job", row, db)


def _result(record, db):
    from . import jobs
    items = [jobs.public(one("job", jid, db)) for jid in record["jobs"]]
    if record["kind"] == "single":
        return items[0]
    return {"ids": {m: p["id"] for m, p in record["plans"].items()}, "jobs": items}


def _replay(key, fingerprint, db=None):
    if db is None:
        with conn() as c:
            return _replay(key, fingerprint, c)
    saved = one("legacy_confirmation", key, db, False)
    if not saved:
        return None
    if saved["request"] != fingerprint:
        raise Problem("确认号已用于另一份稿件或参数。请重新审阅后明确重做。", 409)
    return _result(saved, db)


def _room(pid, count, db):
    active = sum(j["status"] in ("running", "queued") for j in many("job", pid, db))
    if active + count > 120:
        raise Problem("任务过多，请等当前任务完成再试。")


def _persist(kind, plans, approval, render, key, fingerprint):
    from . import jobs
    pid = plans[0]["project"]
    with conn(True) as db:
        known = _replay(key, fingerprint, db)
        if known is not None:
            return known
        p = _product(pid, db)
        _room(pid, len(plans) if render else 0, db)
        tasks = []
        for plan in plans:
            if product_ref(p, plan["mode"]) != plan["product_ref"]:
                raise Problem("商品资料已变更，请重新核对。", 409)
            if kind == "single":
                stored = one("plan", plan["id"], db)
                if _plan_digest(stored) != _plan_digest(plan):
                    raise Problem("脚本已有变化，请刷新并重新确认。", 409)
            else:
                save("plan", {k:v for k,v in plan.items()
                              if k not in ("legacy_snapshot", "legacy_confirmation")}, db)
            if render:
                if _snapshot(plan, db)[0] != plan["legacy_snapshot"]:
                    raise Problem("素材或商品资料已变动，请重新审阅。", 409)
                tasks.append(_job(plan, key, db))
        record = save("legacy_confirmation", dict(
            id=key, project=pid, kind=kind, request=fingerprint, approval=approval,
            plans={p["mode"]: p for p in plans}, jobs=[j["id"] for j in tasks]), db)
        result = _result(record, db)
    for task in tasks:
        jobs._main.put(task["id"])
    return result


def submit(plan, raw):
    from . import planning
    if raw.get("confirmed") is not True:
        raise Problem("请先审阅脚本与素材。")
    if type(raw.get("version")) is not int or raw["version"] != plan["version"]:
        raise Problem("脚本有变动，请重新确认。", 409)
    key, signature = _identity(plan["project"], "single", (plan["id"], plan["version"]), raw)
    existing = _replay(key, signature)
    if existing is not None:
        return existing
    plan = deepcopy(plan)
    checks = planning.issues(plan)
    if checks["block"]:
        raise Problem("、".join(checks["block"]))
    approval = _seal(plan, raw, key)
    return _persist("single", [plan], {plan["mode"]: approval}, True, key, signature)


def confirm_pair(pid, raw):
    from . import planning
    render = raw.get("render") is True
    if render and raw.get("confirmed") is not True:
        raise Problem("请先确认两版分镜。")
    pair = raw.get("pair")
    if not isinstance(pair, dict) or any(not isinstance(pair.get(m), dict) for m in MODES):
        raise Problem("请先预览两版分镜。")
    preview_id = safeid(pair["store"].get("legacy_preview"))
    key, signature = _identity(pid, "pair", (preview_id, render), raw)
    cached = _replay(key, signature)
    if cached is not None:
        return cached
    base = one("legacy_preview", preview_id)
    if base["project"] != pid or base["settings"] != raw.get("settings", {}):
        raise Problem("原选材范围、商品或预览参数已变更，请重新预览。")
    p = _product(pid)
    plans, approvals, pair_id = [], {}, uid()
    for mode in MODES:
        source, posted = base["plans"][mode], pair[mode]
        if any(posted.get(k) != source[k] for k in ("project", "mode", "id", "legacy_preview")):
            raise Problem("两版商品、渠道或预览不匹配，请重新预览。")
        if not isinstance(posted.get("clips"), list):
            raise Problem("两版都需要镜头。")
        saved = planning.edit_plan(source, posted)
        saved.update(pair_id=pair_id, id=uid())
        checks = planning.issues(saved, p)
        if render and checks["block"]:
            raise Problem(MODES[mode] + " · " + "、".join(checks["block"]))
        if render:
            approvals[mode] = _seal(saved, raw, key, pair=True)
        plans.append(saved)
    return _persist("pair", plans, approvals, render, key, signature)


def retry(jid, raw):
    """One successor per failed job. A second click returns the same successor."""
    from . import jobs
    if raw.get("confirmed") is not True:
        raise Problem("请明确确认重试失败的这一版。")
    with conn(True) as db:
        previous = one("job", jid, db)
        if previous.get("retry_id"):
            return jobs.public(one("job", previous["retry_id"], db))
        if previous["status"] not in ("error", "cancelled") or not previous.get("legacy_confirm"):
            raise Problem("只能重试失败或取消的本机单品合成任务。", 409)
        key = previous["legacy_confirm"]
        saved = one("legacy_confirmation", key, db)
        plan = saved["plans"][previous["mode"]]
        current = one("plan", plan["id"], db)
        if _plan_digest(plan) != _plan_digest(current):
            raise Problem("旧稿已被修改，请打开新版本重新确认。", 409)
        validate(plan, db)
        _room(plan["project"], 1, db)
        task = _job(plan, key, db, jid)
        previous["retry_id"] = task["id"]
        save("job", previous, db)
    jobs._main.put(task["id"])
    return jobs.public(task)

