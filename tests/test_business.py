"""门店 / 电商回归。运行前将 YIYING_HOME 指向专用临时目录。"""
from copy import deepcopy
from datetime import date, timedelta
import os

import pytest

# core 在导入时创建本地目录。未设置测试目录时不要触及用户数据。
if not os.environ.get("YIYING_HOME"):
    pytest.skip("请先将 YIYING_HOME 设为测试用临时目录", allow_module_level=True)

from studio import core, intelligence, metrics, planning


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        pytest.fail("业务单测不允许联网或调用真实模型")

    monkeypatch.setattr(core, "DB", tmp_path / "test.sqlite3")
    monkeypatch.setattr(intelligence.local, "open", offline)
    monkeypatch.setattr(intelligence, "ready", lambda: False)
    monkeypatch.setattr(intelligence, "chat", offline)
    monkeypatch.setattr(intelligence, "image_bits", offline)
    core.setup()


@pytest.fixture
def product():
    p = core.save("project", core.project_info({
        "name": "蓝衬衫", "city": "杭州", "price": "1299元", "sizes": "衣长109cm",
        "facts": "弧形下摆，不含真丝，非纯棉，不包邮",
        "time": "16:30", "avoid": "亏本,清仓",
    }))
    for kind in ("front", "side", "detail", "cuff", "display", "look"):
        shot = dict(kind=kind, start=0, end=12, at=6, score=80,
                    phash=kind, description=core.KINDS[kind])
        core.save("asset", dict(id=kind, project=p["id"], type="video", enabled=True,
                                quality=90, duration=12, audio=False, shots=[shot]))
    return p


def days_ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def test_project_edit_keeps_scheduled_time(product):
    edited = core.project_info({"name": "蓝衬衫二代"}, product)
    assert edited["time"] == product["time"]


@pytest.mark.parametrize("mode", ["shop", "store"])
def test_week_uses_own_assets_city_and_channel(product, mode):
    pid = product["id"]
    week = planning.build(pid, mode, {"kind": "week"})
    assert [p["date"] for p in week] == [days_ago(-i) for i in range(7)]
    assert len({p["topic"] for p in week}) == 7
    for p in week:
        assert p["time"] == "16:30" and p["mode"] == mode and p["project"] == pid
        assert ("杭州" in p["keywords"]) == (mode == "store")
        assert len({c["asset"] for c in p["clips"]}) == len(p["clips"])
        assert not planning.issues(p, product)["block"]


@pytest.mark.parametrize("change", ["disabled", "other_project"])
def test_cross_product_or_disabled_asset_cannot_be_selected(product, change):
    pid = product["id"]
    plan = planning.build(pid, "store", {"kind": "template"})[0]
    asset = core.one("asset", plan["clips"][0]["asset"])
    if change == "disabled":
        asset["enabled"] = False
    else:
        asset["project"] = "other"
    core.save("asset", asset)
    assert planning.issues(plan, product)["block"]
    with pytest.raises(core.Problem):
        planning.build(pid, "store", {"kind": "template", "assets": [asset["id"]]})
    with pytest.raises(core.Problem):
        planning.edit_plan(plan, {"clips": [plan["clips"][0]]})


@pytest.mark.parametrize("line", [
    "售价299元。", "衣长9cm。", "这是真丝。", "纯棉衬衫。", "全国包邮。",
    "仅售99。", "只要999元。", "绝对不起球。", "今天清仓。",
])
def test_unverified_claim_cannot_render(product, line):
    plan = planning.build(product["id"], "shop", {"kind": "copy", "copy": line})[0]
    assert planning.issues(plan, product)["block"], line


@pytest.mark.parametrize("line", ["售价1299元。", "售价￥1299。", "衣长109cm。", "不含真丝，不包邮。"])
def test_fact_actually_in_profile_is_accepted(product, line):
    plan = planning.build(product["id"], "shop", {"kind": "copy", "copy": line})[0]
    assert not planning.issues(plan, product)["block"], line


@pytest.mark.parametrize("field", ["title", "caption", "keywords", "tags", "clip"])
def test_final_edit_rechecks_every_published_field(product, field):
    plan = planning.build(product["id"], "store", {"kind": "template"})[0]
    data = {field: "清仓"}
    if field == "clip":
        data = {"clips": [dict(plan["clips"][0], text="清仓")]}
    assert planning.issues(planning.edit_plan(plan, data), product)["block"]


def test_short_shot_must_not_silently_include_another_scene(product):
    asset = core.one("asset", "front")
    asset["shots"][0].update(start=4, end=5.5, at=4.75)
    core.save("asset", asset)
    plan = planning.build(product["id"], "store", {"kind": "template", "angle": 0})[0]
    problems = planning.issues(plan, product)
    for c in plan["clips"]:
        if c["asset"] == "front" and (c["start"] < 4 or c["start"] + c["seconds"] > 5.51):
            assert problems["warnings"] or problems["block"]


@pytest.mark.parametrize("seconds", [1, 11])
def test_explicit_clip_seconds_are_preserved(product, seconds):
    plan = planning.build(product["id"], "shop", {"kind": "template"})[0]
    row = dict(plan["clips"][0], start=0, seconds=seconds)
    assert planning.edit_plan(plan, {"clips": [row]})["clips"][0]["seconds"] == seconds


@pytest.mark.parametrize("bad_lines", [None, "12345", ["甲", "乙"], [""] * 5])
def test_bad_director_output_rejected_without_mutating_plan(product, monkeypatch, bad_lines):
    p = planning.build(product["id"], "shop", {"kind": "template"})[0]
    old = deepcopy(p)
    monkeypatch.setattr(intelligence, "chat", lambda *a, **kw: {
        "title": "替代标题", "caption": "替代简介", "lines": bad_lines,
    })
    with pytest.raises(core.Problem):
        intelligence.direct(p, product, "")
    assert p == old


def test_screenshot_ignores_nonsense_units_and_keeps_explicit_zero(monkeypatch):
    monkeypatch.setattr(intelligence, "image_bits", lambda *a, **kw: "stub")
    monkeypatch.setattr(intelligence, "chat", lambda *a, **kw: {
        "views": "12%", "orders": "1,2", "finish": "2秒", "hold": ".",
        "avg": "128%", "leads": "0", "bounce": "12.5%", "visits": "", "clicks": "1,260",
    })
    data = intelligence.screenshot_fields(None)
    for k in ("views", "orders", "finish", "hold", "avg", "visits"):
        assert data.get(k) in ("", None), (k, data)
    assert tuple(float(data[k]) for k in ("leads", "bounce", "clicks")) == (0, 12.5, 1260)


@pytest.mark.parametrize("mode,primary,secondary", [
    ("store", "leads", "visits"), ("shop", "clicks", "orders"),
])
def test_conversion_denominator_only_includes_observed_values(mode, primary, secondary):
    rows = [
        {"title": "甲", "views": 100, primary: 0, secondary: 0, "finish": 0},
        {"title": "乙", "views": 400, primary: 10, "finish": "40%"},
        {"title": "丙", "views": 500, secondary: 3},
        {"title": "丁", "views": 0, primary: 0, secondary: 0, "finish": 0},
        {"title": "上期", "views": 900, "date": days_ago(7)},
        {"title": "过期", "views": 999, "date": days_ago(14)},
    ]
    validated = [metrics.validate(raw, "p", mode, "手动") for raw in rows]
    other_mode = "shop" if mode == "store" else "store"
    validated.append(metrics.validate(dict(title="跨渠道", views=9999), "p", other_mode, "手动"))
    f = metrics.insight(validated, mode)
    assert f["primary"] == primary and f["secondary"] == secondary
    assert f["previous"]["views"] == 900
    assert f["previous"][primary + "_rate"] is None
    cur = f["current"]
    assert cur["views"] == 1000 and cur["finish"] == 20 and cur["finish_n"] == 2
    assert (cur[primary + "_rate"], cur[primary + "_n"]) == (20, 2)
    assert (cur[secondary + "_rate"], cur[secondary + "_n"]) == (5, 2)


@pytest.mark.parametrize("field,bad", [
    ("views", "10%"), ("orders", "1,2"), ("avg", "12%"),
    ("finish", "101%"), ("clicks", "-1"), ("leads", "3.5"),
])
def test_bad_metric_cannot_be_silently_reinterpreted(field, bad):
    row = dict(title="蓝衬衫", views=100)
    row[field] = bad
    with pytest.raises(core.Problem):
        metrics.validate(row, "p", "shop", "手动")


def test_ambiguous_csv_headers_are_not_silently_overwritten():
    with pytest.raises(core.Problem):
        metrics.parse_csv("标题,作品标题,播放量\n款一,款二,100".encode(), "p", "store")


def test_invalid_batch_fails_cleanly_without_partial_writes(product):
    with pytest.raises(core.Problem):
        metrics.store_all([dict(title="第一条", views=5), None], product["id"], "store", "手动")
    assert not core.many("metric", product["id"])


@pytest.mark.parametrize("source", ["手动", "CSV"])
def test_repeat_import_does_not_erase_existing_values_or_move_publication_date(product, source):
    pid = product["id"]
    old = dict(title="同款", views=100, source_id="p1", leads=5, visits=1,
               topic="细节问答", date=days_ago(8))
    metrics.store_all([old], pid, "store", "手动")
    if source == "CSV":
        rows = metrics.parse_csv("作品标题,播放量,作品编号,有效咨询,到店数\n同款,200,p1,,0".encode(), pid, "store")
    else:
        rows = [dict(title="同款", views=200, source_id="p1", visits=0)]
    metrics.store_all(rows, pid, "store", source)
    row, = core.many("metric", pid)
    assert row["views"] == 200 and row["visits"] == 0
    assert (row["date"], row["leads"], row["topic"]) == (old["date"], old["leads"], old["topic"])


@pytest.mark.parametrize("mode,primary,secondary", [
    ("store", "leads", "visits"), ("shop", "clicks", "orders"),
])
def test_downstream_conversion_loss_is_visible_even_when_clicks_or_leads_are_flat(mode, primary, secondary):
    rows = [
        metrics.validate({"title": str(d), "views": 1000, "date": days_ago(d),
                          primary: 20, secondary: 0 if d < 7 else 5}, "p", mode, "手动")
        for d in (0, 1, 2, 7, 8, 9)
    ]
    f = metrics.insight(rows, mode)
    assert f["current"][secondary + "_rate"] == 0
    assert f["previous"][secondary + "_rate"] == 5
    assert ("订单" if mode == "shop" else "到店") in f["reason"]


@pytest.mark.parametrize("mode,primary", [("store", "leads"), ("shop", "clicks")])
def test_week_prioritizes_supported_topic_with_better_conversion(product, mode, primary):
    pid = product["id"]
    best = planning.ANGLES[mode][2][0]
    rows = [dict(title=str(d), views=1000, date=days_ago(d),
                 topic=planning.ANGLES[mode][0][0] if d < 3 else best,
                 **{primary: 1 if d < 3 else 10}) for d in range(6)]
    metrics.store_all(rows, pid, mode, "手动")
    week = planning.build(pid, mode, {"kind": "week"})
    assert week[0]["topic"] == best


@pytest.mark.parametrize("mode", ["store", "shop"])
def test_drop_in_completion_shortens_a_three_asset_plan_and_keeps_comparison_days(product, mode):
    pid = product["id"]
    settings = {"kind": "week", "assets": ["front", "side", "detail"]}
    original = planning.build(pid, mode, settings)
    rows = [dict(title=str(d), views=1000, date=days_ago(d),
                 finish=20 if d < 7 else 40) for d in (0, 1, 2, 7, 8, 9)]
    metrics.store_all(rows, pid, mode, "手动")
    changed = planning.build(pid, mode, settings)

    def duration(plan):
        return sum(clip["seconds"] for clip in plan["clips"])

    assert duration(changed[0]) < duration(original[0])
    assert any(p["clips"] == base["clips"] for p, base in zip(changed, original))


@pytest.mark.parametrize("mode,primary", [("store", "leads"), ("shop", "clicks")])
def test_sparse_conversion_data_must_not_change_next_week(product, mode, primary):
    pid = product["id"]
    rows = [
        {"title": str(d), "views": 1000, "date": days_ago(d),
         primary: 10 if d >= 7 else (None if d == 0 else 0)}
        for d in (0, 1, 2, 7, 8, 9)
    ]
    metrics.store_all(rows, pid, mode, "手动")
    feedback = metrics.insight(core.many("metric", pid), mode)
    assert feedback["current"][primary + "_n"] == 2
    assert feedback["direction"] == "base"


@pytest.mark.parametrize("mode,primary", [("store", "leads"), ("shop", "clicks")])
def test_lost_leads_or_clicks_changes_call_to_action_but_keeps_user_copy(product, mode, primary):
    pid = product["id"]
    original = planning.build(pid, mode, {"kind": "week"})
    rows = [{"title": str(d), "views": 1000, "date": days_ago(d), primary: 10 if d >= 7 else 0}
            for d in (0, 1, 2, 7, 8, 9)]
    metrics.store_all(rows, pid, mode, "手动")
    changed = planning.build(pid, mode, {"kind": "week"})
    assert changed[0]["clips"][-1]["text"] != original[0]["clips"][-1]["text"]
    own_lines = ["先看正面。", "再看侧面。", "最后看领口。"]
    own = planning.build(pid, mode, {"kind": "copy", "copy": "".join(own_lines)})[0]
    assert [clip["text"] for clip in own["clips"]] == own_lines


def test_custom_topic_requires_manual_retest_instead_of_silent_reordering(product):
    pid = product["id"]
    rows = [dict(title=str(d), views=1000, date=days_ago(d),
                 topic="新顾客" if d < 3 else "回头客", leads=1 if d < 3 else 10)
            for d in range(6)]
    metrics.store_all(rows, pid, "store", "手动")
    feedback = metrics.insight(core.many("metric", pid), "store")
    assert feedback["topic"] == "回头客" and "回头客" in feedback["reason"]
    assert feedback["direction"] == "base" and "手动" in feedback["reason"]


def test_invalid_refresh_rolls_back_all_rows(product):
    pid = product["id"]
    original = dict(title="已有", source_id="original", views=300, orders=3)
    metrics.store_all([original], pid, "shop", "手动")
    with pytest.raises(core.Problem):
        metrics.store_all([dict(title="新增", views=100),
                           dict(title="已有", source_id="original", views=0)], pid, "shop", "CSV")
    row, = core.many("metric", pid)
    assert (row["source_id"], row["views"], row["orders"]) == ("original", 300, 3)


def test_duplicate_id_is_scoped_to_product_and_channel(product):
    pid = product["id"]
    other = core.save("project", core.project_info({"name": "另一款"}))
    first = dict(title="同一作品", source_id="same", views=300, orders=3)
    metrics.store_all([first], pid, "shop", "手动")
    metrics.store_all([dict(first, views=700)], pid, "store", "手动")
    metrics.store_all([dict(first, views=1500)], other["id"], "shop", "手动")
    assert {r["mode"]: r["views"] for r in core.many("metric", pid)} == {"shop": 300, "store": 700}
    assert core.many("metric", other["id"])[0]["views"] == 1500


def test_one_sentence_is_not_repeated_in_caption(product):
    line = "请先看肩线。"
    plan = planning.build(product["id"], "store", {"kind": "copy", "copy": line})[0]
    assert plan["caption"].count(line) == 1


def test_relabeling_an_asset_flags_an_existing_draft(product):
    plan = planning.build(product["id"], "store", {"kind": "template"})[0]
    initial = planning.issues(plan, product)
    asset = core.one("asset", plan["clips"][0]["asset"])
    asset["shots"][0]["kind"] = "other"
    core.save("asset", asset)
    updated = planning.issues(plan, product)
    assert set(updated["warnings"]) - set(initial["warnings"])


def test_editor_accepts_only_copy_from_director_and_preserves_shot_ids_times(product, monkeypatch):
    plan = planning.build(product["id"], "shop", {"kind": "template"})[0]
    original = deepcopy(plan)
    lines = [f"请看第{i}个不同的角度。" for i in range(1, len(plan["clips"]) + 1)]
    lines[-1] = "请对照商品页尺码表。"
    monkeypatch.setattr(intelligence, "chat", lambda *a, **k: {
        "title": "看细节", "caption": "试穿前先看看。", "lines": lines, "project": "other",
        "clips": [{"asset": "other", "seconds": 1000, "start": 50}],
    })
    edited = intelligence.direct(plan, product, "")
    assert edited["project"] == original["project"]
    assert [clip["text"] for clip in edited["clips"]] == lines
    for before, after in zip(original["clips"], edited["clips"]):
        assert after == dict(before, text=after["text"])


@pytest.mark.parametrize("profile,line,blocked", [
    ({"price": "1,299元"}, "售价299元。", True),
    ({"price": "1,299元"}, "售价1299元。", False),
    ({"sizes": "衣长109厘米"}, "胸围109cm。", True),
    ({"facts": "不含真丝和羊绒"}, "这是羊绒。", True),
    ({"facts": "90%聚酯纤维、10%氨纶"}, "10%聚酯纤维、90%氨纶。", True),
    ({"facts": "90%聚酯纤维、10%氨纶"}, "聚酯纤维90%、氨纶10%。", False),
])
def test_price_dimension_and_material_are_checked_together(product, profile, line, blocked):
    p = core.save("project", core.project_info(profile, product))
    plan = planning.build(p["id"], "shop", {"kind": "copy", "copy": line})[0]
    assert bool(planning.issues(plan, p)["block"]) == blocked


@pytest.mark.parametrize("mode,primary,secondary", [
    ("store", "leads", "visits"), ("shop", "clicks", "orders"),
])
def test_new_views_cannot_turn_old_conversion_counts_into_a_fake_drop(product, mode, primary, secondary):
    pid = product["id"]
    initial = [{"title": str(d), "source_id": str(d), "date": days_ago(d), "views": 100,
                primary: 10, secondary: 1, "finish": 50} for d in (0, 1, 2, 7, 8, 9)]
    metrics.store_all(initial, pid, mode, "手动")
    partial = [dict(title=str(d), source_id=str(d), views=200) for d in range(3)]
    metrics.store_all(partial, pid, mode, "CSV")
    view = metrics.insight(core.many("metric", pid), mode)
    assert view["direction"] == "base"
    assert view["current"][primary + "_rate"] is None
    assert view["current"][secondary + "_rate"] is None
    assert view["current"]["finish"] is None
    assert view["previous"][secondary + "_rate"] == 10
    metrics.store_all([{**row, primary: 0} for row in partial], pid, mode, "手动")
    view = metrics.insight(core.many("metric", pid), mode)
    assert view["current"][primary + "_rate"] == 0
    assert view["current"][secondary + "_rate"] is None
    assert view["direction"] == "action"


@pytest.mark.parametrize("mode,cta", [
    ("store", "到店试穿前，请先预约。"), ("shop", "请在商品页核对尺码。"),
])
def test_director_keeps_channel_cta_and_rejects_wrong_middle_shot(product, monkeypatch, mode, cta):
    product[mode + "_cta"] = cta
    plan = planning.build(product["id"], mode, {"kind": "template"})[0]
    original = plan["clips"][1]["text"]
    assert plan["clips"][1]["kind"] == "cuff"
    lines = ["今天怎么挑这件衬衫？", "请看店里的衣架。", "再换个角度。", "再看看这里。", "谢谢。"]
    monkeypatch.setattr(intelligence, "chat", lambda *a, **kw: {
        "title": "挑衬衫", "caption": "选款", "lines": lines,
    })
    edited = intelligence.direct(plan, product, "")
    assert edited["clips"][1]["text"] == original
    assert edited["clips"][-1]["text"] == cta


@pytest.mark.parametrize("mode,allowed", [
    ("store", ("到店", "试穿", "咨询")), ("shop", ("选码", "尺码", "商品页")),
])
def test_director_supplies_missing_cta_and_leaves_persisted_draft_unchanged(product, monkeypatch, mode, allowed):
    draft = planning.build(product["id"], mode, {"kind": "template"})[0]
    draft_id, = planning.commit([draft])
    original = core.one("plan", draft_id)
    monkeypatch.setattr(intelligence, "chat", lambda *a, **kw: {
        "title": "蓝衬衫", "caption": "挑选蓝衬衫", "lines": ["今天看看蓝衬衫。"] * 4 + ["谢谢观看。"],
    })
    candidate = intelligence.direct(core.one("plan", draft_id), product, "")
    assert any(word in candidate["clips"][-1]["text"] for word in allowed)
    assert candidate["editorial"]
    assert core.one("plan", draft_id) == original

@pytest.mark.parametrize(("copy","blocked"),[
    ("M 码肩宽 42 厘米，衣长 68 公分。",False),
    ("L 码肩宽 44cm，衣长 72cm。",False),
    ("M码肩宽44厘米。",True),
    ("M肩宽42cm，衣长72cm。",True),
    ("M码肩宽42。",True),
    ("胸围42cm。",True),
    ("肩宽42cm。",True),
    ("XL 码肩宽 42 厘米。",True),
    ("M码肩宽42cm，L码肩宽44cm。",False),
    ("XS码衣长68厘米。",True),
    ("L码肩宽44毫米。",True),
    ("10%棉。",True),
    ("棉90%。",False),
])
def test_measurement_matches_size_axis_unit_and_fiber(product,copy,blocked):
    p=core.save("project",core.project_info(dict(sizes="M 码肩宽 42cm，衣长 68cm；L 码肩宽 44cm，衣长 72cm",facts="90%棉、10%聚酯纤维"),product))
    plan=planning.build(p["id"],"shop",{"kind":"copy","copy":copy})[0]
    actual=planning.issues(plan,p)["block"]
    assert bool(actual)==blocked,actual

def test_size_choices_include_numeric_sizes_and_retain_units():
    from studio.claims import measure_snippets
    assert measure_snippets({"sizes":"M码肩宽42.5cm，衣长680mm；L码肩宽44厘米，衣长72公分"})==["M码肩宽42.5厘米","M码衣长680毫米","L码肩宽44厘米","L码衣长72厘米"]
    assert measure_snippets({"sizes":"28码腰围72cm；29码腰围76cm"})==["28码腰围72厘米","29码腰围76厘米"]
    assert not measure_snippets({"sizes":"M码肩宽42"})

