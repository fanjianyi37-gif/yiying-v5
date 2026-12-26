"""Small apparel playbooks. They shape prompts and shot requests, never authorize product claims."""
from __future__ import annotations
import re
from .core import MODES,Problem,one,many,uid,number,day,clock,pick,txt,KINDS

BOOKS={
"shirt":dict(label="衬衫与上衣",match="衬衫|衬衣|上衣|短袖|长袖|T恤|卫衣|背心|打底|POLO",
    ask="敞开和扣上，肩线、袖口和下摆各在哪里？",measure="肩宽、胸围和衣长",shot="同机位拍敞开、扣上、抬臂和转身。补拍领口或门襟，尽量带到下摆。",
    rule="只谈眼前的穿法和设计。没有光线对照不判断透不透，没有洗涤记录不谈缩水或抗皱。",detail="领口、纽扣或走线"),
"coat":dict(label="西装与外套",match="西装|西服|风衣|夹克|外套|羽绒|大衣|冲锋衣|皮衣|棉袄|马甲",
    ask="扣上后，抬手和坐下时前襟有什么变化？",measure="肩宽、胸围、袖长和内搭余量",shot="拍自然站立、扣上、抬臂、转身和翻领缝线。拍坐姿时保持同一机位。",
    rule="顾客提问和试穿结论要分开。有抬臂镜头才能描述动作，没有坐姿就建议顾客自己试。避免凭厚度推断保暖等级。",detail="翻领、门襟或贴袋"),
"pants":dict(label="裤装与牛仔",match="牛仔裤|裤|阔腿|短裤",
    ask="走动和坐下时，裤脚与腰头落在哪里？",measure="腰围、臀围、裤长和内侧长",shot="固定机位，拍站立、走两步和坐下。补腰头、裆线、裤脚，说明鞋型。",
    rule="不用体重给尺码。不要把拉扯一次当成弹性证明。区分平铺腰宽、成衣腰围与人体腰围。",detail="腰头、口袋或裤脚"),
"dress":dict(label="连衣裙与半裙",match="裙|旗袍",
    ask="站着和走动时，裙摆位置有何不同？",measure="肩宽、腰围、臀围和裙长",shot="拍正侧背和自然行走，再拍内衬、腰线或开衩。机位高度保持一致。",
    rule="没有打开内衬的画面就不下内衬结论。不要用转身替代日常走动，不保证不透、不走光。",detail="腰线、裙摆或开衩"),
"knit":dict(label="针织与毛衫",match="针织|毛衣|毛衫|开衫",
    ask="近看织纹和上身轮廓，有哪些选款线索？",measure="肩宽、胸围、衣长和洗护说明",shot="同一自然光下看织纹、袖口收边、垂放和上身。补洗标时避开个人信息。",
    rule="成分取自吊牌并人工核对。看图不能判断触感、扎肤、掉毛、起球、缩水与保暖效果。",detail="织纹或收边"),
"general":dict(label="通用服饰",match="",ask="买这件之前，最需要看清哪个位置？",measure="商品页实测数据和常穿单品尺寸",
    shot="同款同色拍全貌、侧后方、动作和一个局部，避免用不同款的素材说明同一个卖点。",
    rule="画面只支持可见事实。没有实测和衣标，不推荐具体尺码、不推测成分。",detail="细节或边缘")}
def category(p):
    v=p.get("category","auto")
    if v in BOOKS:return v
    return next((k for k in ["pants","dress","coat","knit","shirt"] if re.search(BOOKS[k]["match"],p["name"],re.I)),"general")
def strategy(p):
    key=category(p)
    return {"key":key,**{k:v for k,v in BOOKS[key].items() if k!="match"}}
def fit_line(view,mode,key):
    lower=key in ("pants","dress")
    base={
      "front":"放松站好，看看正面的轮廓。","side":"转到侧面，再看一次长度。",
      "detail":"近一点，看看边缘的做工。","cuff":"动一动，看活动时的变化。",
      "look":"退后一步，看看整身的搭配。","display":"挂起来，先看整体颜色。",
      "other":"换个角度，再看看整件。"}
    typed={
      "coat":{"front":"正面看看两边肩线的位置。","side":"侧后方也看一下肩线。","look":"把内搭一起放进画面里看。","detail":"拉近看，留意边缘的走线。","cuff":"抬起手，留意肩膀的位置。"},
      "shirt":{"front":"正面看看下摆落在哪里。","side":"侧过身，看看下摆的弧度。","detail":"领口放大一点，看清收边。","cuff":"再看看袖口落在手腕哪里。","look":"看看这件和下装的比例。"},
      "pants":{"front":"先看腰头到裤脚的比例。","side":"侧面看看裤脚落在哪里。","cuff":"走两步，留意裤脚的变化。","detail":"拉近一点，看清边缘的走线。","look":"鞋子和裤脚要放在一起看。"},
      "dress":{"front":"正面看看裙摆的落点。","side":"从侧面看看腰线的位置。","cuff":"走动时，留意裙摆的变化。","look":"穿上平时的鞋，再看裙长。"},
      "knit":{"detail":"镜头拉近，看看织纹的走向。","front":"放松肩膀，看看衣摆的位置。","side":"从侧面看看垂下来的轮廓。"}}
    return typed.get(key,{}).get(view,base[view])
def tailor(p,plan):
    from . import legacy
    # Keep approved storyboard copy for the two supplied fixtures.
    if p.get("sample") and plan.get("angle")==0 and plan["title"].find("｜")==-1:return plan
    mode=plan["mode"];store=mode=="store";key=category(p);info=BOOKS[key]
    name=p["name"];clips=plan["clips"]
    plan["title"]=(name+("｜到店怎么试穿" if store else "｜买前先看这几处"))[:64]
    start="到店试这件，先看哪儿？" if store else "准备下单？先把细节看清。"
    if len(name)<=8:start=("试"+name+"，先看哪儿？") if store else ("挑"+name+"，先看这处细节。")
    end=p.get(mode+"_cta") or ("来店试穿前，先问问可试的尺码。" if store else "选码前，用常穿的那件对照尺码表。")
    for i,c in enumerate(clips):
        if i==0:c["text"]=start
        elif i==len(clips)-1:c["text"]=end
        else:
            c["text"]=fit_line(c["kind"],mode,key)
            # Do not assign a named part to a generic close-up without evidence.
            if c["kind"]=="detail":
                match=re.search(r"领口|尖领|翻领|门襟|纽扣|贴袋|口袋|袖口|拉链|织纹|裤脚|腰头|内衬|腰线|下摆",c["description"])
                c["text"]="拉近看一眼"+match[0]+"的细节。" if match else "拉近看，边缘和走线更清楚。"
            if c["kind"]=="side" and key=="shirt" and "弧" not in c["description"]:c["text"]="从侧面看看下摆的位置。"
            if c["kind"]=="cuff" and not re.search("手|袖|抬|动|走",c["description"]):c["text"]="这个角度，再多看一眼。"
        if i not in (0,len(clips)-1) and one("asset",c["asset"])["type"]=="image" and (c["kind"]=="cuff" or legacy._action(c["text"])):
            c["text"]="看看照片里这个位置。"
        c["seconds"]=round(max(2,min(8,len(c["text"])/5.5+.42)),2)
    region=p["city"] if store else ""
    intro=(" · ".join(x for x in (region,name if name not in start else "") if x))
    plan.update(engine="一款双剪",caption=(intro+"｜" if intro else "")+start+" "+end,
      brief=info["rule"],reason=("用试穿与动作回答顾虑，观察有效咨询、到店数。" if store else "用细节与尺码核对减少选择困难，观察商品点击和订单数。"))
    return plan

def pair_preview(project,raw):
    from . import planning
    p=one("project",project)
    result={}
    for mode in MODES:
        conf=dict(kind="template",angle=0,assets=raw.get("assets"),time=raw.get("time"),date=raw.get("date"))
        plan=tailor(p,planning.build(project,mode,conf)[0])
        opt=plan["options"]
        opt.update(style="plain" if mode=="store" else "accent",music="linen" if mode=="store" else "soda")
        if p["id"]=="shirt":opt["resolution"]="1080"
        if p["id"]=="jacket" and mode=="shop" and plan["clips"][-1]["kind"]=="front":
            plan["clips"][-1]["start"]=.04
        result[mode]=dict(plan=plan,issues=planning.issues(plan,p))
    from . import legacy
    legacy.remember_preview(project,raw,result)
    return dict(pair=result,guide=strategy(p))
def confirm_pair(project,raw):
    from . import legacy
    return legacy.confirm_pair(project,raw)
