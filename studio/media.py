"""Local-only media ingest. Do not feed untrusted playlists or URLs to decoders."""
from __future__ import annotations
import base64, hashlib, io, json, math, os, re, shutil, subprocess, tempfile
from pathlib import Path
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener
from .core import (tool,HOME, MEDIA, TEMP, ROOT, KINDS, project_info, Problem, uid, save, one, many, remove, conn, safeid, txt, pick, now, cached)
register_heif_opener()
Image.MAX_IMAGE_PIXELS=60_000_000
cv2.setNumThreads(2)
MAX_FILE=750*1024*1024
VIDEO_EXT={".mp4",".mov",".m4v",".webm",".mkv",".avi"}
IMAGE_EXT={".jpg",".jpeg",".png",".webp",".heic",".heif",".avif",".bmp"}
AUDIO_EXT={".mp3",".aac",".wav",".m4a",".flac",".aiff",".ogg"}
ALLOWED=VIDEO_EXT|IMAGE_EXT|AUDIO_EXT
def run(args,timeout=150,cwd=None,stdin=None):
    try:
        r=subprocess.run([str(x) for x in args],cwd=cwd,input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError,subprocess.TimeoutExpired) as exc:raise Problem("本机处理超时或缺少工具，请检查 "+Path(str(args[0])).name+" 并换短素材重试。") from exc
    if r.returncode:
        msg=r.stderr.decode("utf-8","replace").strip().splitlines()
        raise Problem("媒体处理失败，请检查文件是否可播放。"+(" "+msg[-1][-160:] if msg else ""))
    return r.stdout
def ff(*args,**kw):
    return run([tool("ffmpeg"),"-hide_banner","-loglevel","error","-nostdin","-y",*args],**kw)
def ff_input(path):
    return ["-protocol_whitelist","file,pipe","-i",str(path)]
def metadata(path,strict=False):
    args=[tool("ffprobe"),"-v","error","-protocol_whitelist","file,pipe"]
    if strict:args+=["-format_whitelist","mov,matroska,webm,avi,mp3,wav,aac,flac,ogg,aiff,mp4,m4a,3gp,3g2,mj2"]
    try:
        data=json.loads(run([*args,"-show_format","-show_streams","-of","json",path],timeout=18))
        streams=data["streams"]
        v=next((s for s in streams if s["codec_type"]=="video" and s.get("disposition",{}).get("attached_pic",0)==0),{})
        audio=next((s for s in streams if s["codec_type"]=="audio"),{})
        def seconds(stream):
            raw=stream.get("duration")
            if raw in (None,"N/A"):raw=data.get("format",{}).get("duration",0)
            return float(raw)
        dur=seconds(v or audio)
        from fractions import Fraction
        try:rate=float(Fraction(v.get("avg_frame_rate","0/1")))
        except (ZeroDivisionError,ValueError):rate=0
        w,h=int(v.get("width",0)),int(v.get("height",0))
        rot=next((x["rotation"] for x in v.get("side_data_list",[]) if "rotation" in x),0)
        if abs(int(rot))%180==90:w,h=h,w
        return dict(width=w,height=h,duration=round(dur,3),codec=v.get("codec_name",""),
                    fps=round(rate,5),frames=int(v["nb_frames"]) if str(v.get("nb_frames","")).isdigit() else None,
                    audio=bool(audio),audio_duration=round(seconds(audio),4) if audio else None,
                    hdr=v.get("color_transfer") in ["arib-std-b67","smpte2084"])
    except (TypeError,ValueError,KeyError,Problem) as exc:raise Problem("无法读取媒体时长，请上传可播放的 MOV、MP4 或音频文件。") from exc
def checksum(path):
    m=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1048576),b""):m.update(chunk)
    return m.hexdigest()
def image_rgb(path):
    try:
        with Image.open(path) as im:
            if im.width*im.height>60_000_000 or min(im.size)<56:raise Problem("图片尺寸应在 56 像素以上，最高 6000 万像素。")
            ex=ImageOps.exif_transpose(im)
            if ex.mode in ("RGBA","LA","P"):
                ex=ex.convert("RGBA")
                back=Image.new("RGB",ex.size,(246,245,242))
                back.paste(ex,mask=ex.getchannel("A"))
                return back
            return ex.convert("RGB")
    except (OSError,UnidentifiedImageError,Image.DecompressionBombError,ValueError,RuntimeError) as exc:
        raise Problem("无法识别这张图片。请使用 JPG、PNG、HEIC 或 WebP。") from exc
def jpg(im,path,edge=560):
    cp=im.copy();cp.thumbnail((edge,edge),Image.Resampling.LANCZOS);cp.save(path,quality=89,optimize=True)
def quality(rgb):
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    exposure=float(gray.mean()); sharp=float(cv2.Laplacian(gray,cv2.CV_32F).var())
    flat=float(((gray<6)|(gray>249)).mean())
    score=100-min(48,abs(exposure-129)*.33)-max(0,35-math.log1p(sharp)*6)-flat*30
    thumb=cv2.resize(gray,(9,8),interpolation=cv2.INTER_AREA)
    dh=np.packbits(thumb[:,1:]>thumb[:,:-1]).tobytes().hex()
    return round(max(0,score)),dh
def diff(a,b):
    if a is None:return 0
    return float(cv2.absdiff(a,b).mean())
def small_frame(a):
    return cv2.resize(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY),(28,28),interpolation=cv2.INTER_AREA)
def actual(frame,meta):
    # Ignore the grey letterbox when estimating sharpness and frame changes.
    w,h=meta["width"],meta["height"]
    x=max(1,round(w/max(w,h)*frame.shape[1]))
    y=max(1,round(h/max(w,h)*frame.shape[0]))
    top=max(0,(frame.shape[0]-y)//2)
    left=max(0,(frame.shape[1]-x)//2)
    return frame[top:top+y,left:left+x]
def frames(path,meta,fps=None,limit_seconds=None):
    dur=meta["duration"]
    rate=fps or max(.45,min(3,120/dur))
    # Low-resolution observations only. Bound the number of decoded samples.
    limit=min(720,int(min(dur,limit_seconds or dur)*rate)+1)
    raw=ff(*ff_input(path),"-an","-sn","-map","0:v:0","-vf",f"fps={rate}:round=up,scale=160:160:force_original_aspect_ratio=decrease,pad=160:160:(ow-iw)/2:(oh-ih)/2:color=0x777777",
           "-frames:v",limit,"-pix_fmt","rgb24","-f","rawvideo","pipe:1",timeout=220)
    count=len(raw)//(160*160*3)
    if not count:raise Problem("这段视频没有可用帧，请换一个文件。")
    return rate,np.frombuffer(raw,np.uint8).reshape(count,160,160,3)
HDR_TO_SDR="zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,"
def still(path,at,dst,width=480,hdr=False,start=0,end=None):
    # Keep a thumbnail inside the selected shot, even on a late seek near the tail.
    for pos in dict.fromkeys([max(start,at),max(start,at-.6),start]):
        if end is not None and pos>=end:continue
        limit=["-t",f"{end-pos:.6f}"] if end is not None else []
        ff("-ss",f"{pos:.6f}",*limit,*ff_input(path),"-frames:v","1","-map","0:v:0","-vf",(HDR_TO_SDR if hdr else "")+f"scale={width}:{round(width*1.6)}:force_original_aspect_ratio=decrease","-q:v","3",dst,timeout=40)
        if dst.exists() and dst.stat().st_size:return
    raise Problem("当前片段没有提取到可用缩略图，请检查原片。")
def scan_video(path,meta):
    """Decode every frame once. Use presentation timestamps, never sample index/fps, for hard cuts."""
    # The sparse quality samples are for ranking only. At 3 Hz their guessed transition
    # was 1.8 s for an actual cut at 1.5 s. The metadata filter retains source PTS in µs.
    # Detect sustained, nearly uniform black separately from scene changes. Keep
    # scdet on RGB. On limited-range YUV, black is 16. Requiring every reduced
    # pixel below 22 avoids rejecting a dark garment with visible seams.
    graph=("settb=expr=1/1000000,scale=64:64:flags=area,format=rgb24,"
           "scdet,format=yuv444p,blackframe=amount=0:threshold=22,metadata=mode=print:file=-")
    try:
        report=ff("-xerror",*ff_input(path),"-map","0:v:0","-map","0:a:0?","-sn","-dn",
                  "-vf",graph,"-fps_mode","passthrough","-f","null","-",timeout=340)
    except Problem as exc:
        raise Problem("原片无法完整解码。请检查本地原件或重新导出完整视频后再导入。") from exc
    pts=[];diffs=[];cuts=[];dark=[]
    for frame in re.finditer(rb"^frame:\d+\s+pts:\s*(-?\d+)\s+pts_time:[^\n]*\n((?:lavfi\.[^\n]*\n)+)",report,re.M):
        diff_value=re.search(rb"lavfi\.scd\.mafd=([\d.]+)",frame[2])
        black=re.search(rb"lavfi\.blackframe\.pblack=(\d+)",frame[2])
        if not diff_value or not black:raise Problem("无法确认这个文件的镜头和黑屏边界，请重新导出。")
        pts.append(int(frame[1])/1_000_000)
        diffs.append(float(diff_value[1]))
        dark.append(int(black[1])==100)
    # FFmpeg scdet reports per-frame RGB differences on [0,100]. A single
    # high threshold misses adjacent, similarly colored products. In a still
    # sequence a sudden smaller shift also deserves a boundary. Retain both
    # sides of a brief flash rather than confusing two cuts with an action.
    for i in range(1,len(pts)):
        t=pts[i];delta=diffs[i]
        if not 0<t<meta["duration"] or delta<2.5:continue
        before=diffs[max(1,i-3):i]
        after=diffs[i+1:i+4]
        strong=delta>=12.5 and abs(delta-diffs[i-1])>=12.5
        stable=(len(before)>=2 and len(after)>=2 and max(before+after)<.35)
        rebound=(i>1 and cuts and pts[i-1]==cuts[-1] and len(after)>=2 and max(after)<.35)
        flash=(len(before)>=2 and max(before)<.35 and len(after)==3
               and after[0]>=2.5 and max(after[1:])<.35)
        if strong or stable or rebound or flash:cuts.append(t)
    if not pts or (meta.get("frames") and len(pts)<meta["frames"]):
        raise Problem("视频帧数少于源文件声明，可能传输不完整。请重新导出原片。")
    # Frame counts can be absent in WebM/MKV. Reject an unexplained gap at the tail.
    step=1/(meta.get("fps") or 30)
    if len(pts)>1:step=max(step,float(np.median(np.diff(pts[-31:]))))
    if meta["duration"]-(pts[-1]-pts[0])>max(.18,step*2.5):
        raise Problem("原片可解码时长短于文件标记。请重新导出视频或检查末尾。")
    ranges=[];since=None
    for t,is_dark in zip(pts+[meta["duration"]],dark+[False]):
        if is_dark and since is None:since=max(0.,t)
        if not is_dark and since is not None:
            end=min(t,meta["duration"])
            if end-since>=.32-1e-6:ranges.append([since,end])
            since=None
    return dict(decoded_frames=len(pts),hard_cuts=cuts,black_ranges=ranges)

@lru_cache(maxsize=240)
def _previous_black(path,digest):
    # Pre-upgrade approvals keep their shot numbers. Recheck old working files
    # without overwriting user annotations or silently changing their bounds.
    if checksum(path)!=digest:raise Problem("素材与导入时不符，请重新导入同一份原件修复。")
    return scan_video(path,metadata(path,True))["black_ranges"]

def black_ranges(a):
    if a.get("type")!="video":return ()
    if "black_ranges" in a:return a["black_ranges"]
    if a.get("file") and a.get("sha"):
        path=media_path(a)
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise Problem("素材工作副本缺失，无法核对可用片段。")
        return _previous_black(path,a["sha"])
    return ()

def intersects_black(a,start,end):
    return any(start<right and left<end for left,right in black_ranges(a))

def require_picture(a,start,end):
    if intersects_black(a,start,end):
        raise Problem("选段中含连续黑屏。请避开黑屏时间，改选有效片段。")

def candidates(path,m,hard_cuts=(),black_ranges=()):
    rate,raw=frames(path,m)
    values=[];last=None
    for i,frame in enumerate(raw):
        frame=actual(frame,m)
        mini=small_frame(frame); delta=diff(last,mini);last=mini
        sc,h=quality(frame);t=min(m["duration"]-.08,(i+.4)/rate)
        values.append((max(t,0),sc-min(16,delta/2.4),h))
    # Never join across a detected cut. Split long unbroken segments separately.
    cuts=[0.]
    edges=set(hard_cuts)|{v for span in black_ranges for v in span}|{m["duration"]}
    for edge in sorted(edges):
        if edge<=cuts[-1]:continue
        while edge-cuts[-1]>9:cuts.append(round(cuts[-1]+6.5,6))
        cuts.append(edge)
    choices=[]
    for l,r in zip(cuts,cuts[1:]):
        if any(l<b and a<r for a,b in black_ranges):continue
        window=[(t,q,h) for t,q,h in values if l<=t<r]
        if not window:continue
        t,q,h=max(window,key=lambda x:x[1]-abs((x[0]-l)/(r-l)-.5)*14)
        choices.append(dict(at=max(l,min(r-.000001,round(t,6))),start=l,end=r,score=max(0,round(q)),phash=h))
    if not choices and black_ranges:raise Problem("检测到连续黑屏，没有可用镜头。请检查原片或换一段素材。")
    if not choices:raise Problem("没有识别到可用镜头。")
    # Stratify across the clip, then pick a high quality shot from each interval.
    return [max(g,key=lambda x:x["score"]) for g in np.array_split(np.array(choices,dtype=object),min(len(choices),7))]
def reference_rhythm(path):
    m=metadata(path,True)
    if not 2<=m["duration"]<=180 or not m["width"]:raise Problem("请选择 2 秒到 3 分钟的本地参考视频。")
    rate,raw=frames(path,m,8,36);prev=None;beats=[]
    for idx,frame in enumerate(raw):
        a=cv2.resize(actual(frame,m),(40,40),interpolation=cv2.INTER_AREA)
        d=diff(prev,a)
        beats.append((idx/rate,d))
        prev=a
    # A hard cut must stand out from nearby motion, not just cross a global threshold.
    peaks=[]
    for i,(sec,value) in enumerate(beats):
        around=[delta for j,(_,delta) in enumerate(beats[max(0,i-6):i+7],max(0,i-6)) if j!=i]
        base=float(np.median(around)) if around else 0
        if value>max(13.5,base*2.75+4):peaks.append((sec,value-base))
    d=m["duration"];last=min(36,d);cuts=[0.,last]
    for sec,score in sorted(peaks,key=lambda p:-p[1]):
        if 1<=sec<=last-1 and min(abs(x-sec) for x in cuts)>=1:
            cuts.append(sec)
        if len(cuts)>=9:break
    cuts.sort()
    if len(cuts)<3:raise Problem("没有检测到稳定的镜头切换。请换一条剪辑更明显的参考片，或直接使用模板。")
    return {"intervals":[round(b-a,3) for a,b in zip(cuts,cuts[1:])],"duration":d,"observed":last,"method":"每秒取 8 帧，排除画幅空白并比较局部运动基线。只借用节奏，不保留参考画面和声音。"}
def name_kind(filename):
    table={"cuff":"袖口|袖子|抬手|动作","side":"侧面|后背|背面|侧身|转身","detail":"细节|面料|领口|近景|特写|口袋|走线|纽扣","display":"门店|衣架|挂拍|陈列|橱窗","look":"全身|搭配|穿搭","front":"正面|试穿|上身"}
    return next((k for k,v in table.items() if re.search(v,filename)),"other")
def media_path(a):
    return MEDIA/safeid(a["id"])/a["file"]
def verify_work(a):
    """Verify the stored derivative, which differs from the original for photos and music."""
    path=media_path(a)
    expected=a.get("work_sha") or (a.get("sha") if a.get("type")=="video" else None)
    try:
        if (path.is_symlink() or path.parent.is_symlink() or
              path.resolve().parent!=MEDIA.resolve()/safeid(a["id"]) or not path.is_file()):
            raise Problem("素材工作副本缺失或路径异常，请重新导入同一份原件修复。")
        digest=checksum(path)
    except OSError as exc:
        raise Problem("无法读取素材，请检查工作副本或重新导入同一份原件。") from exc
    if not expected or digest!=expected:
        raise Problem("素材工作副本与导入时不符，请重新导入同一份原件修复。")
    return digest

def has_motion(a,start,end):
    """A negative check for stills. Motion alone never identifies the action or grants permission."""
    if a.get("type")!="video" or not a.get("enabled",True):return False
    if not (isinstance(start,(float,int)) and isinstance(end,(float,int))
            and 0<=start<end<=a["duration"]+.001):return False
    start=float(start);end=min(end,a["duration"])
    if end-start<.12 or any(start<cut<end for cut in a.get("hard_cuts",())) or intersects_black(a,start,end):return False
    verify_work(a)
    rate=min(12,120/(end-start))
    raw=ff("-ss",str(start),"-t",str(end-start),*ff_input(media_path(a)),"-map","0:v:0","-an",
           "-vf",f"trim=end={end-start:.6f},fps={rate},scale=96:96:flags=area,format=gray",
           "-frames:v","120","-pix_fmt","gray","-f","rawvideo","pipe:1",timeout=60)
    frames_=np.frombuffer(raw,np.uint8).reshape(-1,96,96)
    if len(frames_)<3:return False
    changes=np.diff(frames_.astype(np.float32),axis=0)
    changes-=np.median(changes,axis=(1,2),keepdims=True)
    diff_=np.abs(changes)
    moved=(diff_>10).mean(axis=(1,2))
    # Ignore isolated cuts, flat fades and tiny codec fluctuations.
    return bool(np.count_nonzero((moved>=.004)&(diff_.mean(axis=(1,2))<50))>=2)

def _restore(old,stage,fresh):
    """Only repair the exact working bytes, keeping IDs, enabled state and manual annotations."""
    target=media_path(old)
    if (target.is_symlink() or target.parent.is_symlink() or
        target.resolve().parent!=MEDIA.resolve()/safeid(old["id"])):
        raise Problem("素材目录指向异常位置，请恢复原来的工作目录。")
    expected=old.get("work_sha") or (old["sha"] if old["type"]=="video" else None)
    if fresh["work_sha"]!=expected or old["type"]!=fresh["type"]:
        raise Problem("重导的副本与原版本不同，请另建素材并重新核准镜头。")
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    os.replace(stage/fresh["file"],target)
    for i,shot in enumerate(old["shots"]):
        preview=target.parent/f"{i}.jpg"
        if not preview.is_file() and i<len(fresh["shots"]) and shot["at"]==fresh["shots"][i]["at"]:
            os.replace(stage/f"{i}.jpg",preview)
    verify_work(old)
    return dict(old,repaired=True),True

def fragment_url(a,i):
    return f"/media/{a['id']}/shot/{i}"
def ingest(project,path,filename,forced=None,source="",external=False):
    ext=Path(filename).suffix.lower()
    if ext not in ALLOWED:raise Problem("请选视频、照片或音乐文件。")
    if not 0<path.stat().st_size<=MAX_FILE:raise Problem("文件为空或超过 750 MB，请先分段。")
    p=one("project",project)
    if p.get("sample") and not source:raise Problem("示例项目与真实商品分开存放。请新建商品再上传。")
    sha=checksum(path)
    existing=many("asset",project)
    duplicate=next((a for a in existing if a["sha"]==sha),None)
    if duplicate:
        try:verify_work(duplicate)
        except Problem:pass  # Rebuild in staging and compare bytes before atomic repair.
        else:return duplicate,True
    if not duplicate and len(existing)>=240:raise Problem("每个项目最多收录 240 份素材，请拆分项目。")
    id=uid();folder=MEDIA/id;folder.mkdir(mode=0o700)
    k=name_kind(filename)
    a=dict(id=id,project=project,name=Path(filename).name[:122],sha=sha,
        review_revision=1,kind=k,description="",method=("文件名" if k!="other" else "待标注"),size=path.stat().st_size,enabled=True,source=source)
    try:
        if ext in IMAGE_EXT:
            im=image_rgb(path)
            im.thumbnail((4096,4096),Image.Resampling.LANCZOS)
            a.update(type="image",file="still.jpg",duration=0,width=im.width,height=im.height,audio=False,hdr=False)
            im.save(folder/a["file"],quality=96,subsampling=0)
            jpg(im,folder/"0.jpg",720)
            im.thumbnail((250,250))
            q,h=quality(np.array(im))
            a["shots"]=[dict(start=0,end=0,at=0,score=q,phash=h)]
        else:
            meta=metadata(path,True)
            is_audio=ext in AUDIO_EXT
            if not .35<=meta["duration"]<=600 or not math.isfinite(meta["duration"]):
                raise Problem("每段请用 0.35 秒至 10 分钟内的素材。")
            if is_audio:
                if not meta["audio"] or meta["width"]:raise Problem("请选择有效音频。")
                a.update(type="audio",file="music.m4a",shots=[],**meta)
                ff("-xerror",*ff_input(path),"-vn","-ac","2","-ar","48000","-c:a","aac","-b:a","192k",folder/a["file"])
            else:
                if not meta["width"] or meta["width"]*meta["height"]>36_000_000:raise Problem("请使用有效视频，最高支持 8K。")
                a.update(type="video",file="source"+ext,**meta)
                shutil.copyfile(path,folder/a["file"])
                work=folder/a["file"]
                a.update(scan_video(work,meta))
                a["shots"]=candidates(work,meta,a["hard_cuts"],a["black_ranges"])
                for i,cut in enumerate(a["shots"]):still(work,cut["at"],folder/f"{i}.jpg",hdr=a.get("hdr"),start=cut["start"],end=cut["end"])
        a["work_sha"]=checksum(folder/a["file"])
        if a["type"]=="video" and a["work_sha"]!=sha:
            raise Problem("复制期间原件有变动，请重试导入。")
        if forced:
            a["kind"],a["description"]=forced;a["method"]="示例已核对"
        for cut in a["shots"]:cut.update(kind=a["kind"],description=a["description"])
        if a["shots"]:
            a["quality"]=max(s["score"] for s in a["shots"])
            a["thumbnail"]=fragment_url(a,max(range(len(a["shots"])),key=lambda j:a["shots"][j]["score"]))
            for other in many("asset",project):
                if any((int(u["phash"],16)^int(v["phash"],16)).bit_count()<6 for u in other["shots"] for v in a["shots"]):
                    a["similar"]=other["name"];break
        with conn(True) as c:
            one("project",project,c)
            for old in many("asset",project,c):
                if old["sha"]==sha:
                    try:verify_work(old)
                    except Problem:ret=_restore(old,folder,a)
                    else:ret=(old,True)
                    shutil.rmtree(folder,ignore_errors=True)
                    return ret
            save("asset",a,c)
        return a,False
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise
def update_asset(a,b):
    # Read the latest row under the write lock. Re-enabling a disabled file must
    # never resurrect a past review, including multiple edits in the same second.
    with conn(True) as db:
        a=one("asset",a["id"],db)
        def state():
            return a["enabled"],[(s["kind"],s["description"]) for s in a["shots"]]
        initial=state()
        _apply_edit(a,b)
        a["review_revision"]=a.get("review_revision",1)+int(state()!=initial)
        return save("asset",a,db)
def _apply_edit(a,b):
    if "unlock" in b:
        index=b["unlock"]
        if type(index)!=int or index not in range(len(a["shots"])):raise Problem("请选择要解锁的镜头。")
        a["shots"][index]["locked"]=False
    if "enabled" in b:a["enabled"]=bool(b["enabled"])
    if "kind" in b or "description" in b:
        i=b.get("index")
        targets=a["shots"]
        if i is not None:
            if type(i)!=int or i not in range(len(targets)):raise Problem("找不到这个镜头。")
            targets=targets[i:i+1]
        for shot in targets:
            shot["kind"]=pick(b.get("kind",shot["kind"]),KINDS,"镜头分类")
            shot["description"]=txt(b.get("description",shot["description"]),150)
            shot["locked"]=True
        a["method"]="人工校正"
        if a["shots"]:a.update(kind=a["shots"][0]["kind"],description=a["shots"][0]["description"])
def seed():
    items={
    "shirt":({"name":"雾蓝衬衫","brand":"南窗衣舍","city":"杭州","facts":"浅蓝色、尖领、浅色纽扣、胸前贴袋、弧形下摆，示例搭配米白色长裤。","audience":"上班和周末希望一件衬衫有两种穿法的人"},
        sorted((ROOT/"demo").glob("*.png")),[("front","衬衫敞开叠穿白色内搭，米白长裤和棕色包"),("detail","近看尖领、浅色纽扣和胸前贴袋"),("side","侧后方能看到弧形下摆和后背褶线"),("cuff","手把蓝衬衫袖口向上翻一折"),("display","浅蓝衬衫挂在门店木衣架上"),("look","扣上衬衫，前摆收进浅色裤腰")],"AI 生成示例"),
    "jacket":({"name":"米色西装","brand":"南窗衣舍","city":"杭州","facts":"米色翻领西装，胸前贴袋。示例展示穿袖、调整衣领、抬手与系扣。","audience":"准备试穿第一件通勤西装，关注活动余量的顾客"},
        sorted((ROOT/"demo"/"西装").glob("*.mp4")),[("display","店员拿起米色西装展开前襟"),("front","店员托住衣领，顾客依次穿袖"),("cuff","试穿时抬臂，看肩部和袖口位置"),("look","店员把前襟整理好，正面看翻领"),("detail","近看胸前贴袋和门襟纽扣"),("side","侧身调整后领与肩线"),("front","西装系上纽扣，从正面看两侧肩线")],"Coverr 授权示例")}
    for id,(fields,paths,pairs,src) in items.items():
        p=one("project",id,required=False)
        if p and p.get("seeded"):continue
        if not paths:continue
        if not p:
            p=project_info(dict(fields,style="自然、具体、像在试衣镜前聊天"))
            p.update(id=id,sample=True)
            save("project",p)
        for file,labels in zip(paths,pairs):ingest(id,file,file.name,labels,src)
        p["seeded"]=True
        save("project",p)

