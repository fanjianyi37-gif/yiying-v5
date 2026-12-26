"""Single user, loopback-only studio API. No server-side platform sessions."""
from __future__ import annotations
from contextlib import asynccontextmanager
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import os,shutil,json,re,traceback,tempfile,urllib.parse
from fastapi import FastAPI,Request,File,Form,UploadFile,Body
from fastapi.responses import Response,FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from . import release,planning,media,intelligence,render,phone,jobs,metrics,apparel
from .claims import measure_snippets
from .core import (HOME,DB,MEDIA,TEMP,ROOT,OUTPUT,KINDS,MODES,VOICE,MUSIC,ASPECTS,STYLE,Problem,one,many,remove,save,conn,
    profile_summary,project_info,instance_home,setup,safeid,txt,pick,now,number,uid)
from starlette.concurrency import run_in_threadpool

@asynccontextmanager
async def lifespan(app):
    setup()
    media.seed()
    for p in many("project"):
        if p.get("sample") and p.get("seeded") and not p.get("plans_seeded"):
            for mode in MODES:
                if not any(pl["mode"]==mode for pl in many("plan",p["id"])):
                    sample=planning.build(p["id"],mode,{"kind":"week","date":(date.today()+timedelta(days=1)).isoformat()})
                    for pl in sample:
                        pl["options"].update(style="accent" if mode=="shop" else "plain",resolution="1080" if p["id"]=="shirt" else "720",music="soda" if mode=="shop" else "linen")
                    planning.commit(sample)
            p["plans_seeded"]=True
            save("project",p)
    jobs.start()
    yield
    phone.stop()
app=FastAPI(title="衣映 · 第四版",docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
SINGLE_ROUTES={**{s:None for s in ("projects","plans","pair","metrics","csv","ocr","phone","import")},
               **{s:"plan" for s in ("check","plan","render","direct")},
               "assets":"asset","vision":"asset","metric":"metric","renders":"render"}
@app.middleware("http")
async def access(request:Request,call_next):
    host=request.headers.get("host","")
    if not re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::\d{1,5})?",host):
        return JSONResponse({"error":"只允许本机访问。"},403)
    if request.method not in ("GET","HEAD"):
        if (request.headers.get("origin") not in (None,"http://"+host) or request.headers.get("x-yiying")!="studio"
            or request.headers.get("sec-fetch-site","same-origin") not in ("none","same-origin")):
            return JSONResponse({"error":"请从工作台本机页面操作。"},403)
        limit=media.MAX_FILE+32768 if request.headers.get("content-type","").startswith("multipart/form-data") else 4*1024**2
        size=request.headers.get("content-length","0")
        if not size.isdecimal() or int(size)>limit:return JSONResponse({"error":"文件或请求过大，请拆分。"},413)
    # The single-product editor must never be able to change an account plan or its evidence.
    if request.method not in ("HEAD","GET"):
        parts=request.url.path.strip("/").split("/")
        if len(parts)>=3 and parts[0]=="api" and parts[1] in SINGLE_ROUTES:
            try:
                pid=parts[2]
                with conn() as db:
                    kind=SINGLE_ROUTES[parts[1]]
                    if kind:pid=one(kind,pid,db)["project"]
                    if one("project",pid,db).get("entity")=="account":
                        return JSONResponse({"error":"请在账号工作台核对授权、事实与分镜。"},409)
            except Problem as ex:
                return JSONResponse({"error":str(ex)},ex.code)
    res=await call_next(request)
    res.headers["Cache-Control"]="no-store" if not request.url.path.startswith("/media/") else "private, max-age=900"
    res.headers["X-Content-Type-Options"]="nosniff"
    res.headers["Referrer-Policy"]="no-referrer"
    res.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; connect-src 'self'"
    return res
@app.exception_handler(Problem)
async def issue(req,exc):return JSONResponse({"error":str(exc)},exc.code)
@app.exception_handler(RequestValidationError)
async def invalid(req,exc):return JSONResponse({"error":"请求内容有误，请检查参数或重新选择文件。"},422)
@app.exception_handler(Exception)
async def fail(req,exc):
    return JSONResponse({"error":"操作未完成。请检查本地文件、可用空间和日志。"},500)
@app.get("/")
def index():return FileResponse(ROOT/"static/boss.html")
@app.get("/accounts")
def accounts_page():return FileResponse(ROOT/"static/accounts.html")
@app.get("/products")
def products():return FileResponse(ROOT/"static/index.html")
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
@app.get("/api/health")
def health():return {"service":"yiying-v4","ready":True,"detail_busy":bool(detail_busy),"instance":os.environ.get("YIYING_INSTANCE",""),"pid":os.getpid(),"home_id":instance_home(),"vision":intelligence.ready(),"tts":intelligence.TTS_AVAILABLE,
    "ffmpeg":bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),"space":round(shutil.disk_usage(HOME).free/1024**3,1)}
@app.get("/api/state")
def state(project:str="",mode:str="store"):
    pick(mode,MODES,"模式")
    with conn() as db:
        db.execute("BEGIN")
        ps=[r for r in many("project",c=db) if r.get("entity")!="account"]
        if not ps:raise Problem("还没有商品，请先新建。")
        p=one("project",project,db) if project else next((p for p in ps if p["id"]=="shirt"),ps[0])
        if p.get("entity")=="account":raise Problem("请在账号版打开此账号。",409)
        pid=p["id"]
        assets=many("asset",pid,db)
        plans=[x for x in many("plan",pid,db) if x["mode"]==mode]
        renders=[x for x in many("render",pid,db) if x["mode"]==mode]
        for r in renders:
            r["handoff"]=release.status(r,p,db)
            r["stale"]=bool(r["handoff"]["stale"])
        records=[x for x in many("metric",pid,db) if x["mode"]==mode]
        recent=many("job",pid,db)
        tasks=[jobs.public(x) for i,x in enumerate(recent) if i<80 or x["status"] in ("queued","running")]
        projects=[]
        for item in ps:
            files=many("asset",item["id"],db)
            cover=next((v for v in files if v["kind"]=="front" and v["enabled"]),next((v for v in files if v.get("thumbnail")),{}))
            projects.append(dict(item,thumb=cover.get("thumbnail"),count=len(files)))
    profile=profile_summary(p,mode)
    return dict(projects=projects,profile=profile,project=p,mode=mode,assets=assets,plans=plans,renders=renders,measures=measure_snippets(p),
        guide=apparel.strategy(p),categories={"auto":"按名称自动选择",**{k:v["label"] for k,v in apparel.BOOKS.items()}},
        metrics=records,feedback=metrics.insight(records,mode),jobs=tasks,phone=phone.state(),today=date.today().isoformat(),
        types=KINDS,angles=[a[:3] for a in planning.ANGLES[mode]],voice={k:n for k,n in VOICE.items() if k!="qwen" or intelligence.TTS_AVAILABLE},
        music=MUSIC,styles=STYLE,resolutions=ASPECTS,vision=intelligence.ready(),fields=metrics.LABELS)
@app.get("/api/jobs/{id}")
def job(id:str):return jobs.public(one("job",id))
@app.post("/api/jobs/{id}/cancel")
def cancel(id:str):return jobs.cancel(id)
@app.post("/api/projects")
def add_project(raw:dict):
    p=project_info(raw)
    if raw.get("sale_binding") is not None:p["sale_binding"]=release.binding(raw["sale_binding"],p)
    return save("project",p)
@app.put("/api/projects/{pid}")
def edit_project(pid:str,raw:dict):
    from . import legacy
    return legacy.update_project(pid,raw)
@app.post("/api/jobs/{id}/retry")
def retry_job(id:str,raw:dict):
    j=one("job",id)
    if one("project",j["project"]).get("entity")=="account":
        from . import accounts
        return accounts.retry(id,raw)
    from . import legacy
    return legacy.retry(id,raw)
@app.delete("/api/projects/{pid}")
def purge_project(pid:str,body:dict):
    p=one("project",pid)
    if p["sample"] or body.get("confirm")!=p["name"]:raise Problem("请完整输入商品名称以确认。示例不可删除。")
    if phone.state() and phone.state()["project"]==pid:phone.stop()
    if jobs.running(pid):raise Problem("仍有任务在处理，请等任务结束。")
    with conn(True) as c:
        assets=many("asset",pid,c);renders=many("render",pid,c)
        c.execute("DELETE FROM records WHERE project=?",(pid,))
        c.execute("DELETE FROM cache")
    for row in assets:shutil.rmtree(MEDIA/row["id"],ignore_errors=True)
    for row in renders:shutil.rmtree(OUTPUT/row["id"],ignore_errors=True)
    shutil.rmtree(HOME/"speech"/pid,ignore_errors=True)
    return {"ok":True}
@app.post("/api/import/{pid}")
def upload(pid:str,file:UploadFile=File(...),analyze:bool=Form(True)):
    a,dup=phone.import_file(file,pid);j=None
    if not dup and analyze and a["type"]!="audio" and intelligence.ready():
        j=jobs.submit("vision",pid,{"asset":a["id"]},"识别 · "+a["name"])
    return {"asset":a,"duplicate":dup,"job":j}
@app.post("/api/vision/{aid}")
def classify(aid:str):
    a=one("asset",aid)
    if one("project",a["project"])["sample"]:raise Problem("示例素材已核对，请用新建商品试标注。")
    if not intelligence.ready():raise Problem("本地视觉模型未上线，可以手动标注。")
    return jobs.submit("vision",a["project"],{"asset":aid},"识别 · "+a["name"])
@app.put("/api/assets/{aid}")
def patch_asset(aid:str,raw:dict):
    a=one("asset",aid)
    if one("project",a["project"])["sample"]:raise Problem("示例素材只读，请用新建商品试标注。")
    return media.update_asset(a,raw)
@app.delete("/api/assets/{aid}")
def delete_asset(aid:str):
    a=one("asset",aid);pid=a["project"]
    if one("project",pid)["sample"]:raise Problem("演示素材不能删除。")
    if jobs.running(pid):raise Problem("该商品仍有任务，结束后可删除。")
    if any(any(c["asset"]==aid for c in p["clips"]) or p["options"]["music"]==aid for p in many("plan",pid)):
        raise Problem("仍有脚本使用这份素材，请先换镜头或停用。")
    remove("asset",aid)
    shutil.rmtree(MEDIA/aid,ignore_errors=True)
    with conn(True) as db:db.execute("DELETE FROM cache")
    return {"ok":True}
@app.get("/media/{aid}/shot/{index}")
def preview(aid:str,index:int):
    a=one("asset",aid)
    if index not in range(len(a["shots"])):raise Problem("找不到这张预览。",404)
    return FileResponse(MEDIA/aid/f"{index}.jpg")
@app.get("/media/{aid}/original")
def original(aid:str):
    a=one("asset",aid);path=media.media_path(a)
    return FileResponse(path,media_type="audio/mp4" if a["type"]=="audio" else None)
@app.post("/api/reference")
def rhythm(file:UploadFile=File(...)):
    if Path(file.filename or "").suffix.lower() not in media.VIDEO_EXT:raise Problem("请选择本地参考视频。")
    with tempfile.TemporaryDirectory(dir=TEMP) as tmp:
        path=Path(tmp)/"reference.mp4";phone.copy_upload(file,path,300*1024**2)
        return media.reference_rhythm(path)
@app.post("/api/plans/{pid}/{mode}")
def generate(pid:str,mode:str,raw:dict):
    pick(mode,MODES,"模式")
    plans=planning.build(pid,mode,raw)
    if raw.get("kind")=="director":
        if not intelligence.ready():raise Problem("本地模型未就绪，请用模板出稿。")
        return {"job":jobs.submit("director",pid,{"plan":plans[0],"brief":plans[0]["brief"]},"AI 编导 · "+plans[0]["topic"])}
    return {"ids":planning.commit(plans)}
@app.post("/api/check/{id}")
def check(id:str,raw:dict):
    old=one("plan",id)
    candidate=planning.edit_plan(old,raw)
    checks=planning.issues(candidate)
    recorded={(c["asset"],c["shot"]):(c["description"],c["kind"]) for c in old["clips"]}
    for i,c in enumerate(candidate["clips"],1):
        before=recorded.get((c["asset"],c["shot"]))
        if before is not None and (c["description"],c["kind"])!=before:
            checks["warnings"].append(f"第 {i} 镜原素材的描述或分类已修改，请核对画面与脚本。")
    return checks
@app.post("/api/pair/{pid}/preview")
def dual_preview(pid:str,raw:dict):
    return apparel.pair_preview(pid,raw)
@app.post("/api/pair/{pid}/commit")
def dual_commit(pid:str,raw:dict):
    return apparel.confirm_pair(pid,raw)
@app.put("/api/plan/{id}")
def update(id:str,raw:dict):
    old=one("plan",id)
    p=planning.edit_plan(old,raw)
    p.update(version=old["version"]+1)
    p.pop("render_id",None)
    with conn(True) as db:
        if one("plan",id,db)["version"]!=raw.get("version"):raise Problem("这个脚本已有新版本，请刷新后再改。",409)
        save("plan",p,db)
    return p
@app.delete("/api/plan/{id}")
def discard(id:str):
    p=one("plan",id)
    if any(j["payload"].get("plan",{}).get("id")==id for j in jobs.running(p["project"])):raise Problem("这个脚本有任务进行中。")
    remove("plan",id);return {"ok":True}
@app.post("/api/direct/{id}")
def direct(id:str,raw:dict):
    plan=one("plan",id)
    if not intelligence.ready():raise Problem("本地模型未启动，请使用模板或手工修改。")
    brief=txt(raw.get("brief",""),500)
    return jobs.submit("director",plan["project"],{"plan":plan,"brief":brief},"编导改写 · "+plan["topic"])
@app.post("/api/render/{id}")
def export(id:str,raw:dict):
    from . import legacy
    return legacy.submit(one("plan",id),raw)
@app.get("/export/{rid}/{key}")
def output(rid:str,key:str,download:bool=False,project:str="",seal:str=""):
    from . import delivery
    with conn() as db:
        db.execute("BEGIN")
        r=one("render",rid,db)
        if download or key not in ("movie","cover"):
            release.authorize(r,project,seal,db)
        else:
            delivery.validate(r["plan"],db)
            if project or seal:release.checked(project,rid,seal,db)
    if key not in render.OUTPUTS:raise Problem("找不到输出文件。",404)
    from . import accounts
    accounts.verify_render(r,key)
    file=OUTPUT/rid/render.OUTPUTS[key]
    if not file.is_file():raise Problem("文件已移走，仍可用旧脚本重新剪。",404)
    name=re.sub(r'[\\/:*?"<>|\n\r]',"",r["title"])[:35]+"-"+file.name
    return FileResponse(file,filename=name if download else None,content_disposition_type="attachment" if download else "inline")
@app.post("/api/renders/{rid}/clone")
def clone(rid:str):
    plan=one("render",rid)["plan"]
    from . import delivery
    delivery.validate(plan)
    plan.pop("legacy_snapshot",None);plan.pop("legacy_confirmation",None)
    pool=planning.pool_for(plan["project"])
    ids={a["id"] for a,_,_ in pool}
    if any(x["asset"] not in ids for x in plan["clips"]):raise Problem("源素材已删除或停用，这一版无法直接重剪。")
    for k in ["created","updated","render_id"]:plan.pop(k,None)
    plan.update(id=uid(),version=1,status="draft",date=date.today().isoformat(),engine="成片另存")
    return save("plan",plan)
@app.post("/api/renders/{rid}/status")
def mark(rid:str,raw:dict):
    return metrics.mark_legacy(rid,raw)
@app.delete("/api/renders/{rid}")
def delete_render(rid:str):
    r=one("render",rid)
    with conn(True) as db:
        for task in many("job",r["project"],db):
            if (task.get("result") or {}).get("render")==rid:
                task.update(status="deleted",message="成片已移除")
                task.pop("result",None);save("job",task,db)
            elif task["status"] in ("queued","running") and task.get("payload",{}).get("plan",{}).get("id")==r["plan_id"]:
                raise Problem("同一稿件正在制作，请等待结束后再移除。",409)
        if r["plan"].get("account"):
            from . import accounts
            accounts.removed(r,db)
        remove("render",rid,db)
        plan=one("plan",r["plan_id"],db,False)
        if plan and plan.get("render_id")==rid:
            plan["status"]="draft";plan.pop("render_id",None)
            save("plan",plan,db)
    shutil.rmtree(OUTPUT/rid,ignore_errors=True)
    return {"ok":True}
@app.post("/api/metrics/{pid}/{mode}")
def enter(pid:str,mode:str,raw:dict):
    pick(mode,MODES,"模式");one("project",pid)
    return metrics.store_all(raw.get("rows",[]),pid,mode,pick(raw.get("source","手动"),["手动","CSV","截图复核"],"来源"))
@app.delete("/api/metric/{id}")
def drop_metric(id:str):
    remove("metric",id);return {"ok":True}
@app.post("/api/simulate/{mode}")
def simulate(mode:str,body:dict):
    pick(mode,MODES,"渠道")
    scenario=pick(body.get("scenario"),["bounce","end"],"模拟类型")
    rows=[]
    for days in [0,1,2,7,8,9]:
        recent=days<7
        row={"date":(date.today()-timedelta(days=days)).isoformat(),
            "topic":planning.ANGLES[mode][days%7][0],"title":"模拟样本 "+str(days+1),
            "views":1000,"avg":9,"finish":27,"hold":54,
            "bounce":(39 if recent and scenario=="bounce" else 26)+days%7}
        if mode=="store":row.update(leads=10,visits=1 if recent and scenario=="end" else 4)
        else:row.update(clicks=40,orders=1 if recent and scenario=="end" else 6)
        rows.append(metrics.validate(row,"simulation",mode,"模拟"))
    return {"rows":rows,"feedback":metrics.insight(rows,mode)}
@app.get("/api/metrics-template.csv")
def csv_example():
    return Response(metrics.csv_template(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=yiying-metrics.csv"})
@app.post("/api/csv/{pid}/{mode}")
def preview_csv(pid:str,mode:str,file:UploadFile=File(...)):
    one("project",pid);pick(mode,MODES,"模式")
    if file.size and file.size>2000000:raise Problem("CSV 请小于 2 MB。")
    return {"rows":metrics.parse_csv(file.file.read(2000001),pid,mode)}
@app.post("/api/ocr/{pid}/{mode}")
def ocr(pid:str,mode:str,file:UploadFile=File(...)):
    one("project",pid);pick(mode,MODES,"模式")
    if not intelligence.ready():raise Problem("本地模型离线，可使用 CSV 或手动录入。")
    id=uid()
    with tempfile.TemporaryDirectory(dir=TEMP) as folder:
        path=Path(folder)/"photo"
        phone.copy_upload(file,path,22*1024**2)
        media.jpg(media.image_rgb(path),TEMP/(id+".jpg"),1950)
    return jobs.submit("screenshot",pid,{"id":id,"mode":mode})
@app.get("/api/calendar/{pid}/{mode}")
def calendar(pid:str,mode:str):
    pick(mode,MODES,"模式");one("project",pid)
    def esc(t):return t.replace("\\","\\\\").replace("\n","\\n").replace(",","\\,").replace(";","\\;")
    lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Yiying//Local schedule//CN","CALSCALE:GREGORIAN"]
    nowutc=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for p in many("plan",pid):
        if p["mode"]!=mode:continue
        t=datetime.fromisoformat(p["date"]+"T"+p["time"])
        lines+=["BEGIN:VEVENT","UID:"+p["id"]+"@yiying.local","DTSTAMP:"+nowutc,"DTSTART:"+t.strftime("%Y%m%dT%H%M%S"),"DTEND:"+(t+timedelta(minutes=20)).strftime("%Y%m%dT%H%M%S"),"SUMMARY:"+esc("审片 · "+p["title"]),"DESCRIPTION:"+esc(p["caption"]),"END:VEVENT"]
    lines+=["END:VCALENDAR",""]
    return Response("\r\n".join(lines),media_type="text/calendar",headers={"Content-Disposition":"attachment; filename=yiying.ics"})
@app.post("/api/phone/{pid}")
def enable(pid:str):return phone.start(pid)
@app.delete("/api/phone")
def disable():
    phone.stop();return {"ok":True}


from . import account_routes,journal
app.include_router(release.router)
app.include_router(account_routes.router)
app.include_router(journal.router)

# Dedicated local projects share media tools, never a platform session.
from .detail_desk import router as detail_router, BUSY as detail_busy
app.include_router(detail_router)
from .boss import router as boss_router
app.include_router(boss_router)
