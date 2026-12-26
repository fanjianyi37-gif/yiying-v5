"""Explicit, short-lived upload inbox. No LAN listener on normal launch."""
from __future__ import annotations
import asyncio,threading,base64,io,ipaddress,socket,subprocess,time,secrets
import qrcode,uvicorn
from fastapi import FastAPI,File,UploadFile,Request
from fastapi.responses import HTMLResponse,JSONResponse
from .core import ROOT,HOME,TEMP,one,Problem,uid
from .media import ALLOWED,MAX_FILE,ingest
from pathlib import Path
import tempfile
from . import jobs,intelligence
from fastapi.concurrency import run_in_threadpool
_lock=threading.RLock()
_active={}
def local_address():
    import os
    if os.name=="nt":
        try:
            import psutil
            for name,adapters in psutil.net_if_addrs().items():
                if not psutil.net_if_stats().get(name) or not psutil.net_if_stats()[name].isup:continue
                if not any(word in name.lower() for word in ("wi-fi","wifi","无线","wlan","以太网","ethernet")):continue
                for addr in adapters:
                    if addr.family==socket.AF_INET and any(ipaddress.ip_address(addr.address) in ipaddress.ip_network(n) for n in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12")):return addr.address
        except Exception:pass
        raise Problem("未识别到可信局域网地址。也可以从电脑直接导入。")
    for it in ["en0","en1","en2","en3","en4","en5"]:
        try:
            raw=subprocess.run(["/usr/sbin/ipconfig","getifaddr",it],capture_output=True,text=True,timeout=1).stdout.strip()
            ip=ipaddress.IPv4Address(raw)
            if any(ip in ipaddress.ip_network(net) for net in ["192.168.0.0/16","10.0.0.0/8","172.16.0.0/12"]):return raw
        except Exception:continue
    raise Problem("未找到局域网地址，请检查电脑是否已连上可信的 Wi-Fi。")
def stop(token=None):
    with _lock:
        if _active and (token is None or secrets.compare_digest(_active["token"],token)):
            _active["server"].should_exit=True
            _active.clear()
def state():
    with _lock:return {k:_active[k] for k in ["project","url","qr","expires"]} if _active else None
def start(project):
    p=one("project",project)
    if p["sample"]:raise Problem("请先新建真实商品，示例库不接收手机素材。")
    with _lock:
        stop()
        ip=local_address()
        sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        sock.bind((ip,0));port=sock.getsockname()[1]
        token=secrets.token_urlsafe(24)
        host=f"{ip}:{port}"
        url=f"http://{host}/{token}"
        bio=io.BytesIO();qrcode.make(url).save(bio,format="PNG")
        api=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        @api.middleware("http")
        async def protection(request:Request,next_call):
            if (not _active or _active.get("token")!=token or time.time()>=_active.get("expires",0) or
                request.headers.get("host")!=host or request.url.path!="/"+token or
                request.headers.get("origin","http://"+host)!="http://"+host):
                return JSONResponse({"error":"入口已关闭"},403)
            if request.method=="POST":
                if request.headers.get("x-yiying")!="phone" or not request.headers.get("content-length","").isdigit() or int(request.headers.get("content-length"))>MAX_FILE+10240:
                    return JSONResponse({"error":"每个文件最大 750 MB。"},413)
            r=await next_call(request)
            r.headers.update({"Cache-Control":"no-store","Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY"})
            return r
        @api.get("/"+token)
        def form():
            import html
            s=(ROOT/"static/phone.html").read_text().replace("__PRODUCT__",html.escape(p["name"]))
            return HTMLResponse(s)
        @api.post("/"+token)
        def receive(file:UploadFile=File(...)):
            try:
                if (_active.get("left",0)<1 or _active.get("token")!=token):raise Problem("本次接收已结束。")
                _active["left"]-=1
                a,dup=import_file(file,project)
                if not dup and a["type"]!="audio" and intelligence.ready():jobs.submit("vision",project,{"asset":a["id"]},"识别手机素材")
                return {"ok":True,"duplicate":dup}
            except Problem as exc:return JSONResponse({"error":str(exc)},400)
            finally:file.file.close()
        server=uvicorn.Server(uvicorn.Config(api,log_level="error",access_log=False,proxy_headers=False,limit_concurrency=4,timeout_keep_alive=3))
        _active.update(project=project,token=token,url=url,expires=int(time.time())+900,left=25,server=server,qr="data:image/png;base64,"+base64.b64encode(bio.getvalue()).decode())
        threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True).start()
        timer=threading.Timer(900,stop,args=(token,));timer.daemon=True;timer.start()
        return state()
def copy_upload(file,path,limit):
    if file.size is not None and file.size>limit:raise Problem(f"文件太大，最大 {limit//1024**2} MB。")
    n=0
    file.file.seek(0)
    with path.open("wb") as f:
        while True:
            chunk=file.file.read(1024**2)
            if not chunk:break
            n+=len(chunk)
            if n>limit:raise Problem("文件过大，请先压缩。")
            f.write(chunk)
    if n==0:raise Problem("文件为空。")
def import_file(file,project):
    name=Path(file.filename or "").name
    ext=Path(name).suffix.lower()
    if ext not in ALLOWED:raise Problem("文件类型不支持，请选图片、视频或音乐。")
    with tempfile.TemporaryDirectory(dir=TEMP) as d:
        path=Path(d)/("upload"+ext)
        copy_upload(file,path,MAX_FILE)
        return ingest(project,path,name)

