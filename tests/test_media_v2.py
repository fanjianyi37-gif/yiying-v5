"""Independent regression for scene cuts, motion, byte integrity, reimport and facts.

Use the app's Python, FFmpeg and macOS fonts with the stock isolated tests/conftest.py.
Synthetic video and audio inputs only. No platform, AI, or personal media access.
"""
import json
import shutil
import sys

import numpy as np
from PIL import Image
import pytest

from studio import claims, core, delivery, intelligence, media, planning, render, sound


@pytest.fixture
def project(tmp_path, monkeypatch):
    if sys.platform != "darwin" or not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("媒体回归需要 macOS 系统字体、FFmpeg 和 ffprobe")
    def offline(*args, **kwargs):
        pytest.fail("本组测试禁用模型和网络")
    monkeypatch.setattr(intelligence.local, "open", offline)
    monkeypatch.setattr(intelligence, "chat", offline)
    monkeypatch.setattr(intelligence, "ready", lambda:False)
    for key, folder in {"HOME":tmp_path, "MEDIA":tmp_path/"media",
                        "TEMP":tmp_path/"tmp", "OUTPUT":tmp_path/"exports"}.items():
        folder.mkdir(exist_ok=True)
        for mod in (core, media, render, sound, intelligence):
            if hasattr(mod,key):
                monkeypatch.setattr(mod,key,folder)
    monkeypatch.setattr(core,"DB",tmp_path/"data.sqlite3")
    core.setup()
    return core.save("project",core.project_info(dict(name="示例蓝衬衫")))


def joined_video(destination):
    media.ff("-f","lavfi","-i","color=c=0x14C0D5:s=180x320:r=30:d=1.5",
             "-f","lavfi","-i","sine=f=445:r=48000:d=1.5",
             "-f","lavfi","-i","color=c=0x1F2B3B:s=180x320:r=30:d=4",
             "-f","lavfi","-i","sine=f=611:r=48000:d=4",
             "-filter_complex","[0:v][1:a][2:v][3:a]concat=n=2:v=1:a=1[v][a]",
             "-map","[v]","-map","[a]","-c:v","libx264","-g","30","-c:a","aac",
             "-movflags","+faststart",destination)
    return destination


@pytest.fixture
def mixed(project, tmp_path):
    path=joined_video(tmp_path/"123.mp4")
    a=media.ingest(project["id"],path,path.name)[0]
    return media.update_asset(a,dict(kind="front",index=0,description="A 款正面"))


def base_plan(project,a,voice="none",start=0,length=1.5):
    text="先看正面。"
    draft=planning.build(project["id"],"store",dict(kind="copy",assets=[a["id"]],copy=text))[0]
    return planning.edit_plan(draft,dict(
        options=dict(voice=voice,music="none",style="none"),
        clips=[dict(asset=a["id"],shot=0,seconds=length,start=start,expected="front",text=text)]))


@pytest.mark.parametrize("kind",["photo","audio","video"])
def test_hash_and_reimport_preserve_user_edits(project,tmp_path,kind):
    if kind=="photo":
        path=tmp_path/"x.png"
        Image.new("RGB",(120,120),(88,77,66)).save(path)
    elif kind=="audio":
        path=tmp_path/"x.wav"
        media.ff("-f","lavfi","-i","sine=f=526:r=48000:d=1",path)
    else:
        path=joined_video(tmp_path/"x.mp4")
    a,dup=media.ingest(project["id"],path,path.name)
    assert not dup
    if kind!="video":assert a["work_sha"]!=a["sha"]
    assert media.verify_work(a)==a["work_sha"]
    a=media.update_asset(a,dict(enabled=False))
    local=media.media_path(a)
    for damage in ("missing","wrong"):
        if damage=="missing":local.unlink()
        else:local.write_bytes(b"copy not equal to original")
        with pytest.raises(core.Problem):media.verify_work(a)
        repaired,dup=media.ingest(project["id"],path,"renamed"+path.suffix)
        assert dup and repaired["repaired"] and repaired["id"]==a["id"]
        assert not core.one("asset",a["id"])["enabled"]
        assert media.verify_work(a)==a["work_sha"]
        assert len(core.many("asset",project["id"]))==1


def test_truncated_fast_start_has_header_but_is_refused(project,tmp_path):
    path=joined_video(tmp_path/"src.mp4")
    data=path.read_bytes()
    bad=tmp_path/"short.mp4"
    bad.write_bytes(data[:int(.42*len(data))])
    assert media.metadata(bad,True)["frames"]==165
    with pytest.raises(core.Problem,match="解码|不完整|少于"):media.ingest(project["id"],bad,bad.name)
    assert not core.many("asset",project["id"])
    assert not list(core.MEDIA.iterdir())


def test_changes_must_be_inside_window(project,tmp_path,mixed):
    assert not media.has_motion(mixed,0,1.5)
    assert not media.has_motion(mixed,0,5.5)  # a single hard cut is not an action
    path=tmp_path/"new.mp4"
    media.ff("-f","lavfi","-i","testsrc2=s=320x180:r=30:d=2",
             "-vf","tpad=stop_mode=clone:stop_duration=3","-c:v","libx264",path)
    moving=media.ingest(project["id"],path,path.name)[0]
    assert media.has_motion(moving,0,1.5)
    assert not media.has_motion(moving,2.15,4.99)
    png=tmp_path/"img.png"
    Image.new("RGB",(120,120),"red").save(png)
    photo=media.ingest(project["id"],png,png.name)[0]
    assert not media.has_motion(photo,0,1)


@pytest.mark.parametrize("voice,start,length,limit,frames",[
    ("none",0,1.5,None,45), ("none",0,1.8,None,54),
    ("original",0,3,None,90), ("original",0,3,.85,90),
    ("none",1.27,1.,1.46,30), ("ting",0,1.5,None,159)])
def test_body_voice_and_cover_stay_in_approved_segment(
        project,mixed,monkeypatch,voice,start,length,limit,frames):
    assert mixed["decoded_frames"]==165
    assert mixed["hard_cuts"]==[1.5] and mixed["shots"][0]["end"]==1.5
    plan=base_plan(project,mixed,voice,start,length)
    if limit is not None:plan["clips"][0].update(proof_end=limit,proof_id="proof-range")
    if voice=="ting":
        # Unit-level duration injection only. Independent integration uses the system voice.
        monkeypatch.setattr(render,"generate_voice",lambda *args:[np.ones(sound.SR*5,dtype=np.float32)*.08])
    result=render.render(plan)
    folder=core.OUTPUT/result["id"]
    log=json.loads((folder/"分镜.json").read_text())["edits"][0]
    assert log["source_out"]==pytest.approx(limit or 1.5)
    assert log["source_in"]==pytest.approx(start)
    assert log["frames"]==frames
    if limit is not None:assert log["proof_id"]=="proof-range"
    raw=media.ff("-xerror",*media.ff_input(folder/"成片.mp4"),"-an","-vf","scale=16:16",
                 "-pix_fmt","rgb24","-f","rawvideo","pipe:1")
    pixels=np.frombuffer(raw,dtype=np.uint8).reshape(-1,16,16,3)
    assert len(pixels)==frames
    assert np.all(pixels[:,4,8,1]>130), "混入下一款画面"
    cover=np.asarray(Image.open(folder/"封面.jpg").convert("RGB"))
    assert cover[225,100,1]>130
    if voice=="original":
        wave=sound.samples(folder/"混音.wav")
        first=wave[:int(.75*sound.SR)]
        assert abs(np.abs(np.fft.rfft(first)).argmax()*sound.SR/len(first)-445)<2
        assert not np.any(wave[int((limit or 1.5)*sound.SR):])


def test_missing_permission_or_bad_copy_at_final_save_leaves_no_delivery(
        project,mixed,monkeypatch):
    plan=base_plan(project,mixed)
    calls=[]
    def reject_final(p,db=None):
        calls.append(db is not None)
        if db is not None:raise core.Problem("模拟片段许可撤回")
    with monkeypatch.context() as m:
        m.setattr(delivery,"validate",reject_final)
        with pytest.raises(core.Problem,match="许可撤回"):render.render(plan)
    assert calls==[False,True]
    assert not core.many("render",project["id"]) and not list(core.OUTPUT.iterdir())
    def replace(progress,message):
        if progress==91:media.media_path(mixed).write_bytes(b"other")
    with pytest.raises(core.Problem):render.render(plan,progress=replace)
    assert not core.many("render",project["id"]) and not list(core.OUTPUT.iterdir())


def test_account_art_does_not_say_try_on(project,mixed):
    p=dict(project,entity="account",demo=True)
    plan=base_plan(project,mixed)
    plan["account"]=dict(badge="后厨笔记")
    plan.update(title="今天如何备料",keywords="备料",tags="#后厨",caption="先洗好食材。")
    copy=render.publication(plan,p)
    assert "演示素材" in copy and "商品" not in copy
    first=render.screen_graphics(plan,p,720,1280,0,True)
    plan["account"]["badge"]="车间手记"
    second=render.screen_graphics(plan,p,720,1280,0,True)
    assert first.tobytes()!=second.tobytes()
    plan["account"]["badge"]="标题超过四字"
    with pytest.raises(core.Problem):render.screen_graphics(plan,p,720,1280,0,True)


@pytest.mark.parametrize("text,blocked",[
    ("M码的袖子长62厘米。",True),("M码的袖子长度为62厘米。",True),("L码的袖子长62厘米。",False),
    ("M码袖长58厘米。",False),("袖长62厘米。",True),("95%的氨纶",True),("5%的氨纶",False),
    ("氨纶含量是95%。",True),("棉95%氨纶5%",False),("这件是纯棉。",True),
    ("全场半价。",True),("只剩最后两件。",True),("打五折。",True),("买二送一。",True),
    ("袖口往上翻一折。",False),("今天全店免邮。",True),("这件19.9就能带走。",True),
    ("售价199元。",False),("售价239元。",True),("今天立减两百。",True)])
def test_spoken_claims(text,blocked):
    p=dict(brand="南桥纯棉馆",name="真丝小店",facts="棉95%，氨纶5%",
           sizes="M码袖长58厘米；L码袖长62厘米",price="199元")
    assert bool(claims.unsupported(p,text) or claims.size_check(p,text))==blocked


def test_store_name_cannot_certify_fiber_and_explicit_promo_can():
    assert claims.unsupported(dict(name="纯棉店"),"这件纯棉。")
    assert not claims.unsupported(dict(price="全场半价"),"今天全场半价。")
    assert claims.unsupported(dict(price="第二件半价"),"今天全场半价。")


def test_edit_revision_does_not_revive_past_review(mixed):
    rev=mixed["review_revision"]
    assert media.update_asset(mixed,dict(enabled=True))["review_revision"]==rev
    assert media.update_asset(mixed,dict(enabled=False))["review_revision"]==rev+1
    assert media.update_asset(mixed,dict(enabled=True))["review_revision"]==rev+2
    assert media.update_asset(mixed,dict(index=1,description="另一款"))["review_revision"]==rev+3
    assert media.update_asset(mixed,dict(index=1,description="另一款"))["review_revision"]==rev+3
    assert media.update_asset(mixed,dict(index=1,kind="look"))["review_revision"]==rev+4


def test_malformed_proof_rejected_at_render(mixed):
    for bad in (float("inf"),float("nan"),"3",True,-1):
        with pytest.raises(core.Problem):
            render.source_range(dict(shot=0,start=0,seconds=3,proof_end=bad),mixed)


@pytest.mark.parametrize("text",["到手239","特惠价239","实付239","折后价239","促销价239","199元 / 两件","两件只需199元"])
def test_price_aliases_and_bundle_quantity(text):
    assert claims.unsupported(dict(price="199元"),text)
    assert not claims.unsupported(dict(price="199元"),"到手199。")


def test_low_contrast_jump_and_brief_flash_are_boundaries(project,tmp_path):
    src=tmp_path/"three.mp4"
    args=[]
    for c,d in (("70b9de",1.5),("76bfd1",1.5),("537596",.03),("76bfd1",1.5)):
        args+=["-f","lavfi","-i",f"color=c=0x{c}:s=160x270:r=30:d={d}"]
    media.ff(*args,"-filter_complex","[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0[v]",
             "-map","[v]","-c:v","libx264",src)
    a=media.ingest(project["id"],src,src.name)[0]
    assert a["hard_cuts"]==pytest.approx([1.5,3.,3.033333],abs=.00001)
    assert a["shots"][0]["end"]==1.5
    assert not media.has_motion(a,0,a["duration"])


def test_continuous_black_and_legacy_interval(project,tmp_path):
    from studio import evidence
    path=tmp_path/"正面试穿.mp4"
    media.ff("-f","lavfi","-i","testsrc2=s=180x320:r=12:d=4",
             "-f","lavfi","-i","color=c=black:s=180x320:r=12:d=4",
             "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]",
             "-map","[v]","-c:v","libx264",path)
    a=media.ingest(project["id"],path,path.name)[0]
    assert a["black_ranges"]==[[4.,8.]] and len(a["shots"])==1
    assert a["shots"][0]["end"]==4.
    assert render.source_range(dict(shot=0,start=2.,seconds=5.),a)==(2.,4.)
    assert evidence.ranges(a,0,dict(start=0.,end=4.))==(0.,4.)
    with pytest.raises(core.Problem,match="黑屏"):evidence.ranges(a,0,dict(start=3.,end=4.1))
    # A pre-upgrade file can contain a black shot with an explicit ID.
    a.pop("black_ranges");a["shots"].append(dict(a["shots"][0],at=6.,start=4.,end=8.))
    core.save("asset",a)
    assert [n for _,n,_ in planning.pool_for(project["id"])]==[0]
    with pytest.raises(core.Problem,match="黑屏"):
        render.source_range(dict(shot=1,start=5.,seconds=1.),a)
    assert not media.intersects_black(a,0.,4.)
    assert media.intersects_black(a,3.9,4.01)
    with pytest.raises(core.Problem,match="黑屏"):
        evidence.ranges(a,1,dict(start=4.,end=6.))
    assert not media.has_motion(a,4.,8.)


def test_steady_black_fail_without_writing(project,tmp_path):
    path=tmp_path/"empty.mp4"
    media.ff("-f","lavfi","-i","color=black:s=120x180:r=25:d=1.5","-c:v","libx264",path)
    with pytest.raises(core.Problem,match="连续黑屏"):media.ingest(project["id"],path,path.name)
    assert not core.many("asset",project["id"]) and not list(core.MEDIA.iterdir())


def test_fades_and_tight_boundaries(project,tmp_path):
    path=tmp_path/"fade.mp4"
    media.ff("-f","lavfi","-i","color=0x396495:s=180x260:r=25:d=6",
             "-vf","fade=t=out:st=1:d=1,split[a][b];[b]reverse[r];[a][r]blend=all_mode=lighten",
             "-c:v","libx264",path)
    a=media.ingest(project["id"],path,path.name)[0]
    assert len(a["black_ranges"])==1
    l,r=a["black_ranges"][0];assert 1.8<l<=2 and 4<=r<=4.2
    assert not a["hard_cuts"]
    assert (a["shots"][0]["end"],a["shots"][-1]["start"])==(l,r)
    assert not media.intersects_black(a,0,l) and not media.intersects_black(a,r,6.)
    assert media.intersects_black(a,l,r)
    assert all(not media.intersects_black(a,s["start"],s["end"]) for s in a["shots"])


@pytest.mark.parametrize("fx",["drawbox=color=black:t=fill:enable='between(t,0.6,0.68)'",
                                "drawgrid=w=26:h=40:t=2:c=0x666666"])
def test_flash_and_dark_visible_seams_do_not_discard_file(project,tmp_path,fx):
    path=tmp_path/"dark.mp4"
    media.ff("-f","lavfi","-i","color=0x0a0d15:s=160x240:r=25:d=2",
             "-vf",fx,"-c:v","libx264",path)
    a=media.ingest(project["id"],path,path.name)[0]
    assert not a["black_ranges"] and a["shots"]


def test_stratify_after_removing_black(project,tmp_path):
    path=tmp_path/"spaced.mp4"
    media.ff("-f","lavfi","-i","color=c=0x996644:s=108x180:r=25:d=20",
             "-vf","drawbox=color=black:t=fill:enable='lt(mod(t,2),1)'","-c:v","libx264",path)
    a=media.ingest(project["id"],path,path.name)[0]
    assert len(a["black_ranges"])==10 and len(a["shots"])==7
    assert all(not media.intersects_black(a,s["start"],s["end"]) for s in a["shots"])
