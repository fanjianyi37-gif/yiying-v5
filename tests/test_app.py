"""Local-only acceptance tests. No real Wi-Fi or external AI services."""
from __future__ import annotations
from copy import deepcopy
from datetime import date
import io
import queue
import time
import httpx
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from studio import api, apparel, core, intelligence, jobs, media, phone, render, sound

@pytest.fixture
def app(tmp_path,monkeypatch):
    for attr,path in {"HOME":tmp_path,"MEDIA":tmp_path/"assets","OUTPUT":tmp_path/"exports","TEMP":tmp_path/"tmp"}.items():
        path.mkdir(exist_ok=True)
        for mod in (core,api,media,jobs,phone,intelligence,render,sound):
            if hasattr(mod,attr):monkeypatch.setattr(mod,attr,path)
    monkeypatch.setattr(core,"DB",tmp_path/"test.sqlite3")
    monkeypatch.setattr(media,"seed",lambda:None)
    monkeypatch.setattr(jobs,"start",lambda:None)
    monkeypatch.setattr(jobs,"_main",queue.Queue())
    monkeypatch.setattr(jobs,"_image",queue.Queue())
    monkeypatch.setattr(intelligence,"ready",lambda:False)
    monkeypatch.setattr(intelligence.local,"open",lambda *a,**k:pytest.fail("禁止模型请求"))
    monkeypatch.setattr(phone,"local_address",lambda:"127.0.0.1")
    with TestClient(api.app,base_url="http://127.0.0.1:18627",headers={"X-Yiying":"studio"}) as web:
        yield web

def image(n):
    b=io.BytesIO()
    Image.new("RGB",(250,340),(15,n*18,212)).save(b,"PNG")
    return ("sample.png",b.getvalue(),"image/png")

def item(app,name="蓝衬衫",count=3):
    r=app.post("/api/projects",json={"name":name,"price":"1299元","city":"杭州"})
    assert r.status_code==200,r.text
    pid=r.json()["id"]
    for i,key in enumerate(("front","detail","side","cuff","look")[:count]):
        r=app.post("/api/import/"+pid,files={"file":image(i)})
        assert r.status_code==200,r.text
        r=app.put("/api/assets/"+r.json()["asset"]["id"],json={"kind":key,"description":"领口近景" if key=="detail" else ""})
        assert r.status_code==200,r.text
    return pid

def state(app,pid,mode="store"):
    r=app.get("/api/state",params={"project":pid,"mode":mode})
    assert r.status_code==200,r.text
    return r.json()

def preview(app,pid,settings=None):
    r=app.post(f"/api/pair/{pid}/preview",json=settings or {})
    assert r.status_code==200,r.text
    return {"settings":settings or {},"pair":{k:v["plan"] for k,v in r.json()["pair"].items()}}

def test_approval_and_draft_transaction(app):
    pid=item(app,count=5)
    payload=preview(app,pid)
    assert not state(app,pid)["plans"]
    s,t=payload["pair"].values()
    assert s["clips"][0]["kind"]=="front" and t["clips"][0]["kind"]=="detail"
    assert s["caption"].count("蓝衬衫")==1 and t["caption"].count("蓝衬衫")==1
    assert "杭州" in s["caption"] and "杭州" not in t["caption"]
    url=f"/api/pair/{pid}/commit"
    for yes in (False,"false",1,None):
        assert app.post(url,json=dict(payload,render=True,confirmed=yes)).status_code==400
    t["clips"][0]["text"]="到手价299元"
    r=app.post(url,json=dict(payload,render=True,confirmed=True))
    assert r.status_code==400 and "299" in r.text
    assert not core.many("plan") and not core.many("job")
    # Unapproved drafts allow correction of the error before export.
    r=app.post(url,json=payload)
    assert r.status_code==200 and not r.json()["jobs"]
    s,t=(state(app,pid,m)["plans"][0] for m in ("store","shop"))
    assert s["pair_id"]==t["pair_id"] and s["id"]!=t["id"]
    r=app.post("/api/render/"+t["id"],json={"confirmed":True,"version":1})
    assert r.status_code==400 and not core.many("job")

def test_two_jobs_commit_and_cancel(app):
    pid=item(app)
    payload=preview(app,pid)
    r=app.post(f"/api/pair/{pid}/commit",json=dict(payload,render=True,confirmed=True))
    assert r.status_code==200,r.text
    tasks=r.json()["jobs"]
    assert [x["mode"] for x in tasks]==["store","shop"]
    assert all("payload" not in x and x["status"]=="queued" for x in tasks)
    assert jobs._main.qsize()==2
    for j in tasks:
        assert app.post("/api/jobs/"+j["id"]+"/cancel").json()["status"]=="cancelled"
    assert not jobs.running(pid)

def test_sku_channel_selection_guards(app):
    pid=item(app);other=item(app,"灰西装")
    url=f"/api/pair/{pid}/commit"
    a=state(app,pid)["assets"]
    payload=preview(app,pid,{"assets":[a[0]["id"],a[1]["id"]]})
    for bad in [a[2]["id"],state(app,other)["assets"][0]["id"]]:
        mixed=deepcopy(payload)
        mixed["pair"]["shop"]["clips"][0]["asset"]=bad
        assert app.post(url,json=mixed).status_code==400
    swapped=deepcopy(payload)
    swapped["pair"]["shop"]=swapped["pair"]["store"]
    assert app.post(url,json=swapped).status_code==400
    assert app.put("/api/assets/"+a[0]["id"],json={"enabled":False}).status_code==200
    assert app.post(url,json=payload).status_code==400
    assert not core.many("plan")

def test_calendar_and_stale_writes(app):
    pid=item(app)
    r=app.post(f"/api/plans/{pid}/store",json={"kind":"week","time":"19:31"})
    assert r.status_code==200 and len(r.json()["ids"])==7
    plan=state(app,pid)["plans"][0];uri="/api/plan/"+plan["id"]
    planned=app.get(f"/api/calendar/{pid}/store").text
    assert planned.count("BEGIN:VEVENT")==7 and planned.count("T193100")==7
    assert "BEGIN:VEVENT" not in app.get(f"/api/calendar/{pid}/shop").text
    assert app.put(uri,json={"title":"新版","version":1}).json()["version"]==2
    assert app.put(uri,json=plan).status_code==409
    exp="/api/render/"+plan["id"]
    assert app.post(exp,json={"version":1,"confirmed":True}).status_code==409
    assert app.post(exp,json={"version":2,"confirmed":"false"}).status_code==400
    assert not core.many("job")

def test_csv_preview_manual_review_and_sandbox(app):
    pid=item(app,count=0)
    file="作品标题,播放量,商品点击,订单数,作品编号\n看细节,2000,25,3,NO-1\n".encode()
    url=f"/api/csv/{pid}/"
    assert app.post(url+"store",files={"file":("ok.csv",file)}).status_code==400
    rows=app.post(url+"shop",files={"file":("ok.csv",file)}).json()["rows"]
    assert len(rows)==1 and not core.many("metric")
    for new in (1,0):
        r=app.post(f"/api/metrics/{pid}/shop",json={"rows":rows,"source":"CSV"})
        assert r.json()["created"]==new
    assert state(app,pid,"shop")["feedback"]["current"]["orders_rate"]==1.5
    assert not state(app,pid)["metrics"]
    assert len(app.post("/api/simulate/shop",json={"scenario":"bounce"}).json()["rows"])==6
    assert len(core.many("metric"))==1

def test_loopback_only_and_preview(app):
    assert app.get("/api/health",headers={"host":"unrelated.invalid"}).status_code==403
    for h in [{"X-Yiying":""},{"Origin":"http://other.invalid"},{"Sec-Fetch-Site":"cross-site"}]:
        assert app.post("/api/projects",headers=h,json={"name":"测试"}).status_code==403
    pid=item(app,count=1)
    r=app.post("/api/import/"+pid,files={"file":image(0)}).json()
    assert r["duplicate"] and len(state(app,pid)["assets"])==1
    assert app.get(r["asset"]["thumbnail"]).content.startswith(b"\xff\xd8")
    assert app.get("/api/state?mode=wrong").status_code==400
    assert app.post(f"/api/plans/{pid}/store",json={"kind":"director"}).status_code==400
    assert not core.many("job")

def test_phone_receiver_on_loopback_only(app):
    pid=item(app,"手机测试衬衫",count=0)
    assert not phone.state()
    result=app.post(f"/api/phone/{pid}").json()
    assert result["url"].startswith("http://127.0.0.1:") and result["qr"].startswith("data:image/png;base64,")
    assert time.time()+880<result["expires"]<=time.time()+900
    server=phone._active["server"]
    with httpx.Client(trust_env=False,timeout=5) as local:
        for _ in range(100):
            if server.started:break
            time.sleep(.02)
        assert server.started
        url=result["url"]
        assert "手机测试衬衫" in local.get(url).text
        assert local.get(url.rsplit("/",1)[0]+"/api/state").status_code==403
        assert local.get(url,headers={"Origin":"http://other.invalid"}).status_code==403
        assert local.post(url,files={"file":image(1)}).status_code==413
        for dup in (False,True):
            request=local.post(url,headers={"X-Yiying":"phone"},files={"file":image(1)})
            assert request.status_code==200 and request.json()["duplicate"] is dup
        assert len(state(app,pid)["assets"])==1
        phone._active["expires"]=time.time()-1
        assert local.get(url).status_code==403
    assert app.delete("/api/phone").status_code==200
    assert server.should_exit and not phone.state()

@pytest.mark.parametrize(("name","key"),[("试穿小西装","coat"),("蓝衬衫","shirt"),("阔腿牛仔裤","pants"),("针织连衣裙","dress"),("春日开衫","knit"),("A-1","general")])
def test_typed_guides_and_overrides(name,key):
    p=core.project_info({"name":name})
    assert apparel.strategy(p)["key"]==key
    assert apparel.strategy(core.project_info({"category":"coat"},p))["key"]=="coat"

