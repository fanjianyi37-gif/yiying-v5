"""Opt-in local examples. The demonstration flag is server-owned and never converted into business data."""
from __future__ import annotations
import json, shutil, threading
from datetime import date
from . import media,evidence,notebook,catalog
from .core import ROOT,MEDIA,Problem,one,many,save,uid,conn,txt,day,pick
PACK=ROOT/"example_library"
_guard=threading.Lock()
DEFAULTS={
    "apparel":("南桥试衣间","杭州","我会缝衣服，也在经营一家服装店。","关心独立小店的街坊"),
    "food":("沿河家常菜","南京","经营一家家常菜馆，记录备菜、出餐和小店日常。","想在家做家常菜的人"),
    "factory":("成木样品间","苏州","记录木工厂打样和样件核对，不承诺交期。","了解小批量打样的采购人员")}
def prepare(industry,raw):
    pick(industry,catalog.INDUSTRIES,"演示行业")
    key=raw.get("key",industry)
    if not isinstance(key,str) or len(key)>50:raise Problem("演示编号无效。")
    with _guard:
        existing=next((p for p in many("project") if p.get("demo") and p.get("industry")==industry and p.get("demo_key")==key),None)
        if existing and not existing.get("preparing"):return existing
        # Only the single local server writes this library. The mutex excludes a concurrent import.
        # Never erase a previous workspace after a crash. A new complete example supersedes a hidden partial one.
        return _seed(industry,key,raw)
def _seed(industry,key,raw):
    label,city,identity,audience=DEFAULTS[industry]
    origin=notebook.profile(dict(industry=industry,name=txt(raw.get("name",""),32) or label,city=city,identity=identity,
                audience=audience,style="短句、口语、从具体过程讲起",instructions="只采用已核事实，不作业绩承诺。"),demo=True)
    origin.update(demo_key=key,preparing=True)
    lesson=key=="try-lesson" and industry=="apparel"
    if lesson:
        origin=notebook.profile(dict(industry="apparel",name="试穿练习室",identity="这是虚构试穿演练，图形只作说明。",audience="关心试穿方法的人"),demo=True)
        origin.update(demo_key=key,preparing=True)
    p=save("project",origin);pid=p["id"]
    try:
        if lesson:
            _seed_lesson(pid)
            p.pop("preparing",None)
            return save("project",p)
        goods=[]
        if industry=="apparel":
            with conn(True) as db:
                for values in [dict(name="衬衫",color="浅蓝",sku="A01",facts="浅蓝色，袖口有浅色纽扣，单侧胸袋",price="199元",sizes="M码袖长60cm；L码袖长62cm"),
                               dict(name="长裤",color="米色",sku="B01",price="239元",facts="米色长裤")]:
                    goods.append(notebook.new_product(pid,values,db)["id"])
        inventory=json.loads((PACK/"manifest.json").read_text())[industry]
        for row in inventory:
            f=PACK/row["file"]
            if media.checksum(f)!=row["sha256"]:raise Problem("演示素材缺失或发生改变，请恢复示例文件。")
            a,_=media.ingest(pid,f,f.name,source="演示 · 本地情景示意")
            assigned=goods[:catalog.template(p,row["topic"])["goods"]]
            scope=catalog.required_items(row["topic"],assigned,row["role"])
            evidence.add_proof(pid,dict(asset=a["id"],topic=row["topic"],products=scope,source="demo",view=row["view"],
               fact=row["fact"],role=row["role"],motion=row.get("motion",False),use="both",rights=True,verified=True,
               consent=row["person"]!="none",person=row["person"],
               reference="虚构演示，不代表真人顾客或实际经营"))
        if raw.get("schedule",True):
            specs=[]
            # Keep the seven account-level subjects accessible in one week;
            # product pairings and e-commerce closeups remain selectable extras.
            subjects=(["founder","routine","tour","customer","care","record","try"]
                      if industry=="apparel" else catalog.ORDER[industry])
            for topic in subjects:
                t=catalog.template(p,topic)
                specs.append(dict(topic=topic,products=goods[:t["goods"]],pair_ok=True,audience=t["who"]))
            notebook.week(pid,dict(start=day(raw.get("start") or date.today().isoformat()),days=specs))
        p.pop("preparing",None)
        return save("project",p)
    except BaseException:
        files=many("asset",pid)
        with conn(True) as db:db.execute("DELETE FROM records WHERE project=?",(pid,))
        for a in files:shutil.rmtree(MEDIA/a["id"],ignore_errors=True)
        raise


def _seed_lesson(pid):
    # A separate, persistent demonstration. No real person, store or physical measurement.
    from datetime import timedelta
    with conn(True) as db:
        product=notebook.new_product(pid,dict(sku="T01",name="衬衫",color="浅蓝",facts="浅蓝色，单侧胸袋，浅色袖扣。"),db)
    folder=PACK/"lesson"
    digests=json.loads((folder/"fingerprints.json").read_text(encoding="utf-8"))
    for topic,lines in [
        ("try",["这件浅蓝衬衫有一个胸袋","我抬手时袖口到了手腕上方，我这次没觉得勒手","袖口有两颗浅色扣子"]),
        ("light",["这次内搭穿的是背心","这次顺光时看不见内搭轮廓","这次逆光时能看见内搭轮廓"])]:
        for i,line in enumerate(lines):
            f=folder/f"{topic}-{i+1}.mp4"
            if digests[f.name]!=media.checksum(f):raise Problem("练习图示文件不完整，请恢复安装包。")
            asset,_=media.ingest(pid,f,f.name,source="练习专用 · 几何图示")
            check=dict(kind="sleeve" if topic=="try" else "light",take="图示甲",size="M")
            payload=dict(asset=asset["id"],topic=topic,role=i,person="owner",motion=False,consent=True,source="demo",use="both",
                         rights=True,verified=True,view="图形示意，"+line,fact=line,products=[product["id"]],check=check,
                         event="试穿练习"+topic,reference="模拟资料，图形与感受均属虚构，不能用作商品宣传。")
            if topic=="try" and i==1:
                payload.update(motion=True,source="owner",view="图形模拟抬手，袖口最后在腕线上方，感受为虚构练习")
                check.update(continuous=True,wrist=True,endpoint=2.5,quote="我这次没觉得勒手")
            if topic=="light":check.update(inner="背心",fixed=True)
            evidence.add_proof(pid,payload)
    start=date.today()
    for i,(topic,question,channel) in enumerate([
        ("try","抬手后袖口到哪里？","store"),("try","抬手时袖口会不会勒手？","store"),
        ("light","站在窗边，逆光能看见内搭吗？","shop"),("try","这件衬衫会不会透？","shop")]):
        notebook.save_entry(pid,dict(topic=topic,products=[product["id"]],date=(start+timedelta(days=i)).isoformat(),
                                     channel=channel,question=question,no_pitch=True))
