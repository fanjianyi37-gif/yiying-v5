"""Real API, local FFmpeg and synthetic approvals only. No people, posts, network or AI.

The first six built-in garment illustrations serve as stand-ins, in throwaway
projects with invented SKU and sale conditions. These outputs are test data.
Run pytest with -s to retain the JSON lines prefixed 'YY_PRODUCT '.
"""
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO
import json
import queue
import subprocess
import zipfile

from fastapi.testclient import TestClient
import pytest
from studio import api, core, jobs, media, render, release, intelligence, phone, sound

OPTIONS = dict(voice="none", music="none", resolution="720", style="plain")


def _log(action, **data):
    print("YY_PRODUCT " + json.dumps({"动作": action, **data}, ensure_ascii=False))


def _ok(response):
    assert response.status_code == 200, response.text[:340]
    return response.json()


def _denied(action, response, code=409):
    assert response.status_code == code, (action, response.status_code, response.content[:200])
    _log(action, HTTP=code, 理由=response.json()["error"])


def _binding(**overrides):
    today=date.today()
    return dict(dict(confirmed=True, color="雾蓝", sku="EX27", price_scope="单件",
                     price_channel="both", valid_from=(today-timedelta(days=1)).isoformat(),
                     valid_until=(today+timedelta(days=14)).isoformat()), **overrides)


@pytest.fixture
def client(tmp_path, monkeypatch):
    # No lifespan seed or daemon. Process jobs one at a time to control exactly
    # when a price changes or a derivative is taken offline.
    for key, folder in {"HOME":"", "MEDIA":"media", "OUTPUT":"exports", "TEMP":"tmp"}.items():
        dst = tmp_path/folder
        dst.mkdir(exist_ok=True)
        for mod in (api, core, jobs, media, render, release, intelligence, phone, sound):
            if hasattr(mod,key):
                monkeypatch.setattr(mod,key,dst)
    for mod in (core,api):
        monkeypatch.setattr(mod,"DB",tmp_path/"studio.sqlite3")
    monkeypatch.setattr(jobs, "_main", queue.Queue())
    monkeypatch.setattr(jobs, "_image", queue.Queue())
    monkeypatch.setattr(intelligence, "ready", lambda: False)
    monkeypatch.setattr(intelligence, "chat", lambda *a, **k: pytest.fail("不调用模型"))
    core.setup()
    app=TestClient(api.app, base_url="http://127.0.0.1:18630", headers={"X-Yiying":"studio"})
    try:
        assert core.DB.parent == tmp_path and not core.many("project")
        yield app
    finally:
        app.close()


def _seed(client, binding=None, count=6):
    payload={"name":"雾蓝衬衫", "city":"杭州", "price":"219元", "sizes":"M码袖长60cm；L码袖长62cm",
             "facts":"尖领、浅色纽扣、胸前贴袋、弧形下摆"}
    if binding:
        payload["sale_binding"]=binding
    p = _ok(client.post("/api/projects",json=payload))
    assert not p.get("sample") and not p.get("demo")
    pics=sorted((core.ROOT/"demo").glob("*.png"))[:count]
    assert len(pics)==count
    kinds=("front","detail","side","cuff","display","look")
    for pic,kind in zip(pics,kinds):
        result=_ok(client.post("/api/import/"+p["id"], files={"file":(pic.name,pic.read_bytes(),"image/png")},
                               data={"analyze":"false"}))
        assert not result["job"] and not result["duplicate"]
        _ok(client.put("/api/assets/"+result["asset"]["id"],json=dict(kind=kind,description=pic.stem[3:])))
    _log("临时空库建测试品", 商品编号=p["id"], 绑定=p.get("sale_binding"), 素材=[x.name for x in pics])
    return p


def _single(client,pid,text="雾蓝衬衫，售价219元。再看看领口。"):
    path = "/api/plans/"+pid+"/store"
    draft_id = _ok(client.post(path,json={"kind":"copy","copy":text}))["ids"][0]
    return _ok(client.put("/api/plan/"+draft_id,json={"version":1,"options":OPTIONS}))


def _submit(client,d):
    checks = _ok(client.post("/api/check/"+d["id"],json=d))
    body=dict(confirmed=True,confirm_id=core.uid(),version=d["version"],review=checks["review"])
    return client.post("/api/render/"+d["id"],json=body)


def _pair(client,pid):
    result = _ok(client.post("/api/pair/"+pid+"/preview",json={}))["pair"]
    pair={}
    for mode,g in result.items():
        assert not g["issues"]["block"],g["issues"]
        pair[mode]=g["plan"]
        pair[mode]["options"].update(OPTIONS)
        pair[mode]["caption"]="雾蓝衬衫，售价219元。"+("带上常穿的裤子到店试。" if mode=="store" else "选码先看实测。")
    return dict(pair=pair,settings={},render=True,confirmed=True,confirm_id=core.uid(),
                review={k:v["issues"]["review"] for k,v in result.items()})


def _run(client,job):
    jobs.process(job)
    task=_ok(client.get("/api/jobs/"+job))
    assert task["status"]=="done",task
    rid=task["result"]["render"]
    state=_ok(client.get("/api/state",params=dict(project=task["project"],mode=task["mode"])))
    r=next(x for x in state["renders"] if x["id"]==rid)
    _log("队列完成", 任务=job, 渠道=task["mode"], 成片编号=rid, 秒=r["duration"], 镜数=len(r["segments"]))
    return r


def _endpoint(r,method):
    return "/api/handoff/"+r["project"]+"/"+r["id"]+"/"+method


def _handoff(client,r,action,**data):
    return client.post(_endpoint(r,action),json={"seal":r["handoff"]["seal"],**data})


def _file(client,r,key="package",**changes):
    auth=dict(project=r["project"],seal=r["handoff"]["seal"],download="true")
    return client.get("/export/"+r["id"]+"/"+key,params={**auth,**changes})


def _review(client,r, expect_allowed):
    inspection=_ok(_handoff(client,r,"inspect"))
    checks={k:True for k in inspection["status"]["checks"]}
    assert inspection["claims"] and not any(row["status"]!="已核" for row in inspection["claims"])
    assert any(row["attribute"]=="价格" and row["sku"]=="EX27" for row in inspection["claims"])
    marks=[round((seg["start_sec"]+seg["end_sec"])/2,3) for seg in r["segments"]]
    body={"reviewer":"测试模拟核对","checks":checks,"marks":marks}
    _denied("秒点正好落在下个镜头",_handoff(client,r,"approve",**{**body,"marks":[r["segments"][0]["end_sec"],*marks[1:]]}),400)
    _denied("未确认标题",_handoff(client,r,"approve",**{**body,"checks":{**checks,"title":False}}),400)
    status=_ok(_handoff(client,r,"approve",**body))
    second=_ok(_handoff(client,r,"approve",**body))
    assert status==second and status["allowed"] is expect_allowed and status["signed"]
    assert len([x for x in core.many("handoff_log") if x.get("render")==r["id"]])==1
    _log("模拟终审核准并重按", 作品=r["id"], 秒点=marks, 已核=status["signed"], 允许交接=status["allowed"],
         商品陈述=inspection["claims"])


def _archive(client,r):
    info=_ok(_handoff(client,r,"copy"))
    package=_file(client,r)
    assert package.status_code==200,package.content[:100]
    with zipfile.ZipFile(BytesIO(package.content)) as arc:
        assert arc.testzip() is None and len(arc.namelist())==6
        for k,v in render.OUTPUTS.items():
            if k=="package":continue
            response=_file(client,r,k)
            assert response.status_code==200 and arc.read(v)==response.content
        content=arc.read(render.OUTPUTS["copy"]).decode()
        assert "219元" in content and "219元" in info["copy"]
        assert all(r["plan"][key] in info["copy"] for key in ("title","caption","tags"))
        assert "219元" in r["plan"]["caption"]
    video=core.OUTPUT/r["id"]/render.OUTPUTS["movie"]
    probe=json.loads(subprocess.check_output([core.tool("ffprobe"),"-v","error","-count_frames","-show_entries",
        "stream=codec_type,codec_name,width,height,nb_read_frames","-of","json",str(video)],text=True))
    assert {v["codec_type"] for v in probe["streams"]}=={"video","audio"}
    subprocess.run([core.tool("ffmpeg"),"-v","error","-xerror","-nostdin","-threads","2","-i",str(video),
                    "-map","0:v:0","-map","0:a:0","-f","null","-"],check=True,timeout=60)
    hashes=core.one("render",r["id"])["file_hashes"]
    assert sha256(package.content).hexdigest()==hashes["package"]
    _log("六件下载与压缩包一致且音视频完整解码", 渠道=r["mode"], 成片编号=r["id"], 复制=info["copy"],
         校验=hashes, 播放流=probe["streams"])

def test_bound_single_draft_and_handoff(client):
    p=_seed(client,_binding(),3)
    pid=p["id"]
    d=_single(client,pid)
    uri="/api/plan/"+d["id"]
    for field,wrong in (("title","米色衬衫"), ("caption","这条长裤只卖219元。"),
                        ("keywords","这件袖口不会勒手"), ("tags","#完全不透"),
                        ("caption","会员价219元。"), ("caption","M码袖长62厘米。"),
                        ("caption","第一句口播就报了价格。"), ("caption","第一秒报了价格。")):
        prior=d[field]
        d=_ok(client.put(uri,json={"version":d["version"],field:wrong}))
        _denied("单品拒绝 "+field+" "+wrong,_submit(client,d),400)
        d=_ok(client.put(uri,json={"version":d["version"],field:prior}))
        assert not core.many("job")
    d=_ok(client.put(uri,json={"version":d["version"],"caption":"开头第一句就报了衬衫价格，219元。"}))
    checks=_ok(client.post("/api/check/"+d["id"],json=d))
    assert not checks["block"],checks
    d["clips"][0]["text"]="先看这件衬衫的全貌。"
    d=_ok(client.put(uri,json=d))
    _denied("撤报价待核",_submit(client,d),400)
    d=_ok(client.put(uri,json={"version":d["version"],"ack_copy":True}))
    assert not d["review_fields"]
    _denied("已勾核对不能挽救旧报价位置",_submit(client,d),400)
    d=_ok(client.put(uri,json={"version":d["version"],"caption":"这件衬衫售价219元，不含长裤。"}))
    r=_run(client,_ok(_submit(client,d))["id"])
    _denied("复制前尚未看终片",_handoff(client,r,"copy"))
    _denied("待复核时单件下载",_file(client,r,"copy"))
    _denied("待复核时整件下载",_file(client,r))
    assert _file(client,r,"movie",download="false").status_code==200
    _review(client,r,True)
    _archive(client,r)
    _denied("旧封签复制",_handoff(client,r,"copy",seal="stale"))
    _denied("其他商品下取包",_file(client,r,project="unrelated"))
    _denied("无项目和版本取包",client.get("/export/"+r["id"]+"/package"))
    p=_ok(client.put("/api/projects/"+pid,json=dict(version=p["version"],time="13:15")))
    assert _file(client,r).status_code==200
    for price in ("239元","219元"):
        p=_ok(client.put("/api/projects/"+pid,json=dict(version=p["version"],price=price,sale_binding=_binding())))
        _denied("改为"+price+"后仍禁止复用旧包",_file(client,r))
        _denied("改为"+price+"后仍禁止复制旧稿",_handoff(client,r,"copy"))


def test_paired_reject_atomic_retry_and_peer_review(client):
    p=_seed(client,_binding())
    pid=p["id"]
    pair=_pair(client,pid)
    url="/api/pair/"+pid+"/commit"
    for mode,field,wrong in (("store","title","这条长裤售价219元"),("shop","title","深蓝衬衫"),
                             ("store","caption","券后只要219元"),("shop","keywords","袖口绝不勒手"),
                             ("shop","tags","#逆光也看不见内搭"),("shop","caption","L码袖长60厘米")):
        body=deepcopy(pair)
        body["pair"][mode][field]=wrong
        _denied("双剪单侧错误整对退回 "+mode+" "+wrong,client.post(url,json=body),400)
        assert not core.many("plan") and not core.many("job") and not core.many("legacy_confirmation")
    reply=_ok(client.post(url,json=pair))
    again=_ok(client.post(url,json=pair))
    assert reply==again and len(core.many("job"))==2 and len(core.many("plan"))==2
    first,second=(j["id"] for j in reply["jobs"])
    store=_run(client,first)
    assert store["mode"]=="store"
    _review(client,store,False)
    _denied("另一版未完成时不能交接门店版",_file(client,store))
    # Reversible failure of exactly the second branch, without touching the
    # original illustration or another job. Restore the identical derivative.
    job=core.one("job",second)
    late=job["payload"]["plan"]["clips"][0]["asset"]
    local=media.media_path(core.one("asset",late))
    assert local.is_relative_to(core.MEDIA)
    temp=local.with_suffix(".paused")
    local.rename(temp)
    try:
        jobs.process(second)
        failed=core.one("job",second)
        assert failed["status"]=="error" and len(core.many("render"))==1
    finally:
        temp.rename(local)
    _log("电商工作件暂时缺失",任务=second, 结果=failed["status"], 理由=failed["message"])
    uri="/api/jobs/"+second+"/retry"
    new=_ok(client.post(uri,json={"confirmed":True}))
    assert _ok(client.post(uri,json={"confirmed":True}))["id"]==new["id"]
    assert len(core.many("job"))==3
    shop=_run(client,new["id"])
    assert shop["mode"]=="shop" and len(core.many("render"))==2
    _denied("仅门店完成核准不能复制",_handoff(client,store,"copy"))
    _denied("未核电商时不能取门店包",_file(client,store))
    _review(client,shop,True)
    _archive(client,store)
    _archive(client,shop)
    partner=core.OUTPUT/shop["id"]/render.OUTPUTS["sub"]
    original=partner.read_bytes()
    try:
        partner.write_bytes(original+b"\nwrong")
        _denied("电商字幕变化时门店停止复制",_handoff(client,store,"copy"))
        _denied("电商字幕变化时门店停止下载",_file(client,store))
    finally:
        partner.write_bytes(original)
    assert _file(client,store).status_code==200
    aid=shop["plan"]["clips"][0]["asset"]
    _ok(client.put("/api/assets/"+aid,json={"enabled":False}))
    _denied("撤片段后停止整包",_file(client,store))
    _denied("撤片段后停止另一版复制",_handoff(client,shop,"copy"))
    _ok(client.put("/api/assets/"+aid,json={"enabled":True}))
    _denied("重新启用不能复活旧核准",_file(client,shop))


def test_coupon_channel_and_changed_while_queued(client):
    binding=_binding(price_scope="券后",price_channel="store")
    p=_seed(client,binding,3)
    pid=p["id"]
    d=_single(client,pid)
    _denied("券后价省略条件",_submit(client,d),400)
    offer=_single(client,pid,"这件衬衫券后219元。再看看领口。")
    task=_ok(_submit(client,offer))
    for value in ("249元","219元"):
        p=_ok(client.put("/api/projects/"+pid,json=dict(version=p["version"],price=value,sale_binding=binding)))
    jobs.process(task["id"])
    failed=_ok(client.get("/api/jobs/"+task["id"]))
    assert failed["status"]=="error" and not core.many("render")
    _log("排队时改价再改回",任务=task["id"],结果=failed["status"],理由=failed["message"])
    _denied("报价版本已变不能复试",client.post("/api/jobs/"+task["id"]+"/retry",json={"confirmed":True}))
    pair=_pair(client,pid)
    for row in pair["pair"].values():
        row["caption"]="雾蓝衬衫券后219元。"
    _denied("门店限定价不能跨到电商",client.post("/api/pair/"+pid+"/commit",json=pair),400)
    assert len(core.many("job"))==1 and not core.many("render")

