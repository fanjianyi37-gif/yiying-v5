"""Local detail videos. Time in the cut list is expressed as half-open frame intervals."""
from __future__ import annotations
import json, os, subprocess, functools, math, zipfile
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageDraw
from .core import Problem, tool
from .media import checksum,metadata,ff,ff_input
from .render import font
from .sound import SR, write_wav

FPS = 24
SAMPLES = SR // FPS
FILES={'film':'细节短片.mp4','sub':'台词时间.srt','cover':'封面.jpg','copy':'发布文案.txt','plan':'剪辑记录.json','bundle':'本地交接.zip'}
def frames(s): return round(s*FPS)
def timecode(v):
    ms=round(v*1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
def write_subs(p, cues):
    p.write_text('\n\n'.join(f"{n}\n{timecode(c['t'])} --> {timecode(c['end'])}\n{c['text']}" for n,c in enumerate(cues,1))+'\n',encoding='utf-8')
def spans(shots, target, start, end):
    """Adjacent pieces count only if they use the same take at consecutive source frames."""
    runs=[]
    for s in shots:
        if s['role']!=target or not s.get('checked',True): continue
        lo=max(s['a'],start); hi=min(s['b'],end)
        if hi<=lo:continue
        off=s['src']+(lo-s['a'])
        if runs and runs[-1][1]==lo and runs[-1][2]==s['hash'] and runs[-1][3]==off:
            runs[-1][1]=hi;runs[-1][3]+=hi-lo
        else:runs.append([lo,hi,s['hash'],off+hi-lo])
    return max((hi-lo for lo,hi,*_ in runs),default=0)

@functools.lru_cache(80)
def face(n,bold=True,latin=False):return font(n,bold,latin)
def label(draw,center,txt,px,ink,maximum,bold=True):
    f=face(px,bold)
    while draw.textlength(txt,font=f)>maximum and px>12:
        px-=1;f=face(px,bold)
    draw.text(center,txt,fill=ink,font=f,anchor="mm")
def prepare_card(w,h,words,stage,note,skin,cover=False):
    # All positions are local to the picture. The proof area stays clear of captions.
    m=lambda p:round(w*p/720)
    ink,tint=('#173d36','#d8efac') if skin=='sage' else ('#182f48','#e3edff')
    img=Image.new('RGBA',(w,h));d=ImageDraw.Draw(img)
    if cover:
        for y in range(m(865),h):
            d.line((0,y,w,y),fill=(11,32,37,round(214*(y-m(865))/(h-m(865)))))
        d.rounded_rectangle((m(47),m(86),m(264),m(138)),radius=m(26),fill=tint)
        label(d,(m(156),m(111)),stage,m(24),ink,m(182))
        label(d,(w//2,m(1032)),words,m(63),'white',m(632))
        label(d,(w//2,m(1126)),note,m(26),'white',m(643),False)
        d.line((m(54),m(958),m(139),m(958)),fill=tint,width=m(6))
    else:
        # A light registration label is always present, independent of a shot's text.
        sw=min(m(465),max(m(250),round(d.textlength(note,font=face(m(20),False)))+m(40)))
        d.rounded_rectangle((m(38),m(84),m(38)+sw,m(130)),m(23),fill=(255,255,255,234))
        label(d,(m(38)+sw//2,m(106)),note,m(20),ink,sw-m(25),False)
        if words:
            fw=max(m(390), min(m(632),round(d.textlength(words,font=face(m(41))))+m(86)))
            x=(w-fw)//2
            d.rounded_rectangle((x,m(978),x+fw,m(1081)),radius=m(26),fill=ink)
            label(d,(w//2,m(1028)),words,m(41),'#fffef9',fw-m(56))
            iw=round(d.textlength(stage,font=face(m(22))))+m(49)
            d.rounded_rectangle(((w-iw)//2,m(922),(w+iw)//2,m(968)),m(22),fill=tint)
            label(d,(w//2,m(944)),stage,m(22),ink,iw-m(28))
    return img
def timer(w,total,left,skin,caption):
    k=w/720
    im=Image.new('RGBA',(w,round(174*k)))
    d=ImageDraw.Draw(im)
    ink=('#173d36' if skin=='sage' else '#182f48')
    tint=('#ceee92' if skin=='sage' else '#cfdeff')
    d.rounded_rectangle((round(161*k),round(28*k),round(559*k),round(155*k)),round(28*k),fill=ink)
    label(d,(round(313*k),round(87*k)),caption,round(34*k),'white',round(225*k))
    xy=tuple(round(x*k) for x in (429,47,515,133))
    d.ellipse(xy,outline='#4b6969',width=round(5*k))
    d.arc(xy,-90,-90+360*left/total,fill=tint,width=round(6*k))
    label(d,(round(472*k),round(88*k)),f'{math.ceil(left*10/FPS)/10:.1f}',round(28*k),tint,round(68*k))
    return im
def tiles(img,dy=0):
    # Cropped overlays keep frame processing independent of empty canvas area.
    res=[]
    for lo,hi in [(0,min(img.height,img.width//3)),(img.width//3,img.height)]:
        if lo>=hi:continue
        piece=img.crop((0,lo,img.width,hi));box=piece.getbbox()
        if not box:continue
        x,y,r,b=box
        pix=np.asarray(piece.crop(box))
        alpha=pix[:,:,3,None].astype('float32')/255
        res.append((x,y+lo+dy, pix[:,:,:3][:,:,::-1]*alpha,1-alpha))
    return res
def over(img,layer):
    for x,y,src,a in layer:
        ph,pw=src.shape[:2]
        region=img[y:y+ph,x:x+pw]
        region[:]=src+region*a
def area(frame,w,h,zoom=1.0,focus=(.5,.5)):
    fh,fw=frame.shape[:2]
    # Portrait clips retain their entire image when not explicitly reframed.
    if zoom==1 and (fw,fh)==(w,h):return frame
    unit=min(w/fw,h/fh)*zoom
    dx=w/2-fw*unit/2;dy=h/2-fh*unit/2
    if zoom>1:
        dx=np.clip(w/2-fw*unit*focus[0],min(0,w-fw*unit),max(0,w-fw*unit))
        dy=np.clip(h/2-fh*unit*focus[1],min(0,h-fh*unit),max(0,h-fh*unit))
    return cv2.warpAffine(frame,np.float32([[unit,0,dx],[0,unit,dy]]),(w,h),flags=cv2.INTER_LINEAR,borderValue=(226,237,240))
def save_jpeg(dest,image,quality):
    # Some Windows OpenCV builds cannot open Unicode filenames through imwrite.
    ok,buf=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])
    if not ok or not buf.size:raise Problem('封面编码失败，请检查本机图像组件。')
    dest.write_bytes(buf.tobytes())

def run_film(out,paths,edl,pcm,progress=lambda n,msg:None):
    """Render normalized 24fps MP4 sources. No frame hold, optical interpolation or external service."""
    w=edl['width'];h=w*16//9
    n=edl['length'];shots=edl['shots'];cues=edl['cues']
    assert n>0 and shots[0]['a']==0 and shots[-1]['b']==n
    assert all(s['b']>s['a'] and s['src']>=0 for s in shots)
    assert all(a['b']==b['a'] for a,b in zip(shots,shots[1:]))
    if len(pcm)!=n*SAMPLES: raise Problem('音轨与视频长度不同，停止合成。')
    write_subs(out/FILES['sub'],cues)
    write_wav(out/'voice.wav',pcm)
    dst=out/FILES['film']
    args=[tool('ffmpeg'),'-nostdin','-hide_banner','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(FPS),'-i','pipe:0',*ff_input(out/'voice.wav'),'-map','0:v:0','-map','1:a:0','-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-preset','veryfast','-threads','4','-crf','16','-g','48','-c:a','aac','-b:a','160k','-ar','48000','-movflags','+faststart',str(dst)]
    skin=edl.get('skin','sage')
    note=edl['notice']
    layers=[tiles(prepare_card(w,h,c['text'],c['stage'],note,skin)) for c in cues]
    blank=tiles(prepare_card(w,h,'','',note,skin))
    start,end=edl.get('wait',[0,0])
    cover=edl['cover_at']
    proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        for shot in shots:
            cap=cv2.VideoCapture(str(paths[shot['role']]))
            try:
                skip=int(shot['src'])
                if not cap.isOpened():raise Problem('打不开核准的原片，请换成可播放的视频。')
                if skip:cap.set(cv2.CAP_PROP_POS_FRAMES,skip)
                pos=cap.get(cv2.CAP_PROP_POS_FRAMES)
                if abs(pos-skip)>.51:raise Problem('没有定位到所选片段，请重新导入。')
                for i in range(shot['a'],shot['b']):
                    ok,frame=cap.read()
                    if not ok:raise Problem('核准镜头比计划短，未用静帧垫时。请补片。')
                    if i%18==0:progress(18+round(72*i/n),'逐帧合成 · '+str(i)+' / '+str(n))
                    u=(i-shot['a'])/max(1,shot['b']-shot['a']-1)
                    z0,z1=shot.get('zoom',[1,1]);q=u*u*(3-2*u)
                    frame=area(frame,w,h,z0+(z1-z0)*q,shot.get('focus',(.5,.5)))
                    if i==cover:
                        save_jpeg(out/'proof.jpg',frame,95)
                    if i==edl.get('poster_at',cover):
                        pic=frame.copy()
                        over(pic,tiles(prepare_card(w,h,edl['title'],edl['topic'],note,skin,True)))
                        save_jpeg(out/FILES['cover'],pic,96)
                    active=next((idx for idx,c in enumerate(cues) if frames(c['t'])<=i<frames(c['end'])),None)
                    over(frame,layers[active] if active is not None else blank)
                    if start<=i<end:
                        over(frame,tiles(timer(w,end-start,end-i,skin,edl.get('timer','现在数一数')),round(w*900/720)))
                    proc.stdin.write(frame.tobytes())
            finally:cap.release()
        proc.stdin.close()
        if proc.wait(timeout=100)!=0:raise Problem('编码未完成，请检查磁盘或降低分辨率。')
    except (BrokenPipeError,OSError,subprocess.TimeoutExpired) as ex:
        raise Problem('视频处理失败，请检查本地编码组件和磁盘空间。') from ex
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
        if proc.stdin and not proc.stdin.closed:
            try:proc.stdin.close()
            except OSError:pass
        proc.stderr.close()
    progress(92,'检查成片帧数与音画')
    meta=metadata(dst,True)
    if meta['frames']!=n or meta['fps']!=FPS or not meta['audio'] or abs(meta['duration']-meta['audio_duration'])>.085:
        raise Problem('成片的时长或轨道异常，已停止交接。')
    ff('-xerror',*ff_input(dst),'-f','null','-')
    edl['export']={**meta,'sha256':checksum(dst)}
    (out/FILES['plan']).write_text(json.dumps(edl,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/FILES['copy']).write_text(edl['copy'].strip()+'\n',encoding='utf-8')
    (out/'voice.wav').unlink(missing_ok=True)
    return edl
def pack(out):
    with zipfile.ZipFile(out/FILES['bundle'],'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for key,file in FILES.items():
            if key!='bundle':z.write(out/file, file if key!='sub' else '编辑用/'+file)

