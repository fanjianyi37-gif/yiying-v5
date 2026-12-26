"""衣映 第四版便携启动器。启动单用户本地服务，不注册登录项，不接管已有进程。"""
from __future__ import annotations
import json, os, uuid, shutil, signal, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from contextlib import contextmanager
import threading
WIN=os.name=="nt"
if WIN: import msvcrt
else: import fcntl

@contextmanager
def exclusive(path,wait):
    with path.open("a+b") as f:
        if WIN and f.tell()==0:
            f.write(b"0");f.flush()
        for _ in range(1000 if wait else 1):
            try:
                if WIN:
                    f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                else:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except OSError:
                if wait:time.sleep(.15)
        else:
            yield False;return
        try:yield True
        finally:
            if WIN:
                f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f,fcntl.LOCK_UN)


from studio.core import HOME,ROOT,DB,conn,many,LEGACY_HOME
os.umask(0o077)
WEB_PORT=int(os.environ.get("YIYING_PORT","18630"))
MODEL_PORT=int(os.environ.get("YIYING_MODEL_PORT","19879"))
URL=f"http://127.0.0.1:{WEB_PORT}/"
LOCAL=f"http://127.0.0.1:{MODEL_PORT}/"
STATE=HOME/"service.json"
LOG=HOME/"studio.log"
MODEL_LOG=HOME/"vision.log"
class NeverRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
http=urllib.request.build_opener(urllib.request.ProxyHandler({}),NeverRedirect)
def get(url,wait=.7):
    try:
        with http.open(url,timeout=wait) as r:obj=json.load(r)
        return obj if isinstance(obj,dict) else {}
    except (ValueError,OSError,TimeoutError,ConnectionError):return {}
def owner_state():
    try:
        info=json.loads(STATE.read_text())
        if (not isinstance(info,dict) or type(info.get("pid"))!=int or info["pid"]<2 or not info.get("instance")
            or info.get("home")!=str(HOME) or info.get("root")!=str(ROOT) or info.get("service")!="yiying-v4"
            or info.get("url")!=URL):return {}
        return info
    except (ValueError,OSError):return {}
def healthy():
    state=owner_state()
    if not state:return None
    d=get(URL+"api/health",2)
    return d if (d.get("service")=="yiying-v4" and d.get("ready") is True and d.get("pid")==state["pid"]
                 and d.get("instance")==state.get("instance") and d.get("home_id")==home_id()) else None
def home_id():
    from studio.core import instance_home
    return instance_home()
def listens(port):
    with socket.socket() as client:
        client.settimeout(.6)
        return client.connect_ex(("127.0.0.1",port))==0
def log_file(file):
    if file.exists() and file.stat().st_size>5_000_000:
        file.replace(file.with_suffix(".last.log"))
    return file.open("ab",buffering=0)
def start_model():
    exe=shutil.which('ollama')
    if os.environ.get("YIYING_NO_MODEL")=="1":return None
    models=Path(os.environ.get("YIYING_MODELS") or (LEGACY_HOME/"models" if (LEGACY_HOME/"models").is_dir() else Path.home()/".ollama/models"))
    if not exe:
        binary=Path("/Applications/Ollama.app/Contents/Resources/ollama")
        if binary.is_file():exe=str(binary)
    manifest=models/"manifests/registry.ollama.ai/library/qwen3-vl/4b-instruct"
    if listens(MODEL_PORT) or not exe or not manifest.is_file():
        return None
    env=dict(os.environ,OLLAMA_HOST=LOCAL.rstrip("/"),OLLAMA_MODELS=str(models),
             OLLAMA_NO_CLOUD="1",OLLAMA_NOHISTORY="1",OLLAMA_NUM_PARALLEL="1",OLLAMA_NOPRUNE="1",
             OLLAMA_KEEP_ALIVE="4m",OLLAMA_CONTEXT_LENGTH="8192")
    with log_file(MODEL_LOG) as log:
        server=subprocess.Popen([exe,"serve"],cwd=HOME,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),stdin=subprocess.DEVNULL,
                                stdout=log,stderr=subprocess.STDOUT,close_fds=True)
    from studio.intelligence import owns_listener
    for _ in range(70):
        if server.poll() is not None or (owns_listener(server) and get(LOCAL+"api/tags",.4).get("models")):break
        time.sleep(.12)
    if server.poll() is None:
        (HOME/"model-owner.json").write_text(json.dumps(dict(pid=server.pid,home=str(HOME),endpoint=LOCAL.rstrip("/"),service="yiying-v4")))
    return server
def run():
    import uvicorn
    with exclusive(HOME/"running.lock",False) as held:
        if not held:return 0
        if listens(WEB_PORT):return 1
        model=None
        try:
            if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
                raise RuntimeError("未找到 ffmpeg 和 ffprobe，请检查安装。")
            (HOME/"model-owner.json").unlink(missing_ok=True)
            try:model=start_model()
            except OSError as exc:print("视觉模型启动失败，将使用模板。",exc,flush=True)
            from studio import intelligence
            os.environ["YIYING_INSTANCE"]=uuid.uuid4().hex
            intelligence.attach(model)
            state=dict(pid=os.getpid(),home=str(HOME),instance=os.environ["YIYING_INSTANCE"],root=str(ROOT),url=URL,service="yiying-v4",vision=model.pid if model else None)
            STATE.write_text(json.dumps(state,ensure_ascii=False))
            # Uvicorn re-raises signals to previous handlers on exit.
            for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,lambda *_:None)
            server=uvicorn.Server(uvicorn.Config("studio.api:app",host="127.0.0.1",port=WEB_PORT,log_level="info",
                        access_log=False,proxy_headers=False,server_header=False,timeout_keep_alive=4))
            def check_stop():
                from studio.detail_desk import BUSY
                marker=HOME/("stop-"+state['instance'])
                while not server.should_exit:
                    if marker.exists():
                        marker.unlink(missing_ok=True)
                        if not BUSY and not any(j['status'] in ('queued','running') for j in many("job")):
                            server.should_exit=True;break
                    time.sleep(.35)
            threading.Thread(target=check_stop,daemon=True).start()
            server.run()
        finally:
            if model and model.poll() is None:
                model.terminate()
                try:model.wait(10)
                except subprocess.TimeoutExpired:
                    print("专用模型进程退出较慢。",flush=True)
            STATE.unlink(missing_ok=True)
            (HOME/"model-owner.json").unlink(missing_ok=True)
    return 0
def start(quiet=False):
    with exclusive(HOME/"startup.lock",True) as held:
        if not held:print("上一次启动仍在进行。");return 1
        if not healthy():
            if listens(WEB_PORT):
                print(f"本机端口 {WEB_PORT} 已被占用，衣映没有更改其他进程。")
                return 2
            with log_file(LOG) as log:
                child=subprocess.Popen([sys.executable,"-B","-s","-E","-X","utf8",str(ROOT/"launcher.py"),"serve"],
                   cwd=ROOT,start_new_session=not WIN,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,close_fds=True)
            for _ in range(885):
                if healthy():break
                if child.poll() is not None:break
                time.sleep(.17)
        status=healthy()
        if not status:
            print("启动未完成。请查看日志",LOG);return 1
    print("衣映第四版已在本机运行",URL)
    print("本地模型已就绪。" if status["vision"] else "视觉模型未就绪，可以手动标注并使用模板。")
    if not quiet:
        if WIN:
            os.startfile(URL);return 0
        opened=subprocess.run(["/usr/bin/open",URL],capture_output=True)
        if opened.returncode:
            print("请在浏览器打开",URL)
    return 0
def stop():
    if not STATE.exists():
        print("衣映当前没有由此启动器管理的进程。");return 0
    try:
        state=owner_state()
        health=healthy()
        if not state or not health:
            print("未确认当前账号库、应用或服务身份，未停止任何进程。");return 1
        if health.get('detail_busy'):
            print("细节短片仍在制作。请在合成完成后再停止。");return 2
        if DB.exists():
            jobs=[j for j in many("job") if j.get("status") in {"running","queued"}]
            if jobs:
                print(f"还有 {len(jobs)} 个出片或识别任务未完成。请在任务中心确认结束后再停止。")
                return 2
        (HOME/("stop-"+state["instance"])).touch()
        for _ in range(160):
            if not STATE.exists() and not listens(WEB_PORT):
                print("衣映已停止。素材、分镜和视频仍保存在本地。");return 0
            time.sleep(.12)
        print("退出需要一些时间，请稍后检查。");return 1
    except (KeyError,ValueError,OSError) as err:
        print("没有停止其他进程。请核对服务日志。",err);return 1
if __name__=="__main__":
    cmd=sys.argv[1] if len(sys.argv)>1 else "start"
    if cmd=="serve":
        if not WIN and sys.argv[0]!=str(ROOT/"launcher.py"):
            os.execv(sys.executable,[sys.executable,"-B",str(ROOT/"launcher.py"),"serve"])
        sys.exit(run())
    if cmd=="stop":sys.exit(stop())
    if cmd=="status":
        print(json.dumps(healthy(),ensure_ascii=False));sys.exit(0 if healthy() else 1)
    if cmd not in ("start","check"):sys.exit(2)
    sys.exit(start(cmd=="check" or "--no-open" in sys.argv))

