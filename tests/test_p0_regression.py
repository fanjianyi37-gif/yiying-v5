"""P0 follow-up. Fictional goods and copy only. X01–X10 are local probe IDs."""
import pytest

from studio import attest, legacy

SHIRT = dict(id="probe", name="雾蓝衬衫", color="雾蓝", sku="EX27", price="219元",
             price_scope="单件", price_channel="store", version=1)
LINES = ["雾蓝衬衫，售价219元。", "再看看领口。"]


def evaluate(text, *, field="caption", scope="单件", voice="none", style="plain", lines=LINES):
    return attest.audit([dict(SHIRT, price_scope=scope)], lines, {field: text},
                        "store", dict(voice=voice, style=style))


@pytest.mark.parametrize("claim,bad", [
    ("衬衫价格写在第二句", True),  # X01
    ("衬衫价格写在第一句", False),
    ("第二句，报价219元。", True),
    ("第二句，219元。", True),
    ("价格，看第二句。", True),
    ("价格，请看第一句。", False),
    ("第一句，报价219元。", False),
    ("报价请看最后一句。", True),
    ("价格在末镜。", True),
    ("价格写在第2镜。", True),
    ("第一句就是价格。", False),
    ("第一句就能听见这件衬衫的价格。", True),  # X02
    ("第一句配音就报了这件衬衫的价格。", True),  # X05
    ("第一句可以听清售价。", True),
    ("听一听第一句的报价。", True),
    ("价格可以听见。", True),
    ("字幕第一句报了价格。", False),
    ("第一句话没有报价。", True),
    ("价格不在第一句。", True),
    ("价格不在第二句。", False),
    ("第一句的价格没有写在第二句。", False),
    ("第一镜看价格，第二镜看领口。", False),
    ("第二镜看领口，衬衫售价219元。", False),
    ("衬衫售价219元，第二镜看领口。", False),
    ("雾蓝衬衫售价219元", False),  # X06
    ("雾蓝衬衫的领口细节", False),  # X07, a legitimate revision
])
def test_quote_word_order_and_actual_channel(claim, bad):
    rows = evaluate(claim, field="title")
    assert bool(attest.problems(rows)) == bad, rows


@pytest.mark.parametrize("field", ["title", "caption", "tags", "keywords", "cover"])
def test_cross_channel_claims(field):
    assert attest.problems(evaluate("报价在第一句字幕。", field=field, voice="ting", style="none"))
    assert not attest.problems(evaluate("报价在第一句字幕。", field=field))
    assert not attest.problems(evaluate("听第一句说的价格。", field=field, voice="ting"))
    assert attest.problems(evaluate("听第一句说的价格。", field=field, voice="original"))


@pytest.mark.parametrize("scope,text,bad", [
    ("单件", "这件衬衫三件合起来219元。", True),  # X04
    ("单件", "衬衫三件一共才219元。", True),
    ("单件", "衬衫3件一起只卖219元。", True),
    ("单件", "这件衬衫四件，打包只收219元。", True),
    ("单件", "三件一起，雾蓝衬衫219元。", True),
    ("单件", "衬衫219元，三件合起来。", True),
    ("单件", "衬衫219元，拿走三件。", True),
    ("单件", "衬衫每件219元。", False),
    ("单件", "衬衫售价219元，不含配件。", False),
    ("单件", "第三件是雾蓝衬衫，售价219元。", False),
    ("单件", "衬衫售价219元，接着看看第三件。", False),
    ("会员", "这件衬衫219元，仅限会员。", False),  # X09
    ("会员", "这件衬衫219元，不需要开通会员。", True),  # X10
    ("会员", "衬衫219元，不用办会员卡。", True),
    ("会员", "衬衫219元，非会员同价。", True),
    ("会员", "无需加入会员也能买到219元。", True),
    ("会员", "非VIP也能买到219元。", True),
    ("会员", "非会员也可以，衬衫219元。", True),
    ("会员", "会员专享，衬衫售价219元。", False),
    ("会员", "衬衫会员价219元，非会员不能享受。", False),
    ("会员", "衬衫会员价219元。非会员也能享受这个价。", True),
    ("会员", "衬衫会员价219元。不开会员也能买。", True),
    ("券后", "这件衬衫219元，无需领券。", True),
    ("券后", "无需使用优惠券，售价219元。", True),
    ("券后", "不领券也能买到219元。", True),
    ("券后", "这件衬衫219元，需要先领券。", False),
    ("券后", "领券后，雾蓝衬衫只要219元。", False),
    ("券后", "这件衬衫券后219元。", False),
])
def test_bound_price_conditions_and_quantity(scope, text, bad):
    # Only this field is under test. Do not add a second, unconditional
    # quote to a card whose price requires a coupon or membership.
    rows = evaluate(text, scope=scope, lines=[])
    assert bool(attest.problems(rows)) == bad, rows


@pytest.mark.parametrize("field", ["title", "caption", "tags", "keywords"])
@pytest.mark.parametrize("text,bad", [
    ("最后一镜有完整抬手动作", True),  # X03
    ("抬手动作在最后一镜。", True),
    ("第二镜有完整转身动作。", True),
    ("第一镜有完整抬手动作。", False),
    ("抬手展示袖口。", False),
    ("第三镜展示转身。", True),
    ("最后一镜没有拍到抬手动作。", False),
    ("建议到店抬手试试。", False),
    ("看看第二镜的领口。", False),
])
def test_motion_reference_must_use_the_correct_clip(field, text, bad):
    clips = [{"asset": "film"}, {"asset": "photo"}]
    assets = {"film": {"type": "video"}, "photo": {"type": "image"}}
    issues = legacy.public_motion_issues({"clips": clips, field: text}, assets)
    assert bool(issues) == bad, issues


def test_static_frames_are_not_motion_and_another_clip_cannot_substitute(monkeypatch):
    plan = {"title": "最后一镜有完整抬手动作", "clips": [{"asset": "a"}, {"asset": "b"}]}
    assets = {"a": {"id": "a", "type": "video"}, "b": {"id": "b", "type": "video"}}
    rows = [{"in": 0, "out": 2}, {"in": 3.25, "out": 4.125}]
    seen = []
    def motion(a, start, end):
        seen.append((a["id"], start, end))
        return a["id"] == "a"
    monkeypatch.setattr(legacy.media, "has_motion", motion)
    assert legacy.public_motion_issues(plan, assets, rows)
    assert seen == [("b", 3.25, 4.125)]
    assert not legacy.public_motion_issues(dict(plan, title="第一镜有完整抬手动作"), assets, rows)
    assert seen[-1] == ("a", 0, 2)
