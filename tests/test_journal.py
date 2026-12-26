"""Account ledger tests. Synthetic render records exercise storage, not video quality."""
from PIL import Image
from starlette.datastructures import UploadFile
from studio import accounts,release
import csv
import io
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from studio import core,delivery,journal,metrics,media,render

NOW=datetime(2026,12,20,16,0,0,tzinfo=journal.TZ)
BASE="/api/journal/a"
def at(days=0,seconds=0):
    return (NOW-timedelta(days=days,seconds=seconds)).isoformat()

@pytest.fixture
def db(tmp_path,monkeypatch):
    monkeypatch.setattr(core,"DB",tmp_path/"test.sqlite3")
    monkeypatch.setattr(core,"OUTPUT",tmp_path/"exports")
    monkeypatch.setattr(render,"OUTPUT",core.OUTPUT)
    monkeypatch.setattr(journal,"_now",lambda:NOW)
    core.setup()
    for p in ("a","b","demo"):
        core.save("project",dict(id=p,entity="account",name="同一家店",demo=p=="demo"))
    core.save("project",dict(id="old",name="单品"))
    def verify(plan,db):
        if core.one("project",plan["project"],db).get("revoked"):
            raise core.Problem("已撤权",409)
    monkeypatch.setattr(delivery,"validate",verify)
    # This isolated data-layer fixture uses no actual published content.
    monkeypatch.setattr(release,"verify_for_post",lambda r,c: "test-"+r["file_hashes"]["movie"])
    test=FastAPI()
    test.include_router(journal.router)
    @test.exception_handler(core.Problem)
    async def issue(request,ex):return JSONResponse({"error":str(ex)},ex.code)
    with TestClient(test,base_url="http://127.0.0.1") as client:
        yield client

def movie(rid="r",pid="a",column="story",metric="follows",goal="life",duration=20,entry=None,channel="store",body=None):
    plan=dict(project=pid,version=1)
    if pid!="old":
        plan["account"]=dict(entry_id=entry or "card-"+rid,revision=1,topic="founder",goal=goal,
               column_id=column,column={"story":"主理人日志","day":"门店日常"}.get(column,column),metric=metric,channel=channel)
        proof=core.save("proof",dict(id="p-"+rid,project=pid,sha="img-"+rid,fact="测试事件"+rid,start=0,end=5))
        plan["account"]["proofs"]=[proof["id"]]
    folder=core.OUTPUT/rid
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/"成片.mp4"
    file.write_bytes(body or b"mock, no video verification "+rid.encode())
    return core.save("render",dict(id=rid,title="同名",project=pid,mode=channel,plan=plan,duration=duration,
          file_hashes={"movie":media.checksum(file)},status="ready"))

def register(rid="r",pid="a",no="",platform="抖音",user="001",days=5,**kw):
    payload=dict(render_id=rid,platform=platform,platform_account=user,external_id=no,published_at=at(days))
    payload.update(kw)
    payload.setdefault("seal","test-"+core.one("render",rid).get("file_hashes",{}).get("movie",""))
    return journal.new_post(pid,payload)

def snapshot(p,window=24,time=None,views=1000,**kw):
    due=(datetime.fromisoformat(p["published_at"])+timedelta(hours=window)).isoformat()
    return dict(post_id=p["id"],window=window,as_of=time or due,views=views,basis="report",traffic="organic")|kw

def record(p,**kw):
    return journal.observe(p["project"],{"rows":[snapshot(p,**kw)]})

def picture(seed):
    data=io.BytesIO()
    Image.new("RGB",(64,64),"#"+journal._digest(seed)[:6]).save(data,"PNG")
    data.seek(0)
    return data

def certify(p,row):
    return journal.attach_receipt(p["project"],row["id"],UploadFile(picture(row["id"])),row["version"],p["version"],True,"测试区模拟报告")

def backed(p,**kw):
    result=record(p,**kw)
    row,=result["observations"]
    if row["status"]=="pending":
        row=journal.resolve(p["project"],row["id"],dict(op="accept",version=row["version"],post_version=p["version"],confirmed=True))
    if not p["demo"] and not journal._window_error(p,row):
        certify(p,row)
    return row

def change(p,op,**kw):
    return journal.change_post(p["project"],p["id"],dict(op=op,version=p["version"],**kw))

def csv_file(rows):
    b=io.StringIO()
    csv.writer(b).writerows(rows)
    return {"file":("数据.csv",b.getvalue().encode("utf-8-sig"),"text/csv")}

def test_http_maturity_duplicate_screenshot_and_rebinding(db):
    movie()
    payload=dict(render_id="r",platform="抖音",platform_account="甲",published_at=at(5),seal="test-"+core.one("render","r")["file_hashes"]["movie"])
    p=db.post(BASE+"/posts",json=payload).json()
    assert db.post(BASE+"/posts",json=payload).json()["id"]==p["id"]
    first=snapshot(p,time=at(2),follows=12,avg=8,finish=17)
    assert db.post(BASE+"/observations",json={"rows":[first]}).json()["created"]==1
    url=BASE+"/posts/"+p["id"]
    off=db.post(url,json={"op":"withdraw","version":1}).json()
    assert not db.get(BASE).json()["groups"]
    assert db.post(url,json={"op":"restore","version":1}).status_code==409
    p2=db.post(url,json={"op":"restore","version":off["version"],"external_id":"W-1"}).json()
    assert p2["id"]==p["id"] and p2["external_id"]=="W-1"
    assert len(p2["events"])==3
    second=snapshot(p,views=1200,follows=16)
    assert db.post(BASE+"/observations",json={"rows":[second]}).json()["created"]==1
    assert db.post(BASE+"/observations",json={"rows":[first]}).json()["duplicates"]==1
    assert record(p,time=at(1),views=1100,follows=14)["created"]==1
    result=db.get(BASE).json()
    assert len(result["posts"])==1 and len(result["observations"])==3
    assert result["latest"][p["id"]]["views"]==1200 and result["latest"][p["id"]]["avg"] is None
    assert result["raw_groups"][0]["views"]==1200 and result["raw_groups"][0]["n"]==1
    assert not result["groups"]  # Human data alone cannot guide the next card.
    conflict=db.post(BASE+"/observations",json={"rows":[dict(second,views=1500)]})
    assert conflict.status_code==200 and conflict.json()["pending"]==1
    assert db.get(BASE).json()["latest"][p["id"]]["views"]==1200
    assert len(core.many("journal_obs","a"))==4

def test_same_alias_across_projects_platforms_and_platform_accounts(db):
    movie();movie("s");movie("b","b")
    p=register(no="87")
    for args in [dict(platform="视频号"),dict(user="002")]:
        register(no="87",**args)
    register("b","b","87")
    with pytest.raises(core.Problem):register("s",no="87")
    with pytest.raises(core.Problem):register("r","b")
    with pytest.raises(core.Problem):register(days=6)
    with pytest.raises(core.Problem):register("r","old")
    with pytest.raises(core.Problem):journal.observe("b",dict(rows=[snapshot(p)]))
    with pytest.raises(core.Problem):journal.change_post("b",p["id"],dict(op="withdraw",version=1))
    assert len(journal.review("a")["posts"])==3
    assert len(journal.review("b")["posts"])==1
    q=register("s")
    with pytest.raises(core.Problem):change(q,"bind",external_id="87")
    q=change(q,"bind",external_id="88")
    with pytest.raises(core.Problem):change(q,"bind",external_id="89")

def test_revoke_or_missing_file_cannot_restore_but_history_survives(db):
    movie();p=register();record(p,avg=8)
    core.save("project",dict(core.one("project","a"),revoked=True))
    q=change(p,"withdraw")
    with pytest.raises(core.Problem):change(q,"restore")
    core.save("project",dict(core.one("project","a"),revoked=False))
    (core.OUTPUT/"r"/"成片.mp4").unlink()
    with pytest.raises(core.Problem):change(q,"restore")
    core.remove("render","r")
    r=journal.review("a")
    assert r["observations"][0]["watch_pct"]==40 and not r["groups"]

def test_windows_avg_watch_and_null_versus_zero(db):
    movie();movie("s",duration=40)
    p,q=register(no="x1"),register("s",no="x2")
    for r in [p,q]:backed(r,avg=8,finish=17,leads=14,follows=0)
    record(p,window=72,finish=17)
    at24=journal.review("a",24);at72=journal.review("a",72)
    assert [at24["latest"][i["id"]]["watch_pct"] for i in (p,q)]==[40,20]
    assert at24["groups"][0]["rate"]==0 and at24["groups"][0]["n"]==2
    assert at24["latest"][p["id"]]["finish"]==17
    assert at72["latest"][p["id"]]["leads"] is None and not at72["groups"]
    assert len(at72["excluded"])==2

@pytest.mark.parametrize("days,instant,usable",[(3,at(0,60),False),(3,at(),True),(27,at(),False),(27,at(24),True),(28,at(25),False)])
def test_publication_and_72h_boundaries(db,days,instant,usable):
    movie();p=register(no="x1",days=days);backed(p,window=72,time=instant,follows=8)
    assert bool(journal.review("a",72)["groups"])==usable

def test_timestamp_and_field_validation(db):
    movie()
    for bad in ["2026-12-10","2026-11-03T01:00:00",at(-1),None,True]:
        with pytest.raises(core.Problem):register(published_at=bad)
    p=register()
    for new in [dict(as_of=at(7)),dict(as_of=at(-1)),dict(window=12),dict(views="0",avg=8),
                dict(follows=3.5),dict(saves="-20"),dict(finish=110),dict(demo=True),
                dict(project="b"),dict(platform="错平台"),dict(post_id="fake")]:
        with pytest.raises(core.Problem):
            journal.observe("a",{"rows":[snapshot(p)|new]})
    assert not core.many("journal_obs")
    record(p,time="2026-12-20T08:00:00Z",follows="1,000",avg="8秒",finish="17%")
    assert record(p,time=at(),follows=1000,avg=8,finish=17)["duplicates"]==1

def test_csv_preview_confirmation_unknown_columns_and_atomicity(db):
    movie();movie("b","b");p=register(no="B87");other=register("b","b")
    url=BASE+"/csv"
    assert db.get(BASE+"/template.csv").text.startswith("\ufeff本地投稿号")
    head=["平台","账号","作品编号","统计窗口","统计截至时间","播放量","新增关注","完播率"]
    row=["抖音","001","B87","24h",at(),1000,30,"17%"]
    f=csv_file([head,row])
    result=db.post(url,files=f).json()
    assert result["proposed"]==1 and not core.many("journal_obs")
    # A changed file cannot reuse the previous confirmation.
    assert db.post(url,files=csv_file([head,row[:-1]+["40%"]]),data={"token":result["token"]}).status_code==409
    assert not core.many("journal_obs")
    for bad in [[head+["未知"],row+["?"]],[head+["平台"],row+["快手"]],[head,row,row[:-2]],
                [["本地投稿号"]+head,[p["id"]]+row,[other["id"]]+row]]:
        assert db.post(url,files=csv_file(bad)).status_code==400
        assert not core.many("journal_obs")
    assert db.post(url,files=f,data={"token":result["token"]}).json()["created"]==1
    assert db.post(url,files=f).json()["proposed"]==0
    assert len(core.many("journal_obs"))==1
    assert record(p,time=at(),follows=30,finish=17,basis="unknown",traffic="unknown")["duplicates"]==1
    with pytest.raises(core.Problem):
        journal.observe("a",dict(rows=[snapshot(p,time=at(1)),snapshot(p,time=at(1),views=1010)]))
    assert len(core.many("journal_obs"))==1

def competition(pid="a",count=3,first=30,second=5,views=1000,metric="follows",split=None):
    posts=[]
    for i in range(count*2):
        rid=pid+str(i)
        column="story" if i<count else "day"
        m=split if split and i>=count else metric
        movie(rid,pid,column,m,"learn" if m=="saves" else "life")
        p=register(rid,pid,no="x"+str(i),days=4+7*(i%3))
        backed(p,views=views,**{m:first if i<count else second})
        posts.append(p)
    return posts

@pytest.mark.parametrize("views,n,first,second,split,expect",[
    (1000,3,30,5,None,"story"),(1000,3,5,30,None,"day"),(1000,3,5,5,None,None),
    (1,3,1,0,None,None),(99,3,1,0,None,None),(100,3,1,0,None,"story"),
    (1000,2,30,5,None,None),(1000,3,30,5,"saves",None)])
def test_suggestion_thresholds_and_controls(db,views,n,first,second,split,expect):
    competition(count=n,first=first,second=second,views=views,split=split)
    result=journal.review("a")
    if expect:
        candidate,=result["suggestions"]
        assert candidate["column_id"]==expect and len(candidate["source_ids"])==3
        assert len(candidate["evidence"])==2 and candidate["evidence"][0]["views"]==views*n
        assert len({e["entry_id"] for e in candidate["evidence"][0]["evidence"]})==3
    else:assert not result["suggestions"]

def test_weighted_rate_and_opposing_secondary_no_conversion_claim(db):
    posts=competition(metric="leads")
    for i,p in enumerate(posts):
        backed(p,views=2000 if i==0 else 1000,leads=30 if i<3 else 5,visits=0 if i<3 else 2)
    result=journal.review("a")
    s,=result["suggestions"]
    assert s["evidence"][0]["rate"]==22.5
    assert any("到店数" in x and "零" in x for x in s["warnings"])
    assert "成交" not in s["reason"]
    assert any("低于对照" in x for x in s["warnings"])

def test_recent_secondary_loss_does_not_vanish_in_pooled_rates(db):
    posts=competition(metric="clicks")
    for i,p in enumerate(posts):
        backed(p,clicks=40 if i<3 else 5,orders=6 if i%3==2 else 1)
    s,=journal.review("a")["suggestions"]
    assert any("订单数从 6 降至 1" in w for w in s["warnings"])

def test_candidate_recomputed_and_ignored_client_content(db):
    posts=competition()
    s,=journal.review("a")["suggestions"]
    with core.conn(True) as cx:
        assert journal.suggestion("a",s,cx)==s
        with pytest.raises(core.Problem):journal.suggestion("a",dict(s,topic="fake"),cx)
        with pytest.raises(core.Problem):journal.suggestion("b",s,cx)
    for p in posts[:3]:backed(p,follows=2)
    newer,=journal.review("a")["suggestions"]
    assert newer["column_id"]=="day"
    with core.conn(True) as cx,pytest.raises(core.Problem):
        journal.suggestion("a",s,cx)
    change(posts[4],"withdraw")
    with core.conn(True) as cx,pytest.raises(core.Problem):
        journal.suggestion("a",newer,cx)

def test_repeated_uploads_or_multiple_snapshots_do_not_create_work_samples(db):
    movie();p=register(no="x")
    backed(p,follows=10)
    for i in range(2):record(p,time=at(i),follows=10)
    for i in (6,7):
        q=register(no="z"+str(i),days=i,repeat=True)
        backed(q,follows=12)
    movie("s",entry="card-r")
    backed(register("s",no="y"),follows=10)
    r=journal.review("a")
    assert len(r["observations"])==6 and r["groups"][0]["n"]==1 and len(r["excluded"])==3

def test_exact_same_file_across_cards_only_counts_once_per_channel(db):
    for i in range(4):
        movie(str(i),channel="store" if i!=3 else "shop",body=b"same bytes")
        backed(register(str(i),no="f"+str(i),days=4+i),follows=30)
    r=journal.review("a")
    assert {g["channel"]:g["n"] for g in r["groups"]}=={"shop":1,"store":1}
    assert len(r["excluded"])==2 and all("相同成片" in e["reason"] for e in r["excluded"])

@pytest.mark.parametrize("index",[1,4])
def test_hash_change_on_either_side_invalidates_suggestion_but_not_history(db,index):
    posts=competition()
    old,=journal.review("a")["suggestions"]
    p=posts[index]
    (core.OUTPUT/p["render_id"]/"成片.mp4").write_bytes(b"replaced")
    r=journal.review("a")
    assert not r["suggestions"] and len(r["observations"])==6 and len(r["excluded"])==1
    assert r["excluded"][0]["post_id"]==p["id"]
    with pytest.raises(core.Problem):register(p["render_id"],days=8,repeat=True)
    with core.conn(True) as cx,pytest.raises(core.Problem):journal.suggestion("a",old,cx)

def test_no_digest_and_legacy_corruption_do_not_allow_new_registration(db):
    r=movie()
    r.pop("file_hashes");core.save("render",r)
    with pytest.raises(core.Problem):register()
    movie("old1","old")
    (core.OUTPUT/"old1"/"成片.mp4").write_bytes(b"changed")
    with pytest.raises(core.Problem):metrics.mark_legacy("old1",dict(status="published"))

def test_demo_isolation_and_simultaneous_alias_reservation(db):
    competition(pid="demo")
    report=journal.review("demo")
    assert report["demo"] and not report["suggestions"] and len(report["raw_groups"])==2
    assert journal.review("a")["posts"]==[]
    movie("x");movie("y")
    def create(rid):
        try:return register(rid,no="concurrent")["id"]
        except core.Problem as ex:return ex.code
    with ThreadPoolExecutor(2) as pool:
        replies=list(pool.map(create,("x","y")))
    assert replies.count(409)==1 and len(core.many("journal_post","a"))==1

def test_legacy_reassignment_does_not_duplicate_or_accept_cross_scope(db):
    movie("old1","old");movie("old2","old")
    metrics.mark_legacy("old1",dict(status="published"))
    row=dict(title="旧片",related="old1",source_id="old1",views=1000,leads=12)
    metrics.store_all([row],"old","store","手动")
    r,=core.many("metric","old")
    with pytest.raises(core.Problem):
        metrics.store_all([dict(title="旧片",source_id="New87",views=1200)],"old","store","CSV")
    metrics.mark_legacy("old1",dict(status="ready",version=1))
    assert metrics.insight(core.many("metric","old"),"store")["current"]["count"]==0
    metrics.mark_legacy("old1",dict(status="published",platform_id="New87",version=2))
    metrics.store_all([dict(row,source_id="New87",views=1200)],"old","store","手动")
    now,=core.many("metric","old")
    assert now["id"]==r["id"] and now["views"]==1200 and now["related"]=="old1"
    with pytest.raises(core.Problem):metrics.mark_legacy("old2",dict(status="published",platform_id="New87"))
    with pytest.raises(core.Problem):metrics.store_all([dict(row,related="old2")],"old","store","手动")
    with pytest.raises(core.Problem):metrics.mark_legacy("old1",dict(status="ready",version=1))
    with pytest.raises(core.Problem):metrics.store_all([dict(row,window=24)],"old","store","手动")

@pytest.mark.parametrize("column",["账号","平台","统计窗口","5秒完播率","作品时长"])
def test_legacy_csv_refuses_unsupported_scope(db,column):
    with pytest.raises(core.Problem):
        metrics.parse_csv(("标题,播放量,"+column+"\n同一件,1000,25\n").encode(),"old","store")



@pytest.mark.parametrize("sales", [0, None])
def test_clicks_without_verified_orders_never_imply_sales(db,sales):
    # Synthetic records. A missing value has no denominator; a genuine zero does.
    for i in range(6):
        name=f'commerce{i}'
        movie(name, "a", "story" if i<3 else "day", "clicks", "convert", channel="shop")
        p=register(name, no='ch-'+str(i), days=4+7*(i%3))
        backed(p,clicks=45 if i<3 else 5,orders=sales if i<3 else 1)
    s,=journal.review("a")["suggestions"]
    first=s["evidence"][0]
    assert first["rate"]==45 and first["secondary"]=="orders"
    assert first["secondary_summary"]["n"]==(0 if sales is None else 3)
    assert first["secondary_summary"]["total"]==sales
    assert any(("未知不作零" if sales is None else "合计为零") in msg for msg in s["warnings"])
    assert "成交" not in s["reason"] and "订单" not in s["reason"]


# Additional adversarial checks for the third release.
@pytest.mark.parametrize("a,b", [([8,8,8,12],[8]*4),([200,5,5],[30]*3)])
def test_drop_one_tie_or_reversal_never_leads_to_adoption(db,a,b):
    for i,x in enumerate(a+b):
        movie(str(i),column="story" if i<len(a) else "day")
        backed(register(str(i),no=f"n{i}"),follows=x)
    r=journal.review("a")
    assert len(r["groups"])==2 and not r["suggestions"]
    assert any("打平或反转" in n["reason"] for n in r["notices"])
    assert any(not o["same_direction"] for g in r["groups"] for o in g["omissions"])


@pytest.mark.parametrize("tick,mode,valid",[
    (23*3600,"report",False),(24*3600+60,"report",False),(24*3600,"counter",False),
    (218*3600,"report",False),(86400,"report",True)])
def test_coverage_requires_actual_report_and_exact_offset(db,tick,mode,valid):
    movie()
    p=register(no="a",days=11)
    cutoff=(datetime.fromisoformat(p["published_at"])+timedelta(seconds=tick)).astimezone(journal.TZ)
    from datetime import timezone
    iso=cutoff.astimezone(timezone.utc).isoformat().replace("+00:00","Z")
    row,=record(p,time=iso,basis=mode,follows=200)["observations"]
    assert row["raw_as_of"]==iso and row["as_of"]==cutoff.isoformat()
    if valid:certify(p,row)
    else:
        with pytest.raises(core.Problem):certify(p,row)
    result=journal.review("a")
    assert bool(result["groups"])==valid and bool(result["raw_groups"])==valid


def test_old_corrections_imported_again_and_manual_return_to_previous_value(db):
    movie();p=register(no="n")
    old=backed(p,follows=5)
    changed=record(p,follows=8)["observations"][0]
    confirm=dict(confirmed=True,op="accept",version=1,post_version=1)
    for invalid in [None,True,0,1.0]:
        with pytest.raises(core.Problem):journal.resolve("a",changed["id"],dict(confirm,version=invalid))
    active=journal.resolve("a",changed["id"],confirm)
    with pytest.raises(core.Problem):
        journal.attach_receipt("a",active["id"],UploadFile(picture(old["id"])),active["version"],1,True,"旧版凭据不能挪用")
    assert not journal.review("a")["groups"]
    certify(p,active)
    assert journal.review("a")["groups"][0]["rate"]==8
    assert journal._enter("a",[snapshot(p,follows=5)],"CSV",preview=True)["proposed"]==0
    dispute=record(p,follows=5)
    assert dispute["pending"]==1
    restored=journal.resolve("a",dispute["observations"][0]["id"],confirm)
    assert restored["follows"]==5 and "receipt" not in restored
    assert not journal.review("a")["groups"]
    assert len(core.many("journal_obs"))==3


def test_receipt_cannot_be_rebound_to_other_post_and_lost_image_invalidates_cohort(db):
    movie("x");movie("y")
    p,q=register("x",no="x"),register("y",no="y")
    x=backed(p,follows=1)
    y=record(q,follows=2)["observations"][0]
    with pytest.raises(core.Problem):
        journal.attach_receipt("a",y["id"],UploadFile(picture(x["id"])),1,1,True,"同截图")
    receipt=core.one("journal_obs",x["id"])["receipt"]
    assert db.get("/api/journal/b/observations/"+x["id"]+"/receipt").status_code==409
    core.remove("journal_blob",receipt["id"])
    assert not journal.review("a")["groups"]


def test_duplicate_creative_components_transitive_across_columns(db):
    # x and y have the same creative id. y and z have identical bytes.
    # z is in a different column so all three are conservatively excluded.
    for name,idea,body,column in [("x","idea1",b"1","story"),("y","idea1",b"2","story"),("z","idea2",b"2","day")]:
        m=movie(name,body=body,column=column)
        m["plan"]["account"]["idea"]=idea
        core.save("render",m)
        backed(register(name,no=name),follows=2)
    r=journal.review("a")
    assert len(r["excluded"])==3 and not r["groups"]
    assert all("跨栏目" in x["reason"] for x in r["excluded"])


def test_three_groups_read_only_four_organic_eligible_paid_only_for_review(db):
    posts=competition(count=4)
    for p in posts:backed(p,traffic="paid",follows=99 if p["column_id"]=="day" else 5)
    result=journal.review("a")
    recs={r["traffic"]:r for r in result["suggestions"]}
    assert recs["organic"]["can_apply"] and not recs["paid"]["can_apply"]
    assert recs["organic"]["column_id"]!=recs["paid"]["column_id"]
    change(posts[0],"withdraw")
    smaller=journal.review("a")
    assert len(smaller["suggestions"])==2 and not any(s["can_apply"] for s in smaller["suggestions"])
    with pytest.raises(core.Problem):
        journal.choices("a",dict(suggestion=smaller["suggestions"][0]))


def target_cards():
    common=dict(project="a",version=1,topic="founder",metric="follows",goal="life",channel="store",
                selected={},products=[],status="draft",manual={"locked":["caption"]},form="story",
                date="2026-12-24",audience="新店主",ending="另谈")
    source=core.save("entry",dict(common,id="source",time="13:00",column_id="story",column="主理人日志"))
    left=core.save("entry",dict(common,id="left",time="14:00",column_id="day",column="门店日常"))
    right=core.save("entry",dict(common,id="right",time="15:00",column_id="day",column="门店日常"))
    return source,left,right


def suggested():
    s,=journal.review("a")["suggestions"]
    return dict(project="a",window=s["window"],fingerprint=s["fingerprint"])


def application():
    proposal=suggested()
    choice=journal.choices("a",dict(suggestion=proposal))["options"][0]
    assert choice["target"]=="left"
    return dict(version=choice["version"],preview=choice["token"],suggestion=proposal,
                confirmed=True,confirmed_account=True)


def test_concurrent_single_target_approvals_are_effective_once(db):
    competition(count=4)
    src,left,right=target_cards()
    raw=application()
    def action(k):return accounts.adopt("a","left",raw)
    with ThreadPoolExecutor(3) as pool:
        results=list(pool.map(action,range(3)))
    assert results[0]==results[1]==results[2]
    saved=core.one("entry","left")
    assert saved["column_id"]==src["column_id"] and saved["column"]==src["column"]
    assert saved["version"]==2 and saved["manual"]==left["manual"]
    assert core.one("entry","right")==right
    assert len(core.many("journal_change","a"))==1
    row=journal.review("a")["changes"][0]
    assert row["undo"]
    data=dict(op="undo",version=row["version"],confirmed=True)
    def undo(k):
        try:return journal.recover("a",row["id"],data)["version"]
        except core.Problem as err:return err.code
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(undo,range(2)))==[3,409]
    assert core.one("entry","left")["column_id"]==left["column_id"]


@pytest.mark.parametrize("problem",["retract","account","edit","confirm","candidate","ready","time"])
def test_preview_cannot_grant_permanent_write_permission(db,problem,monkeypatch):
    posts=competition(count=4)
    _,left,right=target_cards()
    raw=application()
    if problem=="retract":change(posts[0],"withdraw")
    if problem=="account":movie("alt");register("alt",no="alt",user="003")
    if problem=="edit":core.save("entry",dict(left,audience="刚更新",version=2))
    if problem=="confirm":core.save("entry",dict(left,status="approved"))
    if problem=="candidate":core.save("candidate",dict(id="c",project="a",entry_id="left",entry_version=1))
    if problem=="ready":core.save("entry",dict(left,render_id="a0"))
    if problem=="time":monkeypatch.setattr(journal,"_now",lambda:NOW+timedelta(days=4))
    before=core.many("entry","a")
    with pytest.raises(core.Problem):accounts.adopt("a","left",raw)
    assert core.many("entry","a")==before and not core.many("journal_change")


def product_pair():
    for prod,color in (("A","雾蓝"),("B","浅杏"),("C","深蓝")):
        core.save("product",dict(id=prod,project="a",name="示例款",sku="A01" if prod!="B" else "B01",color=color,version=1))


def featured(rid="order",platform="抖音",**kw):
    m=movie(rid,channel="shop",metric="orders",goal="convert",**kw)
    m["plan"]["account"].update(products=["A","B"],main_product="A")
    core.save("render",m)
    return register(rid,no=rid,platform=platform)


@pytest.mark.parametrize("goods,primary,allowed",[
    (["A"],"A",False),(["A","B"],"B",False),(["C","B"],"C",False),(["A","B"],"A",True)])
def test_product_assignment_never_promotes_a_different_item(db,goods,primary,allowed):
    product_pair()
    for i in range(8):featured(str(i),column="story" if i<4 else "day")
    for p in core.many("journal_post"):backed(p,orders=40 if p["column_id"]=="story" else 5)
    src,left,right=target_cards()
    core.save("entry",dict(left,products=goods,main_product=primary,pair_ok=len(goods)==2,
                           channel="shop",goal="convert",metric="orders"))
    choices=journal.choices("a",dict(suggestion=suggested()))
    assert bool(choices["options"])==allowed
    if allowed:
        existing=core.one("entry","left")
        result=accounts.adopt("a","left",application())
        assert (result["main_product"],result["products"])==(primary,goods)
        assert {k for k in result if result[k]!=existing.get(k)}<={"version","updated","column","column_id"}
    else:
        assert not core.many("journal_change")
        assert core.one("entry","left")["products"]==goods


def terms(p,days=5):
    row=dict(post_version=p["version"],confirmed=True,days=days,price="199",stock="正常",promotion="未知",traffic="自然")
    if p["channel"]=="shop":row["refund_days"]=2
    return journal.terms(p["project"],p["id"],row)


def add_item(p,values,old=None):
    body=dict(confirmed=True,op="update" if old else "add",post_version=p["version"],**values)
    if old:body.update(version=old["version"],record_id=old["id"])
    return journal.bill(p["project"],p["id"],body)


def line(item="A",n=2,back=1,cancel=0,**kwargs):
    return dict(product=item,line="L"+item,quantity=n,returns=back,cancelled=cancel,**kwargs)


def order(alias="N1",items=None,through=at()):
    return dict(event_at=at(3),through=through,alias=alias,source_known=True,complete=True,
                lines=items if items is not None else [line(paid="398",refunded="199")])


def test_store_contact_privacy_windows_and_underlying_receipt(db):
    movie();p=register(no="n")
    terms(p,days=4)
    row=dict(event_at=at(4),alias="G1",source_known=True,consent=True,step="ask")
    for i in range(3):
        add_item(p,dict(row,event_at=at(4,-i),alias="g1" if i==2 else "G1"))
    for step in ["booking","visit"]:add_item(p,dict(row,step=step))
    for hide in [{"consent":False},{"source_known":False}]:
        weak=add_item(p,dict(row,**hide,alias="李某 12345678999"))["record"]
        assert weak["fields"]["alias"]==""
    # Event exactly at the end of a four-day period is out of range.
    add_item(p,dict(row,event_at=at(1),alias="G2"))
    totals,=journal.ledger("a")["totals"]
    assert totals["counts"]==dict(ask=1,booking=1,visit=1) and totals["pending"]==3
    assert "李某" not in str(core.many("journal_bill"))
    with pytest.raises(core.Problem):terms(p,days=10)
    with pytest.raises(core.Problem):add_item(p,dict(row,alias="G18600000001"))
    with pytest.raises(core.Problem):add_item(dict(p,project="b"),row)
    assert not journal.review("a")["groups"]


def test_same_store_customer_in_disjoint_periods_and_overlaps(db):
    contact=dict(alias="G03",consent=True,step="ask",source_known=True)
    for i,days in enumerate((12,4,4)):
        movie(str(i));p=register(str(i),no=str(i),days=days);terms(p,days=3)
        add_item(p,dict(contact,event_at=at(days-1)))
        r=journal.ledger("a")
        assert sum(x["pending"] for x in r["totals"])==(2 if i==2 else 0)
    assert sum(bool(x["counts"]) for x in r["totals"])==1


def test_refund_revisions_only_latest_is_counted_and_require_known_lines(db):
    product_pair();p=featured();terms(p)
    first=order(through=at(1,1))
    rec=add_item(p,first)["record"]
    assert add_item(p,first)["duplicate"]
    assert add_item(p,first,rec)["duplicate"]
    view=journal.ledger("a")["totals"][0]
    assert view["tentative"]==dict(orders=1,units=1,fen=19900,checked=1) and view["final"] is None
    # The second revision has an additional accessory. No known line may vanish.
    goods=[line(paid="398",refunded="199"),line("B",1,0)]
    updated=add_item(p,order(items=goods,through=at(1)),rec)["record"]
    actual=journal.ledger("a")["totals"][0]
    assert actual["tentative"] is None and actual["final"]==view["tentative"]
    with pytest.raises(core.Problem):add_item(p,order(),updated)
    with pytest.raises(core.Problem):add_item(p,order(items=goods),rec)
    goods[0]=line(back=2,paid="398",refunded="398")
    add_item(p,order(items=goods),updated)
    assert journal.ledger("a")["totals"][0]["final"]==dict(orders=0,units=0,fen=0,checked=1)
    assert len(core.many("journal_bill_history"))==2 and len(core.many("journal_bill"))==1


def test_other_items_and_matching_ambiguity_are_not_verified_primary_sales(db):
    product_pair()
    p,q=featured("P"),featured("Q",platform="视频号")
    for post in [p,q]:terms(post)
    with pytest.raises(core.Problem):add_item(p,order(items=[line(),line()]))
    with pytest.raises(core.Problem):add_item(p,order(items=[line("C")]))
    with pytest.raises(core.Problem):add_item(p,order(items=[line(cancel=2)]))
    with pytest.raises(core.Problem):add_item(p,order(items=[]))
    row=add_item(p,dict(order("U0",items=[]),complete=False))["record"]
    assert journal.ledger("a")["totals"][0]["final"] is None
    add_item(p,order("U0",items=[line("B")]),row)
    assert next(x for x in journal.ledger("a")["totals"] if x["post_id"]==p["id"])["final"]["orders"]==0
    add_item(p,order("U1",items=[line("A",2,1,1)]))
    add_item(p,order("U2",items=[line()]))
    actual=next(x for x in journal.ledger("a")["totals"] if x["post_id"]==p["id"])
    assert actual["final"]==dict(orders=1,units=1,fen=None,checked=3)
    claimed=add_item(q,order("u2"))["record"]
    assert all(x["pending"]==1 for x in journal.ledger("a")["totals"])
    assert all(x["final"] is None or x["final"]["orders"]==0 for x in journal.ledger("a")["totals"])
    journal.bill("a",q["id"],dict(confirmed=True,op="void",version=1,record_id=claimed["id"],post_version=1))
    assert sum(x["pending"] for x in journal.ledger("a")["totals"])==0



# Independent second-round scenarios. These exercise the local workflow only.
def test_only_the_actual_control_column_is_selectable(db):
    competition(count=4)
    _,left,right=target_cards()
    core.save("entry",dict(right,column_id="other",column="未参与比较"))
    core.save("entry",dict(left,id="renamed",column="名称已改"))
    options=journal.choices("a",dict(suggestion=suggested()))
    assert [x["target"] for x in options["options"]]==["left"]
    assert len(options["reasons"])==2
    with pytest.raises(core.Problem):accounts.adopt("a","right",application())
    assert not core.many("journal_change")


def test_lost_comparison_does_not_prevent_restoring_unaffected_original(db):
    posts=competition(count=4)
    _,left,_=target_cards()
    accounts.adopt("a","left",application())
    (core.OUTPUT/posts[0]["render_id"]/"成片.mp4").unlink()
    result=journal.review("a")["changes"][0]
    assert result["stale"] and result["undo"]
    restored=journal.recover("a",result["id"],dict(op="undo",version=result["version"],confirmed=True))
    assert restored["column_id"]==left["column_id"] and restored["manual"]==left["manual"]


@pytest.mark.parametrize("patch,allowed", [({"time":"18:21"},True),({"identity":"另一家门店"},False),
                                            ({"ban_sales":True},False)])
def test_recovery_preflight_matches_real_action(db,patch,allowed):
    competition(count=4)
    target_cards()
    accounts.adopt("a","left",application())
    core.save("project",dict(core.one("project","a"),version=4,**patch))
    result=journal.review("a")["changes"][0]
    assert result["undo"]==result["can_copy"]==allowed
    assert bool(result["recovery_reason"])!=allowed
    body=dict(confirmed=True,version=result["version"],op="undo")
    if allowed:
        assert journal.recover("a",result["id"],body)["column_id"]=="day"
    else:
        for data in (body,dict(body,op="copy",date="2026-12-28",time="20:00")):
            with pytest.raises(core.Problem):journal.recover("a",result["id"],data)
        assert core.one("entry","left")["column_id"]=="story"


def test_explicit_typo_recheck_allowed_only_for_same_observation_chain(db):
    movie();movie("s")
    p=register(no="x");q=register("s",no="y")
    old=backed(p,follows=5)
    original=core.one("journal_obs",old["id"])["receipt"]
    request=record(p,follows=8)["observations"][0]
    yes=dict(op="accept",version=1,post_version=1,confirmed=True)
    fixed=journal.resolve("a",request["id"],yes)
    def submit(current,recheck):
        return db.post(BASE+"/observations/"+current["id"]+"/receipt",
            data=dict(confirmed="true",version=str(current["version"]),post_version="1",reference="同报告手误",rechecked=recheck),
            files={"file":("receipt.png",picture(old["id"]),"image/png")})
    assert submit(fixed,"false").status_code==409
    reply=submit(fixed,"true")
    assert reply.status_code==200 and reply.json()["rechecked_from"]==[old["id"]]
    assert reply.json()["id"]!=original["id"] and reply.json()["binding"]!=original["binding"]
    assert journal.review("a")["groups"][0]["rate"]==8
    for post,kw in [(p,dict(window=72)),(p,dict(traffic="paid")),(q,{})]:
        other=record(post,follows=8,**kw)["observations"][0]
        assert submit(other,"true").status_code==409
    assert journal.review("a")["groups"][0]["rate"]==8


def test_changed_post_version_cannot_reuse_old_attachment(db):
    movie();p=register(no="x");prior=backed(p,follows=5)
    p=change(change(p,"withdraw"),"restore")
    correction=record(p,follows=6)["observations"][0]
    accepted=journal.resolve("a",correction["id"],dict(op="accept",version=1,post_version=p["version"],confirmed=True))
    with pytest.raises(core.Problem):
        journal.attach_receipt("a",accepted["id"],UploadFile(picture(prior["id"])),accepted["version"],p["version"],True,"旧版原图",True)


def test_only_same_source_verified_decreasing_windows_block_application(db):
    posts=competition(count=5)
    p=posts[0]
    backed(p,window=72,traffic="paid",views=77,follows=1)
    assert journal.review("a",24)["suggestions"][0]["can_apply"]
    row=record(p,window=72,views=500,follows=33)["observations"][0]
    # A declaration lacking its own verified report cannot remove the first day.
    assert journal.review("a",24)["suggestions"][0]["can_apply"]
    certify(p,row)
    for window in (24,72):
        r=journal.review("a",window)
        assert "累计播放" in r["latest"][p["id"]]["reason"]
        assert r["raw_groups"] and all(p["id"] not in [x["post_id"] for x in g["evidence"]] for g in r["groups"])
    r=journal.review("a",24)
    assert sorted(g["n"] for g in r["groups"])==[4,5]
    assert not r["suggestions"][0]["can_apply"] and "累计播放" in str(r["suggestions"][0]["blockers"])
    backed(p,window=72,views=1250,follows=36)
    assert journal.review("a",24)["suggestions"][0]["can_apply"]
    assert journal.review("a",72)["groups"][0]["views"]==1250


@pytest.mark.parametrize("outlier",[False,True])
def test_tie_at_visible_precision_including_single_omission_blocks_writing(db,outlier):
    for i in range(8):
        name="small"+str(i)
        movie(name,column="story" if i<4 else "day")
        backed(register(name,no=name),views=99999 if i<4 else 100001,follows=2 if outlier and not i else 1)
    s=journal.review("a")["suggestions"][0]
    assert (s["evidence"][0]["rate"]!=s["evidence"][1]["rate"])==outlier
    assert not s["can_apply"] and "显示并列" in str(s["blockers"])
    assert any(x["display_tie"] for g in s["evidence"] for x in g["omissions"])
    with pytest.raises(core.Problem):journal.choices("a",dict(suggestion=s))


@pytest.mark.parametrize("correction",[
    order(through=at(1)),order(items=[line(back=0,paid=398,refunded=0)]),
    order(items=[line(paid=398,refunded=198)]),order(items=[line(n=3,paid=398,refunded=199)]),
    dict(order(),event_at=at(2))])
def test_decreasing_ledger_values_require_preview_reason_and_bound_confirmation(db,correction):
    product_pair();p=featured();terms(p)
    old=add_item(p,order(through=at(0,100)))["record"]
    before=journal.ledger("a")["totals"]
    with pytest.raises(core.Problem):add_item(p,correction,old)
    url=BASE+"/ledger/"+p["id"]+"/record"
    raw=dict(correction,record_id=old["id"],version=old["version"],post_version=p["version"],confirmed=True)
    assert db.post(url,json=dict(raw,op="preview_correction")).status_code==400
    raw["reason"]="entry"
    preview=db.post(url,json=dict(raw,op="preview_correction")).json()
    assert preview["preview"]["differences"]
    assert db.post(url,json=dict(raw,op="correct")).status_code==409
    assert db.post(url,json=dict(raw,op="correct",token=preview["token"],reason="platform")).status_code==409
    assert journal.ledger("a")["totals"]==before and not core.many("journal_bill_history")
    approved=dict(raw,op="correct",token=preview["token"])
    updated=db.post(url,json=approved)
    assert updated.status_code==200 and updated.json()["record"]["adjustment"]==preview["preview"]
    assert len(core.many("journal_bill_history"))==1
    assert db.post(url,json=approved).status_code==409


def test_incomplete_update_cannot_erase_latest_known_returns_or_money(db):
    product_pair();p=featured();terms(p)
    old=add_item(p,order(through=at(1)))["record"]
    incomplete=add_item(p,dict(order(items=[]),complete=False),old)["record"]
    for items in [[line(back=0,paid=398,refunded=0)],[line()],[line("B")]]:
        with pytest.raises(core.Problem):add_item(p,order(items=items),incomplete)
    assert journal.ledger("a")["totals"][0]["final"] is None
    released=add_item(p,order(items=[line(back=2,paid=398,refunded=398)]),incomplete)["record"]
    assert released["version"]==3 and journal.ledger("a")["totals"][0]["final"]["orders"]==0


def test_normal_late_amount_and_cancellation_remain_possible(db):
    product_pair();p=featured();terms(p)
    old=add_item(p,order(items=[line(back=0)],through=at(1)))["record"]
    enriched=add_item(p,order(items=[line(back=0,paid=398,refunded=0)]),old)["record"]
    cancelled=add_item(p,order(items=[line(cancel=1,back=0,paid=199,refunded=0)]),enriched)["record"]
    assert journal.ledger("a")["totals"][0]["final"]["fen"]==19900
    with pytest.raises(core.Problem):
        add_item(p,order(items=[line(cancel=0,back=0,paid=398,refunded=0)]),cancelled)
