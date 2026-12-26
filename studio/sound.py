"""Offline speech and short original instrumental cues. No upload or voice cloning."""
from __future__ import annotations
import numpy as np
import hashlib,json,math,os,subprocess,shutil,sys,wave,re
from pathlib import Path
from .core import HOME,ROOT,Problem,one
from .intelligence import TTS_AVAILABLE,TTS_MODEL,TTS_PY
from .media import run,ff,ff_input,media_path,verify_work
SR=48000
def write_wav(path,sig):
    with wave.open(str(path),"wb") as f:
        f.setnchannels(1);f.setframerate(SR);f.setsampwidth(2)
        f.writeframes((np.clip(sig,-.99,.99)*32767).astype("<i2").tobytes())
def samples(path,at=0,seconds=None,speed=1,timeline=False):
    args=["-ss",str(at),*ff_input(path),"-vn","-ac","1","-ar",str(SR)]
    if seconds:args.extend(["-t",str(seconds)])
    if timeline:args.extend(["-af",f"aresample={SR}:async=1:first_pts=0"])
    elif speed!=1:args.extend(["-af",f"atempo={speed}"])
    data=ff(*args,"-f","f32le","pipe:1")
    return np.frombuffer(data,dtype="<f4").copy()
def gain(x,rms=.136,peak=.83):
    if not len(x):return x
    x=np.nan_to_num(x,nan=0.0,posinf=0.0,neginf=0.0)
    return x*min(rms/max(float(np.sqrt(np.mean(x*x))),.0001),peak/max(float(np.max(np.abs(x))),.0001),16)
def fade(x,n=600):
    n=min(n,len(x)//2)
    if n>0:
        x[:n]*=np.linspace(0,1,n);x[-n:]*=np.linspace(1,0,n)
    return x
def trim(sig):
    ix=np.flatnonzero(np.abs(sig)>.006)
    if not len(ix):return sig
    return sig[max(0,ix[0]-1920):ix[-1]+3840]
def score_music(style,duration):
    """Two original, deterministic soft-keyboard / brushed rhythm arrangements."""
    n=int(duration*SR);song=np.zeros(n,dtype=np.float32);rng=np.random.default_rng(981)
    beat=60/(95 if style=="linen" else 112)
    chords=([(38,57,60,64,65),(43,55,59,62,64),(36,55,59,62,64),(41,53,57,60,64)] if style=="linen" else
            [(41,57,60,64,67),(40,55,59,62,67),(38,57,60,64,65),(43,55,59,64,69)])
    def event(off,dur,volume,note=None,instrument="piano"):
        start=int(SR*off*beat);length=min(int(SR*dur*beat),n-start)
        if length<5:return
        t=np.arange(length,dtype=np.float32)/SR
        if instrument=="hat":
            wavelet=np.diff(rng.standard_normal(length+1))*np.exp(-t*36)
        elif instrument=="kick":
            wavelet=np.sin(2*math.pi*(52*t+2.5*(1-np.exp(-t*43))))*np.exp(-16*t)
        elif instrument=="rim":
            wavelet=(np.sin(2*math.pi*320*t)*.4+rng.standard_normal(length)*.32)*np.exp(-23*t)
        else:
            hz=440*2**((note-69)/12)
            phase=2*math.pi*hz*t
            wavelet=(np.sin(phase+.3*np.exp(-t*6)*np.sin(phase*2))+.17*np.sin(phase*2.002)+.06*np.sin(phase*3.001))
            wavelet*=np.exp(-t*(3.1 if instrument=="bass" else 2.0))*(1-np.exp(-t*(86 if instrument=="bass" else 220)))
        song[start:start+length]+=volume*fade(wavelet, min(280,length//8))
    bars=math.ceil(duration/(beat*4))
    for b in range(bars):
        t=b*4;c=chords[b%4]
        for j,key in enumerate(c[1:]):event(t+j*.024,3.4,.115,key)
        for j,key in enumerate(c[2:]):event(t+2.52+j*.018,1.34,.06,key)
        event(t,1.8,.34,c[0],"bass");event(t+2.54,1,.22,c[0]+7,"bass")
        for k,pos in enumerate([.52,1.5,2.06,3.52] if b%2==0 else [.0,.78,1.52,3.0]):
            event(t+pos,.97,(.072,.064,.085,.05)[k],c[1+(k+b)%4]+12)
        for p in ([0,2.56] if style=="linen" else [0,1.54,2.5]):event(t+p,.48,.2,instrument="kick")
        for p in [1,3]:event(t+p,.32,.087,instrument="rim")
        for k in range(8):event(t+.5*k+(k%2)*.036,.18,.018+(k%2)*.012,instrument="hat")
    return gain(song,.15,.7)
def segments(sig,texts):
    """Match the natural pauses of a continuous narration to caption boundaries.
    Dynamic programming prefers a long pause and penalizes implausible speech rates.
    Reject low-confidence alignment instead of cutting through a word.
    """
    if len(texts)==1:return [trim(sig)]
    step=SR//100
    arr=sig[:len(sig)//step*step].reshape(-1,step)
    quiet=(np.mean(arr*arr,axis=1)<.011**2)
    ranges=np.flatnonzero(np.diff(np.r_[False,quiet,False].astype(int))).reshape(-1,2)
    spans=[(0,0.)]
    for a,b in ranges:
        if b-a>=9 and a>=20 and b<len(arr)-18:
            spans.append(((a+b)*step//2,min(1.15,(b-a)/100)))
    spans.append((len(sig),0.))
    weights=[max(1,sum(.48 if ch in "，。：！？、,?!.：；" else 1 for ch in t)) for t in texts]
    # Match speech time. Ignore silence at both ends of each candidate interval.
    total=sum(weights)
    prev={0:(0.0,[])}
    for j,wt in enumerate(weights):
        after={}
        for left,(cost,path) in prev.items():
            start=spans[left][0]
            for right in (range(left+1,len(spans)-1) if j<len(weights)-1 else [len(spans)-1]):
                end,gap=spans[right]
                tn=(end-start)/SR
                expected=wt/total*(len(sig)/SR)
                if tn<max(.3,expected*.41) or tn>max(2.,expected*1.94):continue
                loss=cost+4.5*math.log(tn/expected)**2-.79*gap
                if right not in after or after[right][0]>loss:after[right]=(loss,path+[right])
        prev=after
    if not prev:raise Problem("整段配音的断句不清晰，请用句号分隔每镜、精简长句，或切换系统音色。")
    endpoints=[0]+[spans[idx][0] for idx in prev[len(spans)-1][1]]
    return [trim(sig[a:b]) for a,b in zip(endpoints,endpoints[1:])]
def narration_key(texts):
    return hashlib.sha256(("take7"+json.dumps(texts,ensure_ascii=False)).encode()).hexdigest()
def narration(folder,plan,texts,progress):
    if sum(map(len,texts))>128:raise Problem("AI 自然女声一条建议不超过 128 字。请精简文案或切换系统音色。")
    dest=HOME/"speech"/plan["project"]
    dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    file=dest/(narration_key(texts)+".wav")
    if not file.exists():
        progress(12,"整段生成本地 AI 旁白")
        all_text="".join(t if t.endswith(("。","！","？","!","?","…")) else t+"。" for t in texts)
        try:
            env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",TOKENIZERS_PARALLELISM="false",DO_NOT_TRACK="1")
            r=subprocess.run([str(TTS_PY),str(ROOT/"tools/voice.py"),str(TTS_MODEL)],cwd=folder,env=env,input=json.dumps([all_text],ensure_ascii=False).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=400)
            if r.returncode:raise RuntimeError(r.stderr[-300:].decode(errors="ignore"))
        except Exception as exc:raise Problem("AI 旁白生成失败，请切到系统婷婷重试。") from exc
        sound=samples(folder/"line0.wav")
    else:sound=samples(file)
    progress(22,"根据自然停顿对齐每个镜头")
    if not SR*.13<len(sound) or np.abs(sound).max()<.008:raise Problem("AI 旁白异常，请使用其他音色。")
    if len(sound)-len(trim(sound))>3*SR:raise Problem("AI 旁白出现异常静音，请修改文案或使用系统音色。")
    parts=segments(sound,texts)
    if not file.exists():
        tmp=file.with_suffix(".part")
        write_wav(tmp,sound)
        os.replace(tmp,file)
    speed=plan["options"]["speed"]
    if speed!=1:
        for i,segment in enumerate(parts):
            f=folder/f"phrase{i}.wav"
            write_wav(f,segment)
            parts[i]=samples(f,speed=speed)
    return [gain(fade(part),.122) for part in parts]

def generate_voice(folder,plan,progress):
    opt=plan["options"];voice=opt["voice"]
    if voice in ("none","original"):return [None]*len(plan["clips"])
    if voice=="qwen" and not TTS_AVAILABLE:raise Problem("没有找到离线 AI 音色，请选择系统婷婷或仅字幕。")
    texts=[c["text"].strip().replace("\n","，").replace("[[","").replace("]]","") for c in plan["clips"]]
    if voice=="qwen":return narration(folder,plan,texts,progress)
    # Scope the cache by product, so a project purge can remove its voice as well.
    dest=HOME/"speech"/plan["project"]
    dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    files=[dest/(hashlib.sha256(("voice3"+voice+t).encode()).hexdigest()+".wav") for t in texts]
    result=[]
    for i,(file,t) in enumerate(zip(files,texts)):
        progress(18+int(11*i/len(files)),f"对齐旁白 {i+1} / {len(files)}")
        if not file.exists():
            source=folder/f"line{i}.wav"
            if os.name=="nt":
                # Fixed program. Text is read as UTF-8 data, never evaluated as shell instructions.
                script="""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$sp=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $v=$sp.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'zh-CN' } | Select-Object -First 1
 if ($null -eq $v) { throw 'No Mandarin voice available' }
 $sp.SelectVoice($v.VoiceInfo.Name)
 $sp.Rate=1
 $sp.SetOutputToWaveFile($env:YY_VOICE_OUT)
 $sp.Speak([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:YY_VOICE_TEXT)))
} finally { $sp.Dispose() }"""
                import base64
                try:
                    ps=Path(os.environ.get("SystemRoot","C:/Windows"))/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
                    subprocess.run([str(ps),"-NoProfile","-NonInteractive","-Command",script],
                      env=dict(os.environ,YY_VOICE_OUT=str(source),YY_VOICE_TEXT=base64.b64encode(t.encode()).decode()),
                      check=True,timeout=40,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
                except (OSError,subprocess.SubprocessError):
                    raise Problem("没有可用的 Windows 普通话语音。请选仅字幕，或在系统设置添加中文语音。")
            elif voice!="qwen":
                name="Tingting" if voice=="ting" else "Meijia"
                aiff=folder/f"line{i}.aiff"
                run(["/usr/bin/say","-v",name,"-r","224","-o",aiff],stdin=t.encode(),timeout=35)
                ff(*ff_input(aiff),"-ar",str(SR),"-ac","1",source)
            if not source.is_file():raise Problem("系统未生成普通话旁白，请选仅字幕，或安装系统中文语音后重试。")
            sig=trim(samples(source))
            if not (SR*.15<len(sig)<SR*max(7,len(t)*.61+1)) or np.abs(sig).max()<.009:
                raise Problem(f"第 {i+1} 镜语音长度异常，请精简内容或换用系统音色。")
            tmp=file.with_suffix(".part")
            write_wav(tmp,sig)
            os.replace(tmp,file)
        result.append(gain(fade(samples(file,speed=opt["speed"]))))
    return result
def mix(folder,plan,units,voices):
    opt=plan["options"];rate=SR//30
    size=sum(u["frames"] for u in units)*rate
    voice=np.zeros(size,dtype=np.float32);offset=0
    for i,u in enumerate(units):
        n=u["frames"]*rate;sig=voices[i]
        if opt["voice"]=="original":
            if u["a"]["audio"]:
                # A longer caption or narration may pad video, never extend source audio.
                duration=min(n/SR,u["end"]-u["start"])
                source=samples(media_path(u["a"]),u["start"],duration,timeline=True)
                sig=fade(gain(source[:max(0,math.floor(duration*SR))]),1200)
        if sig is not None:
            pos=offset+(0 if opt["voice"]=="original" else int(.095*SR))
            length=min(n-(pos-offset),len(sig))
            voice[pos:pos+length]=sig[:length]
        offset+=n
    score=np.zeros(size,dtype=np.float32);style=opt["music"]
    if style!="none" and opt["volume"]:
        if style in ("soda","linen"):score=score_music(style,size/SR+.03)[:size]
        else:
            m=one("asset",style)
            if m["project"]!=plan["project"] or m["type"]!="audio" or not m["enabled"]:raise Problem("选用的配乐已不可用。")
            verify_work(m)
            tone=gain(samples(media_path(m),seconds=size/SR+.1),.15,.7)
            if not len(tone):raise Problem("配乐没有可用音轨。")
            score=np.resize(tone,size)
        score=score*(opt["volume"]/100)*(1 if np.abs(voice).max()>.01 else 2.5)
        score[:min(len(score),8500)]*=np.linspace(0,1,min(len(score),8500))
        end=min(int(SR*.78),len(score)//3)
        score[-end:]*=np.linspace(1,0,end)
    final=voice+score
    final*=min(1,.94/max(.001,float(np.abs(final).max())))
    write_wav(folder/"mix.wav",final)
    return bool(np.abs(voice).max()>.01),bool(np.abs(score).max()>.01)

