"""A durable single-device FIFO. One renderer at a time, one local vision worker."""
from __future__ import annotations
import threading,queue,os,time,traceback,shutil
from copy import deepcopy
from .core import HOME,TEMP,Problem,uid,save,now,conn,one,many,MODES
from . import planning,intelligence,media,metrics,render

_main=queue.Queue()
_image=queue.Queue()
_started=False
TITLES={"vision":"识别素材","director":"AI 编写分镜","render":"合成视频","screenshot":"读复盘截图"}
def public(job):
    return {k:v for k,v in job.items() if k!="payload"}
def running(project):
    return [j for j in many("job",project) if j["status"] in ("running","queued")]
def submit(kind,project,payload,label=None):
    task={"id":uid(),"project":project,"type":kind,"name":label or TITLES[kind],"status":"queued","progress":0,"message":"等待处理","payload":payload}
    task["mode"]=payload.get("mode") or payload.get("plan",{}).get("mode")
    with conn(True) as c:
        one("project",project,c)
        active=[j for j in many("job",project,c) if j["status"] in ("running","queued")]
        for j in active:
            if j["type"]==kind and j["payload"]==payload:return public(j)
        if len(active)>=120:raise Problem("任务数达到 120 个，请等现有任务完成再提交。")
        save("job",task,c)
    (_image if kind in ("vision","screenshot") else _main).put(task["id"])
    return public(task)
def loop(q):
    while True:
        id=q.get()
        try:process(id)
        except Exception:traceback.print_exc()
        finally:q.task_done()
def process(id):
    with conn(True) as c:
        job=one("job",id,c,False)
        if not job or job["status"]!="queued":return
        job.update(status="running",started=now(),message="正在准备",progress=2)
        save("job",job,c)
    def progress(n,text):
        job.update(progress=n,message=text)
        save("job",job)
    info=job["payload"];kind=job["type"]
    try:
        if kind=="vision":result=intelligence.vision(info["asset"],progress)
        elif kind=="director":
            from . import legacy
            r=intelligence.direct(deepcopy(info["plan"]),one("project",job["project"]),info["brief"],progress)
            legacy.preserve_director(info["plan"],r)
            progress(93,"核对文案与镜头")
            r.update(id=uid(),status="draft",version=1)
            for key in ["created","updated","render_id"]:r.pop(key,None)
            for clip in r["clips"]:clip["seconds"]=min(11,round(len(clip["text"])/5+.45,1)) if len(clip["text"])>8 else 2.2
            result={"plan":planning.commit([r])[0],"issues":planning.issues(r)}
        elif kind=="render":
            if job.get("legacy_confirm"):
                from . import legacy
                current=one("plan",info["plan"]["id"])
                if current["version"]!=info["plan"]["version"]:
                    raise Problem("该分镜已经修改，请重新确认最新稿。",409)
                legacy.validate(info["plan"])
            r=render.render(info["plan"],progress)
            result={"render":r["id"],"plan":r["plan_id"],"elapsed":r["elapsed"]}
        elif kind=="screenshot":
            progress(15,"本地识别，稍后请核对数值")
            result={"fields":intelligence.screenshot_fields(TEMP/(info["id"]+".jpg")),"mode":info["mode"]}
            if not result["fields"]:raise Problem("没有读到清晰指标，请裁成一条作品的截图，或改用手动填写。")
        else:raise Problem("未知任务。")
        job.update(result=result,progress=100,status="done",message="已完成")
    except Exception as exc:
        if not isinstance(exc,Problem):traceback.print_exc()
        job.update(status="error",message=str(exc) if isinstance(exc,Problem) else "任务未完成，请检查素材或重新生成。原片不受影响。")
    finally:
        if kind=="screenshot":(TEMP/(info["id"]+".jpg")).unlink(missing_ok=True)
        job.update(finished=now())
        job.pop("payload",None)
        with conn(True) as db:
            if kind=="render" and job.get("result",{}).get("render"):
                if not one("render",job["result"]["render"],db,False):
                    job.pop("result",None)
                    job.update(status="deleted",message="成片已移除")
            save("job",job,db)
def _recover_interrupted(jid):
    """A committed render must win over an interrupted status write for this exact plan."""
    from . import accounts, delivery
    with conn(True) as db:
        j=one("job",jid,db,False)
        if not j or j["status"]!="running":return
        plan=j.get("payload",{}).get("plan",{})
        def matches(r):
            if r["mode"]!=j.get("mode") or r["plan_id"]!=plan.get("id"):return False
            if j.get("legacy_confirm"):
                return r["plan"].get("legacy_confirmation")==j["legacy_confirm"]
            if j.get("account_plan"):
                return j["account_plan"]==r["plan_id"] and bool(r["plan"].get("account"))
            return False
        found=next((r for r in many("render",j["project"],db) if matches(r)),None) if j["type"]=="render" else None
        j.pop("result",None)
        if found:
            try:
                delivery.validate(found["plan"],db)
                accounts.verify_render(found)
            except (Problem,OSError):
                j.update(status="error",message="重启时发现原片、授权或已生成文件变化，请核对后再处理。")
            else:
                j.update(status="done",progress=100,message="已从成片记录恢复",
                         result=dict(render=found["id"],plan=found["plan_id"],elapsed=found["elapsed"]))
        else:
            j.update(status="error",message="上次关机时中断，请检查后重试。")
        j.update(finished=now())
        j.pop("payload",None);save("job",j,db)
def start():
    global _started
    if _started:return
    _started=True
    for j in reversed(many("job")):
        if j["status"]=="running":
            _recover_interrupted(j["id"])
        elif j["status"]=="queued":
            (_image if j["type"] in ("vision","screenshot") else _main).put(j["id"])
    for q in [_main,_image]:threading.Thread(target=loop,args=(q,),daemon=True).start()
def cancel(id):
    with conn(True) as c:
        j=one("job",id,c)
        if j["status"]!="queued":raise Problem("任务已开始。如需修改，请等此任务完成。")
        if j["type"]=="screenshot":(TEMP/(j["payload"]["id"]+".jpg")).unlink(missing_ok=True)
        j.update(status="cancelled",message="已取消")
        j.pop("payload",None)
        save("job",j,c)
        return public(j)
