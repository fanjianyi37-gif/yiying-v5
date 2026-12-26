"""第 1 步：购买理由、拍摄单、吊牌和尺码不能删。"""
import pytest
from fastapi.testclient import TestClient
from studio import api, core, media, jobs


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB", tmp_path / "boss1.sqlite3")
    monkeypatch.setattr(media, "seed", lambda: None)
    monkeypatch.setattr(jobs, "start", lambda: None)
    core.setup()
    with TestClient(api.app, base_url="http://127.0.0.1:18631", headers={"X-Yiying": "studio"}) as client:
        yield client


def add(web, name="店里那件黑裤", category="pants", color="黑"):
    res = web.post("/api/boss/garments", json={"name": name, "color": color, "category": category})
    assert res.status_code == 200
    return res.json()["id"]


def test_new_garment_gets_reasons_and_sheet(web):
    pid = add(web)
    page = web.get("/api/boss/garments/" + pid).json()
    assert page["garment"]["name"] == "店里那件黑裤"
    assert 2 <= len(page["reasons"]) <= 3
    titles = [s["title"] for s in page["sheet"]["shots"]]
    assert "吊牌正反面" in titles
    assert "尺码实测" in titles
    assert "平铺正面" in titles
    assert page["can_say_fabric"] is False
    assert page["can_say_size"] is False
    assert page["next"]["text"] == "先看今晚拍哪几段"


def test_cannot_delete_tag_or_size(web):
    pid = add(web)
    for sid in ("tag", "size"):
        res = web.post("/api/boss/garments/" + pid + "/sheet", json={"action": "remove", "id": sid})
        assert res.status_code == 400
        assert "不能删" in res.json()["error"]
    page = web.get("/api/boss/garments/" + pid).json()
    ids = [s["id"] for s in page["sheet"]["shots"]]
    assert "tag" in ids and "size" in ids


def test_can_edit_and_remove_optional_shot(web):
    pid = add(web, name="米白针织开衫", category="knit", color="米白")
    res = web.post("/api/boss/garments/" + pid + "/sheet",
                   json={"action": "update", "id": "fabric", "where": "靠近拍织纹，袖口收边也带到", "seconds": 5})
    assert res.status_code == 200
    fabric = next(s for s in res.json()["sheet"]["shots"] if s["id"] == "fabric")
    assert fabric["seconds"] == 5
    gone = web.post("/api/boss/garments/" + pid + "/sheet", json={"action": "remove", "id": "stand"})
    assert gone.status_code == 200
    assert all(s["id"] != "stand" for s in gone.json()["sheet"]["shots"])
