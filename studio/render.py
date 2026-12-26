"""An immutable per-render edit decision list, export MP4, cover, SRT, audio and copy."""
from __future__ import annotations
from pathlib import Path
import hashlib,json,math,os,re,shutil,tempfile,zipfile,time
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from .core import HOME,ROOT,TEMP,OUTPUT,MODES,MUSIC,VOICE,Problem,save,one,many,uid,now,dumps,conn
from .media import ff,ff_input,metadata,media_path,verify_work,HDR_TO_SDR,require_picture
from .sound import SR,generate_voice,mix
from .planning import issues
FPS=30
FONT="/System/Library/Fonts/Hiragino Sans GB.ttc"
LATIN="/System/Library/Fonts/Avenir Next.ttc"
OUTPUTS={"movie":"成片.mp4","cover":"封面.jpg","sub":"字幕.srt","copy":"发布文案.txt","timeline":"分镜.json","audio":"混音.wav","package":"发布包.zip"}
def font(px,bold=True,en=False):
    if os.name=="nt":
        fontfile=ROOT.parent/"fonts"/"NotoCJK.otf"
        if not fontfile.exists():fontfile=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/"msyh.ttc"
        return ImageFont.truetype(str(fontfile),max(10,int(px)))
    return ImageFont.truetype(LATIN if en else FONT,max(10,int(px)),index=(2 if bold else 7) if en else (2 if bold else 0))
def wrap(line,f,maxwidth):
    # Shape whole Chinese clusters at the display size, keep punctuation with preceding letters.
    lines=[]
    for part in line.splitlines():
        cur=""
        for char in part:
            if f.getlength(cur+char)>maxwidth and cur:
                if char in "，。；！？、：,?!.":
                    lines.append(cur+char);cur="";continue
                lines.append(cur);cur=""
            cur+=char
        if cur.strip():lines.append(cur.strip())
    return lines
_PAIRS=frozenset(("衬衫","袖口","喜欢","口袋","肩线","西装","弧形","下摆","领口","胸前","贴袋","前襟","纽扣","扣上","拿起","位置","试穿","选码","穿搭","常穿","细节","后领","蓝衬","衣服","尺码","自己","看看","一下","抬手","米色","口味","忌口","条件","数量","报价","木料","木板","板宽","取餐","窗口","核对","图纸","记录","主理","带上","确认","店里","钥匙","陈列","水洗","晾晒","番茄","鸡蛋","顾客","明信","信片","开店","走进","为什么","这家","今天","这个","底部","这里","有一","手腕","位置","里面","袖长","木架","缝纫","料架","穿上","休息","落点","设计","街坊","轮廓","来访","发带","锅铲","计数","衣架","卷帘","帘门","门口","雪山","客流","打扫","衣店","餐馆"))
_PUNCT="，。？！：、；｜,.!?;:）】”》"
def balance(text,f,w):
    """Minimize uneven lines, orphan words and punctuation without changing any characters."""
    if f.getlength(text)<=w:return [text]
    from functools import lru_cache
    width=lru_cache(maxsize=None)(f.getlength)
    n=len(text)
    prefix=[0.]
    for ch in text:prefix.append(prefix[-1]+width(ch))
    limit=max(1,float(w));total=prefix[-1]
    # Score all feasible breakpoints. Verify real shaped width before returning.
    minimum=max(2,math.ceil(f.getlength(text)/limit))
    for count in range(minimum,min(minimum+2,n+1)):
        target=total/count
        choices={0:(0,[])}
        for k in range(1,count+1):
            nxt={}
            for i,(score,parts) in choices.items():
                for j in range(i+1,n+1):
                    size=prefix[j]-prefix[i]
                    if size>limit*1.09:break
                    if (j==n)!=(k==count) or n-j<count-k:continue
                    if j<n and (text[j] in _PUNCT or text[j-1] in "（【“《"):continue
                    if total-prefix[j]>(count-k)*limit*1.09:continue
                    part=text[i:j]
                    if size>limit*.94 and width(part)>limit:continue
                    cost=score+((size-target)/limit)**2
                    if len(part.rstrip(_PUNCT))<=1:cost+=4
                    if j<n:
                        if text[j-1] in "。？！；.!?":cost-=.5
                        elif text[j-1] in "，：、｜,":cost-=.26
                        if text[j-1:j+1] in _PAIRS or any(text[max(0,j-a):j-a+3]=="为什么" for a in (1,2) if j>=a):cost+=1.6
                        if re.fullmatch(r"[a-zA-Z0-9.][a-zA-Z0-9%]",text[j-1:j+1]):cost+=2
                    if j not in nxt or cost<nxt[j][0]:nxt[j]=(cost,parts+[part])
            choices=nxt
        if n in choices and all(width(part)<=limit for part in choices[n][1]):return choices[n][1]
    return wrap(text,f,w)
def screen_graphics(plan,p,w,h,i,cover=False):
    """Transparent typography only; footage stays unfiltered."""
    img=Image.new("RGBA",(w,h));d=ImageDraw.Draw(img)
    def scale(n):return int(n*w/720)
    style=plan["options"]["style"]
    ink="#132E27"; ivory="#FFFDF4";mint="#D4F4A8"
    if p.get("demo") or p.get("sample") or plan["options"]["voice"]=="qwen" or plan.get("engine")=="本地 AI 导演" or plan.get("account",{}).get("method")=="ai":
        if p.get("demo"):note="演示素材"+(" · AI 配音" if plan["options"]["voice"]=="qwen" else "")
        elif p["id"]=="shirt":note="AI 生成画面 · 示例"
        elif p.get("sample"):note="试剪示例"+(" · AI 配音" if plan["options"]["voice"]=="qwen" else "")
        else:note="AI 合成配音" if plan["options"]["voice"]=="qwen" else "AI 辅助创作"
        small=font(scale(18),False)
        x,y=scale(34),scale(56)
        if p.get("demo"):x=round(w-small.getlength(note)-scale(62))
        d.rounded_rectangle((x,y,x+small.getlength(note)+scale(28),y+scale(36)),radius=scale(10),fill=(12,22,18,152))
        d.text((x+scale(14),y+scale(17)),note,font=small,fill=ivory,anchor="lm")
    if not cover and style=="none":return img
    text=" ".join((plan["title"] if cover else plan["clips"][i]["text"]).split())
    if not text.strip():return img
    size=64 if cover else (49 if i==0 else 43)
    limit=scale(596 if cover else 568)
    for n in range(size,22,-1):
        f=font(scale(n));lines=balance(text,f,limit)
        if len(lines)<=(4 if cover else 2) or (len(lines)<=3 and n<33):break
    step=int(f.size*1.37)
    if cover:
        y=round(h*.755)-step*(len(lines)-1)
        base=y-scale(125)
        grad=np.zeros((h,w,4),dtype=np.uint8);grad[:,:,0:3]=[9,20,17]
        grad[:,:,3]=(np.clip(np.arange(h)-base+scale(120),0,scale(405))/scale(405)*185).astype(np.uint8)[:,None]
        img=Image.alpha_composite(img,Image.fromarray(grad));d=ImageDraw.Draw(img)
        if p.get("entity")=="account":
            label=plan["account"]["badge"]
            if not isinstance(label,str) or not 1<=len(label)<=4:raise Problem("请用一到四个字的封面标记。")
        else:label="试穿手记" if plan["mode"]=="store" else "选款笔记"
        d.rounded_rectangle((scale(48),y-scale(105),scale(194),y-scale(58)),radius=scale(7),fill=mint)
        d.text((scale(121),y-scale(82)),label,font=font(scale(25)),fill=ink,anchor="mm")
        for j,line in enumerate(lines):d.text((scale(48),y+j*step),line,font=f,fill=ivory,anchor="lm",stroke_width=max(1,scale(1)))
        return img
    y=round(h*(.735 if len(lines)<=2 else .705))-int((len(lines)-1)*step*.5)
    if style=="plain":
        grad=np.zeros((h,w,4),dtype=np.uint8)
        grad[:,:,:3]=[10,16,17]
        center=round(h*.75)
        grad[:,:,3]=(np.exp(-((np.arange(h)-center)/(h*.131))**2)*123).astype(np.uint8)[:,None]
        img=Image.alpha_composite(img,Image.fromarray(grad));d=ImageDraw.Draw(img)
    for j,line in enumerate(lines):
        cy=y+j*step;cx=round(w*.477);tw=f.getlength(line);pad=scale(14)
        if style=="accent":
            d.rounded_rectangle((cx-tw/2-pad,cy-step*.47,cx+tw/2+pad,cy+step*.47),scale(7),fill=mint if j==0 else ivory)
            d.text((cx,cy-scale(2)),line,font=f,fill=ink,anchor="mm")
        else:
            d.text((cx,cy+scale(2)),line,font=f,fill="#162220",anchor="mm",stroke_width=max(1,scale(3)),stroke_fill=(0,0,0,65))
            d.text((cx,cy),line,font=f,fill=ivory,anchor="mm",stroke_width=max(1,scale(1)),stroke_fill=(20,21,20,195))
    return img
def footage_filter(a,w,h,opt,n,i):
    pre="[0:v]"
    if a.get("hdr"):pre+=HDR_TO_SDR
    ratio=a["width"]/max(1,a["height"])
    crop=opt["fit"]=="crop" or abs(ratio-w/h)<.02
    if crop:
        if a["type"]=="image":
            # The subject is stationary; this is a photo slideshow with a small camera push.
            zoom=f"1.01+0.047*on/{n}" if i%2==0 else f"1.057-0.047*on/{n}"
            return pre+f"scale={w*3}:{h*3}:force_original_aspect_ratio=increase,crop={w*3}:{h*3},zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s={w}x{h}:fps={FPS},setsar=1"
        return pre+f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    # Keep the complete horizontal frame. Avoid cutting off cuffs, feet and faces.
    return pre+f"split=2[bg][fg];[bg]scale={w//3}:{h//3}:force_original_aspect_ratio=increase,crop={w//3}:{h//3},boxblur=15:2,eq=brightness=-0.09,scale={w}:{h},setsar=1[back];[fg]scale={w}:{h}:force_original_aspect_ratio=decrease,setsar=1[front];[back][front]overlay=(W-w)/2:(H-h)/2,setsar=1"
def source_range(clip,a):
    """Use [in, out) of the approved source. The duration of narration never widens it."""
    if a["type"]=="image":return 0.,0.
    shot=a["shots"][clip["shot"]]
    for key in ("start","seconds","proof_start","proof_end"):
        value=clip.get(key)
        if value is None and key.startswith("proof_"):continue
        if type(value) not in (float,int) or not math.isfinite(value) or value<0:
            raise Problem("镜头时间不是有效的非负数，请核对核准片段和起止时间。")
    start=max(0.,clip["start"],shot["start"])
    end=min(clip["start"]+clip["seconds"],shot["end"],a["duration"])
    if clip.get("proof_end") is not None:end=min(end,clip["proof_end"])
    if clip.get("proof_start") is not None:start=max(start,clip["proof_start"])
    for cut in a.get("hard_cuts",()):
        if start<cut<end:
            end=cut
            break
    if end-start<.000001:
        raise Problem("镜头起点和已核准片段没有交集，请重新选择起止时间。")
    if a.get("fps") and start>a["duration"]-1/a["fps"]+.001:
        raise Problem("镜头起点晚于最后一帧，请把起点提前。")
    require_picture(a,start,end)
    return start,end

def bounded_input(u):
    # Decoder limit as well as filter trim. Trim first, then scale/pad or clone.
    return ["-ss",f'{u["start"]:.6f}',"-t",f'{u["end"]-u["start"]:.6f}',*ff_input(media_path(u["a"]))]

def bounded_filter(u,chain):
    return chain.replace("[0:v]",f'[0:v]trim=end={u["end"]-u["start"]:.6f},setpts=PTS-STARTPTS,',1)

def compose_shot(folder,plan,p,u,i,w,h):
    a=u["a"];clip=plan["clips"][i];n=u["frames"]
    src=media_path(a)
    overlay=folder/f"type{i}.png"
    screen_graphics(plan,p,w,h,i).save(overlay)
    if a["type"]=="image":
        single=plan["options"]["fit"]!="crop" and abs(a["width"]/a["height"]-w/h)>=.02
        args=(["-loop","1","-framerate",str(FPS)] if single else [])+ff_input(src)
    else:args=bounded_input(u)
    chain=footage_filter(a,w,h,plan["options"],n,i)
    if a["type"]=="video":chain=bounded_filter(u,chain)
    chain+=f",setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={n/FPS+1:.3f},fps={FPS},trim=end_frame={n},setpts=N/({FPS}*TB),format=yuv420p[v];[v][1:v]overlay=0:0:format=auto,format=yuv420p[final]"
    dest=folder/f"part{i}.mp4"
    ff(*args,*ff_input(overlay),"-filter_complex_threads","3","-filter_complex",chain,"-map","[final]","-an","-c:v","libx264","-threads","5","-pix_fmt","yuv420p","-crf","17","-preset","veryfast","-frames:v",n,"-video_track_timescale","90000",dest,timeout=180)
def stamp(frame):
    n=round(frame*1000/FPS)
    return f"{n//3600000:02d}:{n//60000%60:02d}:{n//1000%60:02d},{n%1000:03d}"
def capcut_caption(text,width=15):
    if len(text)<width+1:return text
    font_=font(30);return "\n".join(balance(text,font_,width*30))
def publication(plan,p):
    review=("核对内容依据、素材授权、音乐、人物同意和画面字幕。" if p.get("entity")=="account"
            else "核对商品、素材授权、音乐、人物同意和画面字幕。")
    slot=plan["date"]+" "+plan["time"]
    if p.get('demo') or p.get('sample'):
        timing="演示排期，仅供练习，未预约发布"
    elif slot<=now()[:16].replace("T"," "):
        timing="原计划时间已到或已过，请另选时间。未预约发布"
    else:
        timing="原计划时间，未预约发布。使用前请再核对日期"
    section=[plan["title"],"",plan["caption"],plan["tags"],"","搜索词参考",plan["keywords"],"",
      timing,slot,"","发布前复核",
      review+"在平台官方端确认内容，按实际使用情况声明 AI 生成或合成。"]
    if p.get("demo"):section.append("演示素材，仅供本地试用，不可作为真实发布内容。")
    elif p.get("sample"):section.append("本片只供流程演示，正式发布前请换用自己的真实商品与授权素材。")
    return "\n".join(section)

def make_cover(folder,plan,p,u,w,h):
    # Decode the same first approved frame as the body. A seek with fallback to t=0
    # would show an unrelated, possibly unlicensed shot on a short or late selection.
    a=u["a"]
    args=bounded_input(u) if a["type"]=="video" else ff_input(media_path(a))
    params=footage_filter(dict(a,type="video"),w,h,plan["options"],1,0)
    if a["type"]=="video":params=bounded_filter(u,params)
    aux=folder/"cover_typo.png"
    screen_graphics(plan,p,w,h,0,True).save(aux)
    ff(*args,*ff_input(aux),"-filter_complex",params+"[v];[v][1:v]overlay=format=auto,format=yuvj420p[out]","-map","[out]","-frames:v","1","-q:v","2",folder/OUTPUTS["cover"])

def render(plan,progress=lambda *args:None):
    from . import delivery
    begin=time.monotonic()
    delivery.validate(plan)
    p=one("project",plan["project"]);checks=issues(plan,p)
    if checks["block"]:raise Problem("；".join(checks["block"]))
    if shutil.disk_usage(OUTPUT).free<800*1024**2:raise Problem("可用磁盘不足 800 MB。请先释放空间。")
    voicespec=plan["options"]["voice"];w=int(plan["options"]["resolution"]);h=w*16//9
    rid=uid()
    progress(3,"检查原片与商品资料")
    with tempfile.TemporaryDirectory(dir=TEMP,prefix="cut-") as wd:
        folder=Path(wd)
        assets=[one("asset",c["asset"]) for c in plan["clips"]]
        sources={a["id"]:a for a in assets}
        music=plan["options"]["music"]
        if music not in MUSIC:sources[music]=one("asset",music)
        hashes={key:verify_work(a) for key,a in sources.items()}
        voices=generate_voice(folder,plan,progress)
        cursor=0;subs=[];units=[];edits=[];notes=[]
        for i,(c,a,voice) in enumerate(zip(plan["clips"],assets,voices)):
            sec=max(c["seconds"],.27+len(voice)/SR if voice is not None else 0)
            n=math.ceil(sec*FPS)
            start,end=source_range(c,a)
            if a["type"]=="video":
                if start>c["start"]+.000001:
                    notes.append(f"第 {i+1} 镜已从核准片段起点 {start:.3f} 秒取材。")
                if n/FPS-(end-start)>1/FPS+.001:
                    notes.append(f"第 {i+1} 镜在核准出点 {end:.3f} 秒停帧 {n/FPS-(end-start):.2f} 秒，原声到此为止。可缩短文案或补镜。")
            units.append(dict(a=a,frames=n,start=start,end=end))
            edits.append(dict(index=i+1,source=a["name"],asset_id=a["id"],sha256=a["sha"],
                       work_sha256=hashes[a["id"]],source_in=round(start,6),source_out=round(end,6),
                       proof_id=c.get("proof_id"),kind=a["type"],start_frame=cursor,frames=n,
                       start_sec=round(cursor/FPS,3),end_sec=round((cursor+n)/FPS,3),text=c["text"],role=c["role"]))
            if c["text"]:
                subs.append(f"{len(subs)+1}\n{stamp(cursor)} --> {stamp(cursor+n)}\n{capcut_caption(c['text'])}\n")
            cursor+=n
        if cursor/FPS>155:raise Problem("这版超过 155 秒，请拆成几条短片。")
        mix_used=mix(folder,plan,units,voices)
        for i,u in enumerate(units):
            progress(int(31+i*52/len(units)),f"剪辑第 {i+1} / {len(units)} 镜")
            compose_shot(folder,plan,p,u,i,w,h)
        (folder/"parts.txt").write_text("".join(f"file 'part{i}.mp4'\n" for i in range(len(units))))
        progress(85,"合并画面、旁白和音乐")
        movie=folder/OUTPUTS["movie"]
        ff("-f","concat","-safe","1","-i","parts.txt","-i","mix.wav","-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","160k","-ar",SR,"-t",f"{cursor/FPS:.6f}","-movflags","+faststart",movie,cwd=folder)
        meta=metadata(movie)
        if (not meta["audio"] or meta["frames"]!=cursor or abs(meta["duration"]-cursor/FPS)>.04
            or abs(meta["audio_duration"]-cursor/FPS)>.06 or (meta["width"],meta["height"])!=(w,h)):
            raise Problem("成片帧数或音画时长校验未通过，未保存。请检查原片或调整镜头起点重试。")
        progress(91,"生成封面、字幕和发布包")
        make_cover(folder,plan,p,units[0],w,h)
        (folder/OUTPUTS["sub"]).write_text("\n".join(subs))
        (folder/OUTPUTS["copy"]).write_text(publication(plan,p))
        timeline=dict(version=2,fps=FPS,size=[w,h],title=plan["title"],edits=edits,
                      mode=MODES.get(plan["mode"],plan["mode"]),options=plan["options"],notes=notes)
        if p.get("entity")=="account":
            timeline["account"]={k:plan["account"].get(k) for k in ("industry","topic","goal","products","revision")}
            timeline["mode"]=plan["account"].get("channel_label") or "账号创作"
        (folder/OUTPUTS["timeline"]).write_text(json.dumps(timeline,ensure_ascii=False,indent=2))
        (folder/"mix.wav").rename(folder/OUTPUTS["audio"])
        for k in ("movie","sub","copy","cover","timeline","audio"):
            if not (folder/OUTPUTS[k]).is_file():raise Problem("有输出文件未生成，请重试。")
        with zipfile.ZipFile(folder/OUTPUTS["package"],"w",zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            for k,v in OUTPUTS.items():
                if k!="package":z.write(folder/v,arcname=v)
        dest=OUTPUT/rid
        dest.mkdir(mode=0o700)
        try:
            for v in OUTPUTS.values():os.replace(folder/v,dest/v)
            r=dict(id=rid,project=p["id"],plan=plan,plan_id=plan["id"],mode=plan["mode"],title=plan["title"],duration=meta["duration"],width=w,height=h,bytes=(dest/OUTPUTS["movie"]).stat().st_size,elapsed=round(time.monotonic()-begin,2),status="ready",notes=notes,audio=list(mix_used),segments=edits)
            with conn(True) as db:
                delivery.validate(plan,db)
                for a in sources.values():verify_work(a)
                old=one("plan",plan["id"],db,False)
                save("render",r,db)
                if old and old["version"]==plan["version"]:
                    old.update(status="ready",render_id=rid)
                    save("plan",old,db)
                delivery.completed(plan,r,db)
        except BaseException:
            shutil.rmtree(dest,ignore_errors=True);raise
        return r

