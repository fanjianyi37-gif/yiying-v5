"""Grounded plans -> editable shot list. No renderer invents prices or material from pixels."""
from __future__ import annotations
import copy,math,re,collections
from datetime import date,timedelta
from .core import KINDS,MODES,VOICE,MUSIC,ASPECTS,STYLE,Problem,one,many,save,uid,conn,txt,number,pick,day,clock,remove,safeid
from .metrics import insight
from .media import intersects_black
from .claims import norm,unsupported,size_check
from .intelligence import TTS_AVAILABLE
from . import legacy

# An angle carries a customer question, a visual order and a call to action.
ANGLES={
"store":[
 ("试穿第一眼","到店先试哪一步","试衣服，先别急着站好拍照。",["front","cuff","side","detail","look"],"带上常穿的搭配，到店试一试。"),
 ("一衣两看","换个角度再决定","正面看着喜欢，转过身呢？",["side","front","look","cuff","display"],"想看哪个角度？到店一起试。"),
 ("进店选款","从衣架到试衣镜","衣架上的样子，和穿上会一样吗？",["display","front","detail","side","look"],"来店里对着镜子看看差别。"),
 ("细节问答","近看再选","选衣服时，你会先看哪个细节？",["detail","cuff","front","look","display"],"想看哪个细节，来店里慢慢比。"),
 ("日常动作","试穿时加一个动作","站着合身，走动时也合适吗？",["cuff","side","front","detail","look"],"试的时候，做个最常用的动作。"),
 ("穿搭建议","用自己的衣服试搭","先想想，你会拿什么来搭它？",["look","side","detail","front","display"],"带上常穿的单品，到店配一套。"),
 ("周末试衣","给试衣留点时间","周末来试衣，记住这三个角度。",["display","front","side","detail","look"],"来之前可以先问问试穿安排。")],
"shop":[
 ("细节选款","买前先看这几个细节","下单前，把这件衣服拉近看。",["detail","cuff","side","front","look"],"下单前，和商品页尺码表核对一下。"),
 ("选码方法","选码前怎么量","别只照着平时的码数选。",["front","side","cuff","detail","look"],"用常穿那件的实测数据对尺码表。"),
 ("版型对照","换个角度看轮廓","只看正面，容易漏掉什么？",["side","look","front","detail","cuff"],"选码之前，记得看商品页实测数据。"),
 ("细节答疑","别只凭远景选","同一个款，拉近了再看一遍。",["cuff","detail","front","side","look"],"还有哪处想看清楚？可以先问。"),
 ("搭配选择","搭配前先对照","先看你衣柜里，哪一件能配它。",["look","detail","side","front","display"],"喜欢这个搭配，先核对款式再选码。"),
 ("款式复核","买前检查这几处","先看全貌，再看你在意的地方。",["display","detail","cuff","side","front"],"颜色和规格，以商品页实拍说明为准。"),
 ("上身回看","下单前的最后一眼","选好了？再回看一遍上身效果。",["front","detail","look","side","cuff"],"不确定的地方，先问清楚再决定。")]}
SAMPLE={
 ("shirt","store"):("同一件蓝衬衫，敞开还是扣上？",["front","cuff","side","look","display"],
 ["蓝衬衫，敞开穿还是扣上穿？","翻折后的袖口露出了手腕。","侧面能看到弧形下摆。","扣好纽扣，前摆收在裤腰里。","带上常穿的裤子，到店试试这两种。"]),
 ("shirt","shop"):("雾蓝衬衫，下单前看清这三处",["detail","cuff","side","look","front"],
 ["选蓝衬衫，先看这三个细节。","看看翻折后袖口的收边。","从侧面看，下摆有一道弧线。","再看领口和胸前的贴袋。","量一下常穿的衬衫，再对照尺码表。"]),
 ("jacket","store"):("试西装，抬一下手再决定",["cuff","front","look","detail","side"],
 ["试西装的时候，抬一下手。","穿好袖子，先让肩膀放松。","把翻领理平，看看肩线。","扣上纽扣，前襟有没有拉扯？","到店试穿时，也请人看看后领。"]),
 ("jacket","shop"):("米色西装，从贴袋看到肩线",["detail","look","cuff","side","front"],
 ["这件米色西装，先近看贴袋和扣子。","往上看，是翻领的形状。","抬手时，留意肩膀的位置。","再看侧面的肩线和后领。","选码前，量量自己的西装肩宽。"])}
GENERIC={
 "front":["先看正面，记住衣服的落点。","正面看，轮廓和预期一样吗？","先别收腹，放松看上身效果。"],
 "side":["再看侧面，留意轮廓的变化。","换到侧后方，看线条有没有堆起来。","从另一个角度看看长度。"],
 "detail":["拉近一点，看清边缘和做工。","这个细节，远看容易忽略。","把最在意的地方放大看清。"],
 "cuff":["动一动，看活动时的变化。","做一个平时常做的动作。","留意动起来时的松紧。"],
 "display":["放回陈列里，看一眼整体配色。","第一眼，你会留意哪个颜色？","离远一点，看看整件的轮廓。"],
 "look":["再看整身的比例。","和平时的搭配比一比。","这套搭配，日常会怎么穿？"],
 "other":["把这个角度也一起看进去。","换个距离，再确认一次。","看清你最关心的那个位置。"]}
ROLES=["开场","观察","对照","细节","补充","示范","确认","提示","行动"]
RELATED={"front":["look","cuff","side"],"look":["front","side","display"],"detail":["cuff","display"],"display":["look","front"],"cuff":["detail","front"],"side":["front","look"]}
def pool_for(project,selected=None):
    media=[m for m in reversed(many("asset",project)) if m["type"]!="audio" and m["enabled"]]
    if selected:
        if not isinstance(selected,list) or any(type(i)!=str for i in selected):raise Problem("素材选择无效。")
        if set(selected)-{m["id"] for m in media}:raise Problem("所选素材已停用或不属于本商品，请重新选择。")
        media=[m for m in media if m["id"] in selected]
    if not media:raise Problem("请先给这件商品添加至少一张照片或一段视频。")
    pool=[(a,i,s) for a in media for i,s in enumerate(a["shots"])
          if not intersects_black(a,s["start"],s["end"])]
    if not pool:raise Problem("选定片段存在连续黑屏，请核对可用时段或换一段素材。")
    return pool
def default_voice():
    import os
    return "none" if os.name=="nt" else "ting"
def default_options():
    return dict(voice="qwen" if TTS_AVAILABLE else default_voice(),music="linen",style="plain",resolution="720",fit="fit",volume=18,speed=1.0)
def options(raw,pid):
    opts={**default_options(),**(raw or {})}
    music=[x["id"] for x in many("asset",pid) if x["type"]=="audio" and x["enabled"]]
    result={}
    for key,values,desc in [("voice",VOICE,"旁白"),("music",[*MUSIC,*music],"配乐"),("style",STYLE,"字幕样式"),("resolution",ASPECTS,"清晰度"),("fit",["fit","crop"],"画幅")]:
        result[key]=pick(opts[key],values,desc)
    result["volume"]=number(opts["volume"],0,50,"音乐音量",True)
    result["speed"]=number(opts["speed"],.8,1.3,"语速")
    return result
def split_copy(text):
    text=txt(text,450)
    if not text:raise Problem("请先粘贴自己的文案。")
    lines=[]
    for row in re.split(r"[\n]+",text):
        for sentence in re.findall(r"[^。！？!?；;\n]+[。！？!?；;]*|[。！？!?；;]+",row):
            while len(sentence)>29:
                stop=max([sentence.rfind(x,10,29)+1 for x in "，、, "]+[0]) or 25
                lines.append(sentence[:stop]);sentence=sentence[stop:]
            if sentence.strip():lines.append(sentence)
    if len(lines)>12 or not lines:raise Problem("文案拆分后请控制在 1–12 镜。长段落可分两支视频。")
    return lines
def preferences(line,default):
    for k,r in [("detail","纽扣|口袋|走线|拉链|领口|细节|做工|面料|衣领"),("side","背部|后背|侧面|转身|侧身|后摆|后领"),("cuff","抬手|袖口|袖子|抬臂"),("look","全身|搭配|穿搭|裤腰"),("display","门店|衣架|店里|进店|挂拍"),("front","上身|正面|试穿")]:
        if re.search(r,line):return k
    return default
def create_clip(a,i,desired,line,pos,count,seconds=None):
    s=a["shots"][i]
    length=max(1,min(12,seconds)) if seconds is not None else max(1.5,min(8.5,round(0.5+len(line)/5.1,1)))
    duration=a["duration"]
    start=max(0,min(duration-length,max(s["start"],min(s["end"]-length,s["at"]-length*.45)))) if duration else 0
    if duration:
        start=max(s["start"],min(start,max(s["start"],s["end"]-.1)))
    return dict(asset=a["id"],shot=i,kind=s["kind"],expected=desired,description=s["description"],
       text=line,seconds=round(length,2),start=max(s["start"],round(start,3)),role="开场" if pos==0 else ("行动" if pos==count-1 else ROLES[min(7,pos)]))
def make(p,mode,idx,date_str,feedback,selected=None,copytext="",intervals=None,used=None,custom=False):
    pool=pool_for(p["id"],selected)
    mode=pick(mode,MODES,"用途");idx=int(idx)%7
    topic,title,hook,kinds,cta=ANGLES[mode][idx]
    kinds=list(kinds)
    name=p["name"]; fulltitle=f"{name}｜{title}"
    cta=p.get(mode+"_cta") or cta
    line_override=None
    source="门店模板" if mode=="store" else "电商模板"
    if idx==0 and (p["id"],mode) in SAMPLE and not selected:
        fulltitle,ks,lines=SAMPLE[p["id"],mode];kinds=list(ks);line_override=list(lines)
    if copytext:
        line_override=split_copy(copytext)
        kinds=[preferences(t,kinds[i%len(kinds)]) for i,t in enumerate(line_override)]
        fulltitle=name+"｜"+line_override[0][:25]
        topic="自有文案";source="文案配画面"
    elif intervals:
        if not isinstance(intervals,list) or not 2<=len(intervals)<=8:raise Problem("参考节奏应有 2–8 段。")
        intervals=[number(x,1,180,"镜头秒数") for x in intervals]
        kinds=[kinds[i%len(kinds)] for i in range(len(intervals))]
        source="参考节奏";line_override=None
    if not copytext and not intervals:
        # A small library can still make a useful short. No forced five repeated clips.
        if len(pool)<len(kinds):
            kinds=kinds[:min(max(len(pool),2),len(kinds))]
            line_override=None
        direction=feedback["direction"]
        if not custom and direction in ("hook","detail","short","action"):
            line_override=None
            if direction=="hook":kinds[0]="cuff";hook="试穿时，加一个平时常做的动作。"
            if direction=="detail":kinds[0]="detail";hook="这个细节，先拉近看。"
            if direction=="short":
                hook="先看这里。"
                if len(kinds)>3:kinds.pop(-2)
            if direction=="action" and not p.get(mode+"_cta"):cta=("到店前，先问能试哪个尺码。" if mode=="store" else "点开商品页，对一下具体尺码。")
    if intervals:source="参考节奏"
    picked=collections.Counter();picked_ids=collections.Counter();phashes=set();clips=[];used=used if used is not None else collections.Counter()
    for j,wanted in enumerate(kinds):
        def rank(e):
            a,i,s=e;k=s["kind"];aid=a["id"]
            score=48 if k==wanted else 15 if k in RELATED.get(wanted,[]) else 0
            if line_override and not copytext and p["id"]=="jacket" and wanted=="front":
                score+=30*int(a["name"].startswith("07" if mode=="shop" else "02"))
            if a["type"]=="video" and s["end"]-s["start"]<1.6:score-=7
            return score+s["score"]*.14-103*picked[(aid,i)]-21*picked_ids[aid]-min(13,2*used[(aid,i)])-(25 if s["phash"] in phashes else 0)
        # Repeating a specific request (e.g. 正面) should not silently send a
        # second line to a storefront just to avoid reuse.
        matches=[v for v in pool if v[2]["kind"]==wanted] if copytext and preferences(line_override[j],None) else []
        a,i,s=max(matches or pool,key=rank)
        key=(a["id"],i);picked[key]+=1;picked_ids[a["id"]]+=1;used[key]+=1;phashes.add(s["phash"])
        if line_override is not None and (copytext or s["kind"]==wanted):line=line_override[j]
        elif j==0:line=hook
        elif j==len(kinds)-1:line=cta
        else:
            line=GENERIC[s["kind"]][(idx+j)%3]
            if p["id"] not in ("shirt","jacket") and j==1:
                facts=[x.strip() for x in re.split(r"[、，,；;。\n]",p["facts"]) if 2<=len(x.strip())<=16]
                fact=next((x for x in facts if preferences(x,None)==s["kind"]
                          and ("不" not in x and "非" not in x and "无" not in x)),None)
                if fact:line="注意看"+fact+"。"
        if not copytext and a["type"]=="image" and legacy._action(line) and not (j==len(kinds)-1 and p.get(mode+"_cta")):
            line="从照片里看看这个位置。"
        clip=create_clip(a,i,wanted,line,j,len(kinds),intervals[j] if intervals else None)
        if matches and a["type"]=="video" and picked[key]>1:
            same=[c for c in clips if (c["asset"],c["shot"])==key]
            if sum(c["seconds"] for c in same)+clip["seconds"]<=s["end"]-s["start"]:
                cursor=s["start"]
                for part in [*same,clip]:
                    part["start"]=cursor
                    cursor=round(cursor+part["seconds"],6)
        clips.append(clip)
    region=(p.get("city","") if mode=="store" else "")
    subject=(region+"试穿" if mode=="store" else "选款细节")
    words=[region+name,name+("试穿" if mode=="store" else "上身效果"),name+("搭配" if mode=="store" else "怎么选码")]
    tags=[f"#{re.sub(r'[^一-鿿A-Za-z0-9]','',w)[:24]}" for w in [name,subject,"日常穿搭" if mode=="store" else "选码参考"]]
    start=clips[0]["text"]
    prefix="" if name in start or (line_override and not copytext and p.get("sample")) else name+"，"
    if region and region not in start:prefix=region+(" · " if not prefix else "")+prefix
    caption=prefix+start+(" "+clips[-1]["text"] if len(clips)>1 else "")
    plan=dict(id=uid(),project=p["id"],mode=mode,date=day(date_str),time=p.get("time","19:30"),angle=idx,topic=topic,title=fulltitle[:64],engine=source,caption=caption,keywords=" · ".join(words),tags=" ".join(dict.fromkeys(tags)),clips=clips,options=default_options(),reason=feedback.get("reason",""),version=1,brief="",status="draft")
    return legacy.bind(plan,p,pool,own_copy=bool(copytext))
def build(project,mode,settings):
    p=one("project",project)
    if p.get("entity")=="account":raise Problem("请从账号工作台创建内容。",409)
    from .apparel import category,fit_line
    feedback=insight(many("metric",project),mode)
    kind=pick(settings.get("kind","week"),["week","template","copy","director","reference"],"创作方式")
    start=date.fromisoformat(day(settings.get("date") or date.today().isoformat()))
    idx=number(settings.get("angle",0),0,6,"模板",True)
    angles=list(range(7)) if kind=="week" else [idx]
    if kind=="week" and feedback["direction"]=="topic":
        match=next((i for i,a in enumerate(ANGLES[mode]) if a[0]==feedback["topic"]),None)
        if match is not None:angles.remove(match);angles.insert(0,match)
    used=collections.Counter()
    for r in many("render",project,limit=12):
        for c in r["plan"]["clips"]:used[(c["asset"],c["shot"])]+=1
    out=[]
    for j,angle in enumerate(angles):
        cp=txt(settings.get("copy",""),450) if kind=="copy" else ""
        if kind=="copy" and not cp:raise Problem("请粘贴文案。")
        intervals=settings.get("intervals") if kind=="reference" else None
        if kind=="reference" and not intervals:raise Problem("请导入参考视频分析节奏。")
        # Keep three comparison days when a previous week suggested an intervention.
        f=feedback
        if kind=="week" and j%2 and feedback["direction"] in ("detail","hook","short","action"):
            f={"direction":"base","reason":"对照日，保留原结构。"+feedback["reason"]}
        plan=make(p,mode,angle,(start+timedelta(days=j)).isoformat(),f,settings.get("assets"),cp,intervals,used,kind!="week")
        if not p.get("sample") and not cp:
            category_key=category(p)
            for c in plan["clips"][1:-1]:
                if c["text"] in GENERIC[c["kind"]] and category_key!="general" and angle%2==0:
                    label=c["kind"]
                    if label not in ("detail","cuff") and not (category_key=="shirt" and label=="side" and "弧" not in c["description"]):
                        candidate=fit_line(label,mode,category_key)
                        if not legacy._action(candidate) or one("asset",c["asset"])["type"]!="image":
                            c["text"]=candidate
        plan["brief"]=txt(settings.get("brief",""),500)
        if kind=="reference":plan["options"].update(voice="none")
        if settings.get("time"):plan["time"]=clock(settings["time"])
        out.append(plan)
    return out
def issues(plan,p=None):
    if plan.get("account"):
        from . import accounts
        return accounts.issues(plan)
    p=p or one("project",plan["project"])
    assets={a["id"]:a for a in many("asset",p["id"])}
    warnings=[];block=[]
    mid=plan["options"]["music"]
    if mid not in MUSIC:
        music=assets.get(mid,{})
        if not music.get("enabled") or music.get("type")!="audio":
            block.append("当前配乐已删除或停用，请更换配乐。")
    clips=plan["clips"];seen=set()
    if len({(c["asset"],c["shot"]) for c in clips})<4 and sum(len(a["shots"]) for a in assets.values() if a["enabled"])<=3 and len(clips)>1:
        warnings.append("本款目前只有少量镜头。连续七天制作可能重复，建议补拍另一种穿法或顾客常问的细节。")
    for i,c in enumerate(clips,1):
        a=assets.get(c["asset"])
        if not a or not a["enabled"]:block.append(f"第 {i} 镜的素材已停用，请换镜头。");continue
        if not 0<=c["shot"]<len(a["shots"]):block.append(f"第 {i} 镜片段已变化，请换镜头。");continue
        if a["shots"][c["shot"]]["kind"]!=c["kind"] or a["shots"][c["shot"]]["description"]!=c.get("description",""):
            warnings.append(f"第 {i} 镜分类或描述有更新，请重新核对文案和画面。")
        if not c.get("text","").strip() and plan["options"]["voice"] not in ("none","original"):block.append(f"第 {i} 镜缺少旁白。")
        if c["kind"]=="other":warnings.append(f"第 {i} 镜未分类，请核对画面。")
        elif c["expected"]!=c["kind"]:warnings.append(f"第 {i} 镜建议补拍{KINDS[c['expected']]}，当前用{KINDS[c['kind']]}替代。")
        if a["type"]=="video" and c["start"]+c["seconds"]>a["duration"]+.1:warnings.append(f"第 {i} 镜原片偏短，结尾可能停帧。")
        if a["type"]=="video" and len(a["shots"])>0:
            s=a["shots"][c["shot"]]
            if c["start"]<s["start"]-.05 or c["start"]+c["seconds"]>s["end"]+.05:
                warnings.append(f"第 {i} 镜长于选定片段，超出部分将定格在最后可用帧，不会继续取原声。请核对起点或缩短时长。")
        if (c["asset"],c["shot"]) in seen:warnings.append("有重复镜头，建议补充另一角度。")
        seen.add((c["asset"],c["shot"]))
        if a.get("quality",100)<48:warnings.append(f"第 {i} 镜可能模糊或曝光异常。")
    text="\n".join([plan["title"],plan["caption"],plan["tags"],plan["keywords"],*[c["text"] for c in clips]])
    banned=[k.strip() for k in re.split("[、,，\\n；;]",p.get("avoid","")) if k.strip()]
    hit=[k for k in banned if norm(k) in norm(text)]
    if hit:block.append("命中商品禁用词，请修改后导出："+"、".join(hit))
    if re.search("完全不透|绝不透|不闷汗|透气不闷|一洗就|水洗不缩|完全不皱|不扎肤|不掉毛|抗皱|不缩水|零色差|不变形|无色差",norm(text)):
        warnings.append("请逐项核对透光、触感、洗护或色差等说法。仅看试穿画面无法证实这些效果。")
    if re.search("全网最低|百分百|保证显瘦|绝对不起球|包瘦|最便宜|第一品牌|永久不起球|闭眼入|零风险",norm(text)):block.append("请删去绝对化或无法验证的承诺。")
    if re.search(r"[\U0001f000-\U0001faff]",plan["title"]+"".join(c["text"] for c in clips)):
        warnings.append("封面或字幕的彩色表情可能显示为方框，建议改用汉字。")
    if plan["options"]["voice"]=="qwen" and sum(len(c["text"]) for c in clips)>128:block.append("本地自然女声只支持 128 字以内，请精简文案或换用系统音色。")
    if plan["options"]["voice"] in ("none","original") and plan["options"]["style"]=="none" and any(c["text"] for c in clips):warnings.append("已关闭合成旁白与画面字幕，分镜文字只存入字幕文件。")
    if re.search("排名第一|销量第一|全市第一|全省第一|全国第一|全国首家|最强|顶级品牌|显高挑|显高显瘦",norm(text)):
        warnings.append("含排名、外观效果或极限用语，需核实依据，建议删掉或改成可见细节。")
    if re.search(r"(?:[零〇一二三四五六七八九十百千万两]+(?:元|块钱)|(?:售价|只卖|仅售|到手价)[零〇一二三四五六七八九十百千万两]+)",text):
        block.append("请用阿拉伯数字标注售价并在商品档案确认，避免中文数字错价。")
    for size in re.findall(r"(?<![a-z])(?:xxxs|xxs|xs|s|m|l|x{1,5}l|[2-6]xl)(?=码|号|的?(?:肩宽|胸围|衣长|腰围|臀围))",norm(text)):
        if not re.search(r"(?<![a-z])"+re.escape(size)+r"(?![a-z])",norm((p.get("sale_binding") or p).get("sizes",""))):
            block.append("商品档案未提供 "+size.upper()+" 码信息。")
    if plan["options"]["voice"]=="original" and not any(assets.get(c["asset"],{}).get("audio") for c in clips):warnings.append("所选镜头没有现场音，成片仅有背景音乐或静音。")
    if p.get("sample"):warnings.append("示例仅供试剪，正式发布前请换用自有或获授权的商品素材。")
    if plan["mode"]=="shop" and not p["sizes"]:warnings.append("未填实测尺码，请勿承诺具体选码结果。")
    return legacy.supplement(plan,p,assets,{"warnings":list(dict.fromkeys(warnings)),"block":list(dict.fromkeys(block))})
def edit_plan(old,data):
    p=copy.deepcopy(old)
    for field,n in [("title",64),("topic",70),("keywords",220),("tags",200),("caption",400),("brief",500)]:
        if field in data:p[field]=txt(data[field],n)
    if not p["title"]:raise Problem("请填写标题。")
    if "time" in data:p["time"]=clock(data["time"])
    if "date" in data:p["date"]=day(data["date"])
    p["options"]=options(data.get("options",p["options"]),p["project"])
    if "clips" in data:
        rows=data["clips"]
        if not isinstance(rows,list) or not 1<=len(rows)<=12:raise Problem("请保留 1–12 个镜头。")
        result=[]
        for i,row in enumerate(rows):
            if not isinstance(row,dict):raise Problem("分镜格式需要是列表。")
            a=one("asset",safeid(row.get("asset","")))
            if "source_scope" in old and a["id"] not in old["source_scope"]:
                raise Problem(f"第 {i+1} 镜超出最初选定的素材范围，请重新选材建稿。")
            if a["project"]!=p["project"] or a["type"]=="audio" or not a["enabled"]:raise Problem(f"第 {i+1} 镜必须选用本款已启用的图片或视频。")
            idx=number(row.get("shot",0),0,len(a["shots"])-1,"片段索引",True)
            expected=pick(row.get("expected",a["shots"][idx]["kind"]),KINDS,"目标镜头")
            c=create_clip(a,idx,expected,txt(row.get("text",""),72),i,len(rows),number(row.get("seconds",3),1,12,"镜头秒数"))
            c["start"]=number(row.get("start",c["start"]),0,max(0,a["duration"]-.1),"起始时间")
            if intersects_black(a,c["start"],min(a["shots"][idx]["end"],c["start"]+c["seconds"])) or (
                    a.get("black_ranges") and any(l<=c["start"]<r for l,r in a["black_ranges"])):
                raise Problem(f"第 {i+1} 镜起点或所选内容为连续黑屏，请改选可用时段。")
            result.append(c)
        p["clips"]=result
    p["status"]="draft"
    return legacy.edited(old,p,data)
def commit(plans):
    with conn(True) as db:
        for p in plans:
            one("project",p["project"],db)
            save("plan",p,db)
    return [p["id"] for p in plans]

