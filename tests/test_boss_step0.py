"""第 0 步：首页先选衣服，旧入口仍在。"""
import pytest
from fastapi.testclient import TestClient
from studio import api, core, media, jobs


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB", tmp_path / "boss.sqlite3")
    monkeypatch.setattr(media, "seed", lambda: None)
    monkeypatch.setattr(jobs, "start", lambda: None)
    core.setup()
    core.save("project", dict(id="shirt", name="雾蓝衬衫", sample=True, category="auto", facts="浅蓝"))
    core.save("project", dict(id="acct1", name="南桥试衣间", entity="account", industry="apparel"))
    with TestClient(api.app, base_url="http://127.0.0.1:18631", headers={"X-Yiying": "studio"}) as client:
        yield client


def test_home_is_boss_page(web):
    page = web.get("/")
    assert page.status_code == 200
    assert "今天卖哪件衣服" in page.text
    assert "模板快剪" not in page.text
    assert "AI 编导" not in page.text
    assert "细节片场" not in page.text


def test_old_doors_still_open(web):
    assert "账号工作台" in web.get("/accounts").text
    assert web.get("/products").status_code == 200
    assert web.get("/details").status_code == 200


def test_lists_clothes_not_accounts(web):
    data = web.get("/api/boss").json()
    names = [g["name"] for g in data["garments"]]
    assert names == ["雾蓝衬衫"]
    assert data["publish"] is False


def test_add_garment_and_open_project(web):
    created = web.post("/api/boss/garments", json={"name": "店里那件黑裤", "color": "黑", "category": "pants"},
                       headers={"X-Yiying": "studio"})
    assert created.status_code == 200
    pid = created.json()["id"]
    page = web.get("/api/boss/garments/" + pid).json()
    assert page["garment"]["name"] == "店里那件黑裤"
    assert page["garment"]["category"] == "裤装与牛仔"
    assert page["next"]["text"] == "先看今晚拍哪几段"
    home = web.get("/api/boss").json()
    assert any(g["id"] == pid for g in home["garments"])
