"""第 2 步：导入、分类、缺口、不能用的片段。"""
import subprocess
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from studio import api, core, media, jobs, phone
from studio.core import tool


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB", tmp_path / "boss2.sqlite3")
    for label, sub in (("MEDIA", "media"), ("TEMP", "tmp"), ("OUTPUT", "out")):
        dst = tmp_path / sub
        dst.mkdir()
        for mod in (core, media, api, phone):
            if hasattr(mod, label):
                monkeypatch.setattr(mod, label, dst)
    monkeypatch.setattr(media, "seed", lambda: None)
    monkeypatch.setattr(jobs, "start", lambda: None)
    core.setup()
    with TestClient(api.app, base_url="http://127.0.0.1:18631", headers={"X-Yiying": "studio"}) as client:
        yield client, tmp_path


def make_video(folder, name, seconds=3):
    path = Path(folder) / name
    subprocess.run([
        tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", f"color=c=0x355e4a:s=360x640:d={seconds}:r=24",
        "-vf", "noise=alls=40:allf=t,drawbox=x=40:y=80:w=180:h=260:c=0xc4b49a:t=fill",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)
    ], check=True)
    return path


def test_import_classifies_and_blocks_bad_clip(web):
    client, tmp = web
    pid = client.post("/api/boss/garments", json={"name": "卡其直筒休闲裤", "color": "卡其", "category": "pants"}).json()["id"]
    tag = make_video(tmp, "吊牌正反面.mp4", 3)
    with tag.open("rb") as fh:
        res = client.post("/api/boss/garments/" + pid + "/import", files={"file": ("吊牌正反面.mp4", fh, "video/mp4")})
    assert res.status_code == 200, res.text
    page = res.json()
    clip = page["assets"][0]
    assert clip["label"] == "tag"
    assert "软件只根据文件名猜" in clip["proof"]
    assert "能核对" not in clip["proof"]
    assert page["can_say_fabric"] is False
    assert all(s["id"] != "tag" or not s["got"] for s in page["sheet"]["shots"])
    confirmed = client.post("/api/boss/assets/" + clip["id"], json={"ok": True})
    assert confirmed.status_code == 200
    page = confirmed.json()
    assert page["can_say_fabric"] is True
    assert all(s["id"] != "tag" or s["got"] for s in page["sheet"]["shots"])

    short = make_video(tmp, "抬手.mp4", 1)
    with short.open("rb") as fh:
        res = client.post("/api/boss/garments/" + pid + "/import", files={"file": ("抬手.mp4", fh, "video/mp4")})
    assert res.status_code == 200, res.text
    bad = next(a for a in res.json()["assets"] if "抬手" in a["name"])
    assert bad["reject"] == "动作没拍全"
    assert bad["usable"] is False

    marked = client.post("/api/boss/assets/" + clip["id"], json={"reject": "不是这件衣服"})
    assert marked.status_code == 200
    again = next(a for a in marked.json()["assets"] if a["id"] == clip["id"])
    assert again["reject"] == "不是这件衣服"
    assert marked.json()["can_say_fabric"] is False
    assert all(s["id"] != "tag" or not s["got"] for s in marked.json()["sheet"]["shots"])
