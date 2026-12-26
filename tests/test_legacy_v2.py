"""单品真实本地 API、确认持久化与导出保护。全部数据位于 pytest 临时库。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
import json
import os
import queue
import subprocess
import sys
import zipfile

from PIL import Image
from fastapi.testclient import TestClient
import pytest

from studio import api, apparel, core, intelligence, jobs, legacy, media, metrics, phone, planning, release, render, sound


@pytest.fixture
def app(tmp_path, monkeypatch):
    for attr, part in [("HOME", ""), ("MEDIA", "media"), ("OUTPUT", "exports"), ("TEMP", "tmp")]:
        folder = tmp_path / part
        folder.mkdir(exist_ok=True)
        for module in [api, core, jobs, media, intelligence, release, render, sound, phone]:
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, folder)
    monkeypatch.setattr(core, "DB", tmp_path / "studio.sqlite3")
    monkeypatch.setattr(media, "seed", lambda: None)
    monkeypatch.setattr(jobs, "start", lambda: None)
    monkeypatch.setattr(jobs, "_main", queue.Queue())
    monkeypatch.setattr(jobs, "_image", queue.Queue())
    monkeypatch.setattr(intelligence, "ready", lambda: False)
    monkeypatch.setattr(intelligence, "chat", lambda *a, **k: pytest.fail("不调用模型"))
    with TestClient(api.app, base_url="http://127.0.0.1:18628",
                    headers={"X-Yiying": "studio"}) as client:
        yield client


def log(tag, **values):
    # Useful both as pytest output and a transportable manual audit transcript.
    print(json.dumps({"case": tag, **values}, ensure_ascii=False, sort_keys=True))


def ok(resp):
    assert resp.status_code == 200, resp.text[:230]
    return resp.json()


def sample(app, count=3, locked=True):
    p = ok(app.post("/api/projects", json=dict(name="青色上衣", city="杭州", price="199元")))
    rows = []
    for i, kind in enumerate(["front", "side", "detail", "cuff", "look"][:count]):
        b = BytesIO()
        Image.new("RGB", (190, 285), (22, 75 + i*25, 126)).save(b, "PNG")
        a = ok(app.post("/api/import/" + p["id"], files={"file": (f"{i}.png", b.getvalue())}))["asset"]
        if locked:
            a = ok(app.put("/api/assets/" + a["id"], json={"kind": kind, "description": "近看领口" if i == 2 else ""}))
        rows.append(a)
    return p, rows


def make(app, pid, text="先看正面。再看领口。", **kwargs):
    ids = ok(app.post("/api/plans/" + pid + "/store",
                      json=dict(kind="copy", copy=text, **kwargs)))["ids"]
    p = core.one("plan", ids[0])
    return ok(app.put("/api/plan/" + p["id"],
                      json=dict(version=p["version"], options=dict(p["options"], voice="none", music="none"))))


def approval(app, plan, token=None):
    check = ok(app.post("/api/check/" + plan["id"], json=plan))
    return dict(confirmed=True, version=plan["version"], confirm_id=token or core.uid(), review=check["review"])


def pair(app, pid, settings=None):
    settings = settings or {}
    preview = ok(app.post("/api/pair/" + pid + "/preview", json=settings))["pair"]
    values = {m: row["plan"] for m, row in preview.items()}
    for v in values.values():
        v["options"].update(voice="none", music="none")
        # an explicit change to the approved interval requires a new clip review
    return dict(settings=settings, pair=values, render=True, confirmed=True, confirm_id=core.uid(),
                review={m: row["issues"]["review"] for m, row in preview.items()})


def send_pair(app, pid, body):
    return app.post("/api/pair/" + pid + "/commit", json=body)


def test_stale_project_two_windows_and_relevant_versions(app):
    p, _ = sample(app)
    path = "/api/projects/" + p["id"]
    draft = make(app, p["id"])
    old_ref = draft["product_ref"]
    fresh = ok(app.put(path, json={**p, "price": "239元"}))
    stale = app.put(path, json={**p, "city": "宁波"})
    assert stale.status_code == 409
    assert app.put(path, json={"price": "99元"}).status_code == 409
    assert core.one("project", p["id"])["price"] == "239元"
    assert planning.issues(draft)["profile_stale"]
    restored = ok(app.put(path, json={**fresh, "price": "199元"}))
    assert legacy.product_ref(restored, "store") != old_ref
    updated = ok(app.put("/api/plan/" + draft["id"], json={
        "version": draft["version"], "ack_profile": True, "profile_version": restored["version"]}))
    assert not planning.issues(updated)["block"]
    unchanged = ok(app.put(path, json={**restored, "time": "12:15", "style": "自然"}))
    assert legacy.product_ref(unchanged, "store") == updated["product_ref"]
    log("B15", old_price=p["price"], current_price=fresh["price"], stale=stale.json(), versions=[p["version"], fresh["version"], restored["version"]])


def test_scope_and_stale_material_review(app):
    p, rows = sample(app)
    draft = make(app, p["id"], assets=[rows[0]["id"]])
    virtual = deepcopy(draft)
    virtual["source_scope"].append(rows[-1]["id"])
    virtual["clips"][0].update(asset=rows[-1]["id"], expected="detail")
    v = app.put("/api/plan/" + draft["id"], json=virtual)
    assert v.status_code == 400 and "初" in v.text
    proof = approval(app, draft)
    proof["review"][0]["text"] = "偷换"
    r = app.post("/api/render/" + draft["id"], json=proof)
    assert r.status_code == 409
    old = approval(app, draft)
    ok(app.put("/api/assets/" + rows[0]["id"], json={"description": "已重标"}))
    r = app.post("/api/render/" + draft["id"], json=old)
    assert r.status_code == 409 and not jobs.running(p["id"])
    log("B06", outside=v.json(), relabel=r.json())


def test_week_and_edit_tail_remain_locked(app, monkeypatch):
    p, _ = sample(app)
    for mode in ("store", "shop"):
        p = legacy.update_project(p["id"], {mode+"_cta": "谢谢你听我们的故事。", "version": p["version"]})
        for n in range(6):
            metrics.store_all([dict(date=(date.today()-timedelta(days=n % 3 + (7 if n > 2 else 0))).isoformat(),
                 source_id=f"{mode}{n}", title="模拟", views=1000, leads=5 if n < 3 else 30, clicks=5 if n < 3 else 30, topic="一衣两看")],
                 p["id"],mode,"手工")
        weeks = planning.build(p["id"], mode, {"kind": "week"})
        assert all(d["clips"][-1]["text"] == "谢谢你听我们的故事。" for d in weeks)
        log("B05", mode=mode, tails=[d["clips"][-1]["text"] for d in weeks], reasons=[d["reason"] for d in weeks[:2]])
    own = make(app, p["id"], text="我们还在店里刷墙。谢谢你听我们的故事。")
    variant = deepcopy(own)
    variant["clips"][-1]["text"] = "来店问尺码。"
    legacy.preserve_director(own, variant)
    assert variant["clips"][-1]["text"] == "谢谢你听我们的故事。"


def test_auto_and_retained_manual_materials(app):
    p, _ = sample(app)
    draft = make(app, p["id"], "第一句旧稿。第二句。")
    url = "/api/plan/" + draft["id"]
    edited = deepcopy(draft)
    edited["clips"][0]["text"] = "看看衣领。"
    new = ok(app.put(url, json=edited))
    assert all("看看衣领" in new[f] and "第一句旧稿" not in new[f] for f in ("title", "caption"))
    manual = ok(app.put(url, json={"version": new["version"], "caption": "特别说明。", "tags": "#青色"}))
    manual["clips"][0]["text"] = "再看第一排。"
    pending = ok(app.put(url, json=manual))
    assert pending["caption"] == "特别说明。" and sorted(pending["review_fields"]) == ["caption", "tags"]
    refused = app.post("/api/render/" + draft["id"], json=approval(app, pending))
    assert refused.status_code == 400 and not jobs.running(p["id"])
    ack = ok(app.put(url, json={"version": pending["version"], "ack_copy": True}))
    assert not planning.issues(ack)["block"] and ack["caption"] == "特别说明。"
    log("B09", before=draft["title"], after=new["title"], pending=pending["review_fields"], reject=refused.json(), after_ack=ack["caption"])


def test_stationary_and_static_video_cannot_stand_for_motion(app):
    p, _ = sample(app, count=1)
    still = make(app, p["id"], "请抬起手，给大家看袖口。")
    rejected = app.post("/api/render/" + still["id"], json=approval(app, still))
    assert rejected.status_code == 400 and "照片" in rejected.text
    f = core.HOME / "抬手.mp4"
    media.ff("-f","lavfi","-i","color=c=blue:s=320x480:d=3:r=25","-c:v","libx264","-pix_fmt","yuv420p",f)
    a = media.ingest(p["id"], f, f.name)[0]
    draft = make(app, p["id"], "现在转个身。", assets=[a["id"]])
    still_video = app.post("/api/render/" + draft["id"], json=approval(app, draft))
    assert still_video.status_code == 400 and "连续动作" in still_video.text and not core.many("job")
    log("B07", still=rejected.json(), frozen_movie=still_video.json())


def test_mixed_review_and_legacy_fallback(app):
    p, rows = sample(app, locked=False)
    d = make(app, p["id"])
    uri = "/api/render/" + d["id"]
    old = app.post(uri, json={"confirmed": True, "version": d["version"]})
    assert old.status_code == 409
    bad = approval(app, d)
    bad["review"].reverse()
    assert app.post(uri, json=bad).status_code == 409
    assert not core.many("job")
    pid, _ = sample(app)
    d = make(app, pid["id"])
    old_request = {"confirmed": True, "version": d["version"]}
    ids = [ok(app.post("/api/render/" + d["id"], json=old_request))["id"] for _ in range(2)]
    assert ids[0] == ids[1]
    log("compat", unconfirmed=old.json(), locked_same_id=ids)


def test_pair_transaction_and_concurrent_duplicates(app):
    p, _ = sample(app)
    pid = p["id"]
    body = pair(app, pid)
    bad = deepcopy(body)
    bad["pair"]["shop"]["clips"][0]["text"] = "售价299元。"
    assert send_pair(app, pid, bad).status_code == 400
    assert not core.many("plan") and not core.many("job")
    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(lambda _: ok(send_pair(app, pid, body)), range(6)))
    ids = [[t["id"] for t in x["jobs"]] for x in replies]
    assert len(set(tuple(x) for x in ids)) == 1
    assert jobs._main.qsize() == len(core.many("job")) == len(core.many("plan")) == 2
    old = deepcopy(body)
    old["pair"]["shop"]["title"] = "有变化的题目"
    assert send_pair(app, pid, old).status_code == 409
    different = ok(send_pair(app, pid, dict(body, confirm_id=core.uid())))
    assert different["ids"] != replies[0]["ids"] and len(core.many("job")) == 4
    log("B11-pair", six_responses=ids, explicit_remake=[t["id"] for t in different["jobs"]])


def test_pair_preview_scope_cannot_be_removed_in_commit(app):
    p, rows = sample(app)
    body = pair(app, p["id"], {"assets": [rows[0]["id"]]})
    body["settings"] = {}
    r = send_pair(app, p["id"], body)
    assert r.status_code == 400 and not core.many("job")
    assert not core.many("plan")
    log("pair-scope", body_change=r.json())


def test_pair_one_failure_retry_deleted_result(app):
    p, _ = sample(app)
    body = pair(app, p["id"])
    reply = ok(send_pair(app, p["id"], body))
    first, second = [j["id"] for j in reply["jobs"]]
    jobs.process(first)
    completed = core.one("job", first)
    assert completed["status"] == "done", completed
    rid = completed["result"]["render"]
    # Simulate a missing derivative before the other branch starts; restore identical bytes.
    target = core.one("job", second)["payload"]["plan"]["clips"][0]["asset"]
    f = media.media_path(core.one("asset", target))
    hidden = f.with_suffix(".hidden")
    f.rename(hidden)
    try:
        jobs.process(second)
        assert core.one("job", second)["status"] == "error"
    finally:
        hidden.rename(f)
    retry = "/api/jobs/" + second + "/retry"
    follow = ok(app.post(retry, json={"confirmed": True}))
    assert ok(app.post(retry, json={"confirmed": True}))["id"] == follow["id"]
    jobs.process(follow["id"])
    actual = core.one("job", follow["id"])
    assert actual["status"] == "done", actual
    assert len(core.many("render")) == 2 and len(core.many("job")) == 3
    assert core.one("job", first)["result"]["render"] == rid
    ok(app.delete("/api/renders/" + rid))
    replay = ok(send_pair(app, p["id"], body))
    assert replay["jobs"][0]["status"] == "deleted" and "result" not in replay["jobs"][0]
    assert len(core.many("job")) == 3 and len(core.many("render")) == 1
    assert app.get("/export/" + rid + "/movie").status_code != 200
    log("B11-one-retry", completed=completed, failed=core.one("job", second), retried=actual, replay=replay)


def test_single_process_restart_actual_download_and_revocation(app):
    p, rows = sample(app)
    today = date.today()
    p = legacy.update_project(p["id"], dict(
        version=p["version"],
        sale_binding=dict(confirmed=True, color="青", sku="CB78", price_channel="store",
                          price_scope="单件", valid_from=today.isoformat(),
                          valid_until=(today+timedelta(days=7)).isoformat())))
    d = make(app, p["id"], "先看正面。", assets=[rows[0]["id"]])
    action = approval(app, d)
    uri = "/api/render/" + d["id"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        replies = list(pool.map(lambda _: ok(app.post(uri, json=action)), range(4)))
    assert len({r["id"] for r in replies}) == 1 and len(core.many("job")) == 1
    job = replies[0]["id"]
    # A fresh Python process opens the same temporary DB, no shared Python objects.
    script = """import json,sys
from studio import core,legacy,jobs
a=json.load(sys.stdin)
core.setup()
j=legacy.submit(core.one('plan',a['id']),a['raw'])
assert not jobs._main.qsize()
print(json.dumps(j))
"""
    def restart():
        out = subprocess.run([sys.executable, "-B", "-c", script], cwd=core.ROOT, text=True,
                            env={**os.environ,"YIYING_HOME":str(core.HOME),"YIYING_RUNTIME":str(core.HOME/"offline")},
                            input=json.dumps({"id": d["id"], "raw": action}), capture_output=True, check=True)
        return json.loads(out.stdout)
    assert restart()["id"] == job
    jobs.process(job)
    result = restart()
    assert result["status"] == "done" and result["id"] == job, result
    rid = result["result"]["render"]
    # V3: a done job may be previewed. Reopening it can never imply final approval.
    url = "/export/" + rid + "/package"
    assert app.get(url).status_code == 409
    state = ok(app.get("/api/state", params=dict(project=p["id"], mode="store")))
    r = next(item for item in state["renders"] if item["id"] == rid)
    handoff = r["handoff"]
    assert not handoff["signed"] and not handoff["allowed"] and not handoff["demo"]
    params = dict(download="true", project=p["id"], seal=handoff["seal"])
    assert app.get(url, params=params).status_code == 409
    assert app.get("/export/" + rid + "/movie").status_code == 200
    body = dict(seal=handoff["seal"], reviewer="模拟重开复核",
                checks={k: True for k in handoff["checks"]},
                marks=[(s["start_sec"]+s["end_sec"])/2 for s in r["segments"]])
    approved = ok(app.post("/api/handoff/" + p["id"] + "/" + rid + "/approve", json=body))
    assert approved["allowed"] and approved["signed"] and restart()["id"] == job
    assert app.get(url).status_code == 409
    pack = app.get(url, params=params)
    assert pack.status_code == 200
    with zipfile.ZipFile(BytesIO(pack.content)) as z:
        assert not z.testzip()
        assert "先看正面" in z.read("发布文案.txt").decode()
        assert z.read("成片.mp4") == app.get("/export/" + rid + "/movie").content
    # An unrelated time change does not invalidate media. A new price does.
    p = legacy.update_project(p["id"], {"time":"09:15","version":p["version"]})
    assert app.get("/export/" + rid + "/movie").status_code == 200
    assert app.get(url, params=params).content == pack.content
    legacy.update_project(p["id"], {"price":"239元","version":p["version"]})
    assert app.get(url, params=params).status_code == 409
    assert app.get("/export/" + rid + "/movie").status_code == 409
    assert app.post("/api/renders/" + rid + "/clone", json={}).status_code == 409
    ok(app.delete("/api/renders/" + rid))
    after = restart()
    assert after["status"] == "deleted" and "result" not in after and not core.many("render")
    log("B11-single-restart", before=replies, done=result, after_delete=after)


def test_authorization_revoked_while_rendering(app,monkeypatch):
    p, rows = sample(app)
    d = make(app, p["id"], "先看正面。", assets=[rows[0]["id"]])
    original_cover = render.make_cover
    def during(*args, **kwargs):
        original_cover(*args, **kwargs)
        media.update_asset(core.one("asset", rows[0]["id"]), {"enabled":False})
    monkeypatch.setattr(render,"make_cover",during)
    j = ok(app.post("/api/render/"+d["id"], json=approval(app,d)))
    jobs.process(j["id"])
    result=core.one("job",j["id"])
    assert result["status"]=="error" and not core.many("render") and not list(core.OUTPUT.iterdir())
    log("B17-midway",job=result)


def test_relabel_same_photo_cannot_reuse_old_confirmation(app):
    p, rows = sample(app)
    d = make(app, p["id"], "先看正面。", assets=[rows[0]["id"]])
    body = approval(app,d)
    a = core.one("asset", rows[0]["id"])
    media.update_asset(a, {"enabled":False})
    media.update_asset(core.one("asset", a["id"]), {"enabled":True})
    response = app.post("/api/render/"+d["id"], json=body)
    assert response.status_code == 409 and not core.many("job")
    log("B17-disable-and-reenable",response=response.json())

