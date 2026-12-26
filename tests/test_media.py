"""本地媒体回归。仅使用合成几何画面与正弦音，测试不调用任何模型。"""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import numpy as np
from PIL import Image, ImageDraw
import pytest

# 导入 core 即会初始化目录，必须先提供独立的测试路径。
if not os.environ.get("YIYING_HOME"):
    pytest.skip("请先将 YIYING_HOME 指向测试用临时目录", allow_module_level=True)
if sys.platform != "darwin" or not (shutil.which("ffprobe") and shutil.which("ffmpeg")):
    pytest.skip("本测试需要 Mac 字体、FFmpeg 和 ffprobe", allow_module_level=True)

from studio import core, intelligence, media, planning, render, sound


@pytest.fixture
def pid(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        pytest.fail("媒体单测不能调用网络或模型")

    monkeypatch.setattr(intelligence.local, "open", offline)
    monkeypatch.setattr(intelligence, "chat", offline)
    monkeypatch.setattr(sound, "narration", offline)
    # 每例使用独立数据库、原片目录、临时文件和成片目录。
    folders = {"HOME": tmp_path, "MEDIA": tmp_path / "media",
               "TEMP": tmp_path / "tmp", "OUTPUT": tmp_path / "exports"}
    for attr, directory in folders.items():
        directory.mkdir(exist_ok=True)
        for module in (core, media, render, sound, intelligence):
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, directory)
    monkeypatch.setattr(core, "DB", tmp_path / "media.sqlite3")
    core.setup()
    return core.save("project", core.project_info({"name": "试剪外套"}))["id"]


def photo(pid, width=640, height=360):
    # 左红右黄。保留完整画面时两端都必须在，居中裁切时两端都应消失。
    path = core.HOME / "挂拍.png"
    im = Image.new("RGB", (width, height), "#73807a")
    pen = ImageDraw.Draw(im)
    pen.rectangle((0, 0, width * .15, height), fill="red")
    pen.rectangle((width * .85, 0, width, height), fill="yellow")
    im.save(path)
    return media.ingest(pid, path, path.name)[0]


def movie(pid, duration=3, audio_duration=None, delay=0, fps=30):
    path = core.HOME / "正面.mp4"
    args = ["-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}:duration={duration}"]
    if audio_duration is not None:
        args += ["-itsoffset", str(delay), "-f", "lavfi", "-i",
                 f"sine=frequency=440:sample_rate=48000:duration={audio_duration}", "-c:a", "aac"]
    media.ff(*args, "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", path)
    return media.ingest(pid, path, path.name)[0]


def shot(a, seconds=2.2, start=0, text="试穿时抬抬手。"):
    return dict(asset=a["id"], shot=0, seconds=seconds, start=start, text=text)


def plan_for(pid, clips, **options):
    draft = planning.build(pid, "store", {"kind": "template"})[0]
    opts = dict(voice="none", style="plain", music="none", fit="fit",
                resolution="720", volume=18, speed=1)
    opts.update(options)
    return planning.edit_plan(draft, dict(clips=clips, options=opts))


def export(plan):
    """按音、画各自的流验证。长音轨会掩盖容器内的视频截断。"""
    result = render.render(plan)
    path = core.OUTPUT / result["id"]
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", path / "成片.mp4"
    ]))["streams"]
    vid = next(s for s in streams if s["codec_type"] == "video")
    aud = next(s for s in streams if s["codec_type"] == "audio")
    frame_count = sum(math.ceil(c["seconds"] * 30) for c in plan["clips"])
    assert (vid["width"], vid["height"], vid["codec_name"], vid["pix_fmt"]) == (
        720, 1280, "h264", "yuv420p"
    )
    assert int(vid["nb_frames"]) == frame_count
    assert abs(float(vid["duration"]) - frame_count / 30) < .01
    assert abs(float(aud["duration"]) - frame_count / 30) < .024
    assert aud["codec_name"] == "aac"
    assert len(sound.samples(path / "混音.wav")) == 1600 * frame_count
    assert render.stamp(frame_count) in (path / "字幕.srt").read_text()
    edl = json.loads((path / "分镜.json").read_text())
    assert sum(c["frames"] for c in edl["edits"]) == frame_count
    assert len(edl["edits"]) == len(plan["clips"])
    with zipfile.ZipFile(path / "发布包.zip") as package:
        assert package.testzip() is None
        assert {"成片.mp4", "分镜.json", "字幕.srt", "混音.wav", "封面.jpg", "发布文案.txt"} <= set(package.namelist())
    return result, path


def colors(path, second):
    frame = path / "testframe.png"
    media.still(path / "成片.mp4", second, frame, 360)
    im = np.array(Image.open(frame).convert("RGB"))
    left = im[len(im)//2, im.shape[1]//14].astype(int)
    right = im[len(im)//2, -im.shape[1]//14].astype(int)
    return left[0] - left[1] > 140, right[1] - right[2] > 140


@pytest.mark.parametrize("fit,expected", [("fit", (True, True)), ("crop", (False, False))])
def test_single_wide_photo_keeps_full_duration_and_correct_sides(pid, fit, expected):
    result, path = export(plan_for(pid, [shot(photo(pid))], fit=fit))
    assert colors(path, 2.0) == expected
    assert result["audio"] == [False, False]


def test_audible_clip_then_landscape_still_with_custom_music(pid):
    tone = core.HOME / "短配乐.wav"
    media.ff("-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.52", tone)
    music = media.ingest(pid, tone, tone.name)[0]
    clips = [shot(movie(pid, audio_duration=3), 2.23, .3), shot(photo(pid), 1.6)]
    result, path = export(plan_for(pid, clips, voice="original", music=music["id"]))
    assert colors(path, 3.3) == (True, True)
    assert result["audio"] == [True, True]
    wave = sound.samples(path / "混音.wav")
    # 第一镜有 440 Hz 现场音，第二镜仅有循环播放的 880 Hz 音乐。
    for center, frequency in [(1.1, 440), (3.1, 880)]:
        i = round(center * sound.SR)
        segment = wave[i - 12000:i + 12000]
        peak = np.abs(np.fft.rfft(segment)).argmax() * sound.SR / len(segment)
        assert abs(peak - frequency) < 4
    assert np.abs(wave).max() <= .95


def test_short_clip_produces_an_explicit_freeze_warning(pid):
    src = movie(pid, duration=.4, audio_duration=.4)
    plan = plan_for(pid, [shot(src, 2.2)], voice="original")
    assert any("停帧" in w for w in planning.issues(plan)["warnings"])
    result, _ = export(plan)
    assert any("停帧" in w for w in result["notes"])


def test_audio_tail_does_not_extend_video_source_range(pid):
    src = movie(pid, duration=.6, audio_duration=3)
    assert abs(src["duration"] - .6) < .04
    plan = plan_for(pid, [shot(src, 2.7)], voice="original")
    assert any("停帧" in w for w in planning.issues(plan)["warnings"])
    result, _ = export(plan)
    assert result["segments"][0]["source_out"] <= .64


def test_keep_real_audio_offset(pid):
    source = movie(pid, duration=3, audio_duration=1.1, delay=1.1)
    _, path = export(plan_for(pid, [shot(source, 2.9)], voice="original"))
    samples = sound.samples(path / "混音.wav")
    first, last = np.flatnonzero(np.abs(samples) > .01)[[0, -1]] / sound.SR
    assert abs(first - 1.1) < .07
    assert abs(last - 2.2) < .07


def test_last_frame_seek_on_low_fps_footage(pid):
    source = movie(pid, duration=3, fps=2)
    # 末帧从 2.5 秒持续到 3 秒。若不能裁到这一帧，需明确提示用户提前起点。
    try:
        plan = plan_for(pid, [shot(source, 2.2, 2.8)])
        result, _ = export(plan)
    except core.Problem as exc:
        assert any(word in str(exc) for word in ("起点", "起始", "末帧", "帧率", "最后一帧"))
    else:
        assert result["notes"]


def test_pasted_line_breaks_do_not_overlap_accent_boxes(pid):
    src = photo(pid)
    text = "这是第一行。\n这是第二行。\n这样子换行呢？"
    plan = plan_for(pid, [shot(src, text=text)], style="accent")
    graphic = render.screen_graphics(plan, core.one("project", pid), 720, 1280, 0)
    pixels = np.asarray(graphic)
    # 每个有墨色文字的像素行必须也有其下的浅色底板。
    dark = ((pixels[:, :, 0] < 60) & (pixels[:, :, 3] > 200)).any(axis=1)
    backing = ((pixels[:, :, 0] > 150) & (pixels[:, :, 3] > 200)).any(axis=1)
    assert dark.any()
    assert not (dark & ~backing).any()


@pytest.mark.parametrize("transfer", ["arib-std-b67", "smpte2084"], ids=["hlg", "pq"])
def test_hdr_cover_matches_the_rendered_colors(pid, transfer):
    """色块只比较两条转换管线的一致性，不把人工转移特性标记当作相机色卡。"""
    source = core.HOME / "颜色.mp4"
    media.ff("-f", "lavfi", "-i", "color=c=0x5b8167:size=360x640:duration=2:rate=30",
             "-c:v", "libx264", "-color_primaries", "bt2020", "-colorspace", "bt2020nc",
             "-color_trc", transfer, source)
    asset = media.ingest(pid, source, source.name)[0]
    assert asset["hdr"]
    _, folder = export(plan_for(pid, [shot(asset, 1.8)], style="none"))
    image = folder / "color-sample.png"
    media.still(folder / "成片.mp4", .4, image, 360)

    def unobstructed_patch(file):
        with Image.open(file) as im:
            rgb = np.asarray(im.convert("RGB"))
            h, w = rgb.shape[:2]
            return rgb[h // 6:h // 4, w // 3:2 * w // 3].mean(axis=(0, 1))

    cover, frame = unobstructed_patch(folder / "封面.jpg"), unobstructed_patch(image)
    assert np.max(np.abs(cover - frame)) < 10, (cover, frame)


def test_rotated_mov_is_upright_with_original_sound(pid):
    """用容器显示矩阵模拟手机竖拍 MOV，检查解码方向和音轨。"""
    native = core.HOME / "native.mp4"
    src = core.HOME / "旋转.mov"
    green = "color=c=green:size=640x360:duration=2:rate=24"
    stripes = "drawbox=x=0:y=0:w=200:h=ih:c=red:t=fill,drawbox=x=440:y=0:w=200:h=ih:c=yellow:t=fill"
    media.ff("-f", "lavfi", "-i", green + "," + stripes, "-f", "lavfi", "-i",
             "sine=frequency=440:sample_rate=48000:duration=2", "-c:v", "libx264",
             "-c:a", "aac", native)
    media.ff("-i", native, "-c", "copy", "-metadata:s:v:0", "rotate=90", src)
    asset = media.ingest(pid, src, src.name)[0]
    assert (asset["width"], asset["height"]) == (360, 640)
    result, path = export(plan_for(pid, [shot(asset, 1.8)], voice="original", style="none"))
    assert result["audio"] == [True, False]
    preview = path / "rotated.png"
    media.still(path / "成片.mp4", .3, preview, 360)
    with Image.open(preview) as im:
        rgb = np.array(im.convert("RGB")).astype(int)
    top, bottom = rgb[len(rgb) // 8, im.width // 2], rgb[-len(rgb) // 8, im.width // 2]
    assert top[0] > 210 and top[1] > 210 and top[2] < 35  # 黄色在上
    assert bottom[0] > 210 and bottom[1] < 35 and bottom[2] < 35  # 红色在下


def test_saved_plan_cannot_reuse_disabled_music(pid):
    tone = core.HOME / "已停用的配乐.wav"
    media.ff("-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1", tone)
    music = media.ingest(pid, tone, tone.name)[0]
    photo_asset = photo(pid, 360, 640)
    plan = plan_for(pid, [shot(photo_asset)], music=music["id"])
    planning.commit([plan])
    media.update_asset(music, {"enabled": False})
    assert planning.issues(plan)["block"]
    with pytest.raises(core.Problem):
        render.render(plan)
    with pytest.raises(core.Problem):
        sound.mix(core.TEMP, plan, [dict(a=photo_asset, frames=60, start=0)], [None])
