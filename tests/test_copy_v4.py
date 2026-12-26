"""Isolated editorial checks. The product and approved facts are fictional fixtures."""
from __future__ import annotations

import pytest
from studio import brief_check, drafting, editorial, evidence, inquiry


OUTLETS = ("lines", "title", "caption", "tags", "keywords")
CTA = ("下面链接点开，自己慢慢转一圈。",
       "想看哪处细节，点头像进直播间，我转着给你看。",
       "想看袖口还是门襟，点下面链接，进去接着看。")


def subject(question="", brief="", goal="learn", fact="袖口有纽扣。"):
    p = dict(industry="apparel", name="演示店", demo=True)
    e = dict(topic="details", goal=goal, channel="shop", products=["a"], question=question, brief=brief)
    items = [dict(id="a", name="长袖衬衫", color="雾蓝", sku="AB-01")]
    qs = [dict(products=["a"], motion=False, person="none", source="demo", fact=s, view=s)
          for s in ("衬衫正面轮廓。", fact, "水洗标签在衣摆内侧。")]
    return p, e, qs, items


def check(sentence, outlet="lines", *, slot=1, **kw):
    p, e, qs, items = subject(**kw)
    lines = [q["fact"] for q in qs]
    fields = dict(title="衬衫细节", caption="", tags="", keywords="")
    if outlet == "lines":
        lines[slot] = sentence
    else:
        fields[outlet] = sentence
    doc = dict(lines=lines, fields=fields, options=dict(voice="ting", style="plain"))
    return drafting.quality(p, e, qs, items, doc)


@pytest.mark.parametrize("outlet", OUTLETS)
@pytest.mark.parametrize("text", [*CTA, "头像点进去看直播。", "下方链\u200b接，打开看看。",
                                  "不是真人试穿，点我头像。", "请勿购买，但去直播间看看。",
                                  "三维设计示意｜非实物试穿，不作购买依据。快点头像进直播间。"])
def test_neutral_has_no_external_destination(text, outlet):
    assert check(text, outlet)


@pytest.mark.parametrize("outlet", OUTLETS)
@pytest.mark.parametrize("text", ["这是三维示意，不是真人试穿。",
                                  "三维设计示意｜非实物试穿，不作购买依据。",
                                  "下次看领口，还是看下摆？", "只展示设计，不卖实物。"])
def test_disclosures_and_poll_are_not_sales(text, outlet):
    assert not check(text, outlet)


@pytest.mark.parametrize("goal", ["learn", "convert"])
@pytest.mark.parametrize("text", CTA)
def test_no_assumed_destination_even_on_a_commercial_topic(goal, text):
    assert check(text, goal=goal)


@pytest.mark.parametrize("words", ["不要催单", "不卖实物", "禁止加链接、头像、直播间、购买动作",
                                   "三维示意，不能写成真人试穿或真实销售", "不引流", "别逼单",
                                   "结尾请观众选下一处要看的细节。", "最后一句只问下次看领口还是下摆？"])
def test_no_pitch_overrides_topic_default(words):
    p, e, _, _ = subject(goal="convert", brief=words)
    assert editorial.prohibits(words)
    assert evidence.no_pitch(e, p=p)
    assert not drafting.closing(p, e)


def test_preserves_commercial_and_nonproduct_modes():
    p, e, _, _ = subject(goal="convert")
    assert drafting.closing(p, e) and not evidence.no_pitch(e, p=p)
    assert drafting.closing(p, dict(e, topic="try", channel="store"))
    assert not drafting.closing(p, dict(e, topic="founder", goal="life", products=[]))


@pytest.mark.parametrize("outlet", OUTLETS)
@pytest.mark.parametrize("sentence", ["袖口纽扣有四个孔。", "袖扣有4个小孔。", "袖扣孔数是四。"])
def test_scope_and_normalized_hole_count(sentence, outlet):
    for fact in ("袖口有纽扣。", "门襟扣有四个孔。", "袖口有四颗纽扣。",
                 "袖口纽扣有五个孔。", "袖扣不是四孔。", "看不清袖扣有四个孔吗？",
                 "袖口有扣，门襟扣有四个孔。"):
        assert check(sentence, outlet, fact=fact), fact
    for fact in ("袖口纽扣上有４个小孔。", "袖扣有四孔。", "袖口有一枚纽扣，扣面四个小孔。"):
        assert not check(sentence, outlet, fact=fact), fact


@pytest.mark.parametrize("outlet", OUTLETS)
@pytest.mark.parametrize("text", ["袖扣有五个小孔。", "袖口的纽扣有5个孔。", "门襟扣有四个孔。",
                                  "袖扣共有十四个孔。", "袖扣有四个孔，也有五个孔。"])
def test_wrong_count_or_site(outlet, text):
    assert check(text, outlet, fact="袖扣有四个小孔。")


def test_not_cross_shot_or_free_number():
    fact="袖扣有四个小孔。"
    assert check(fact, slot=0, fact=fact)
    assert check("袖扣有4个小孔，到店人数4。", fact=fact)
    assert check("袖扣有4个小孔。", fact="袖口有扣，门襟有四个小孔。")
    assert not check("袖扣有4个小孔。", fact=fact)


def test_no_count_from_question_or_cta():
    question = "袖口纽扣有几个小孔？"
    fact = "袖扣有四个小孔。"
    assert check(question, question=question, fact=fact)
    assert check("袖口有纽扣。", question=question, fact=fact)
    assert check("袖口有纽扣。", question=question)
    assert not check(fact+"下次看领口，还是看下摆？", question=question, fact=fact)
    assert not check(fact+"这是三维示意，不是真人试穿。", question=question, fact=fact)


@pytest.mark.parametrize("question,fact", [
    ("门襟到下摆的轮廓", "门襟向下延伸，下摆是弧形。"),
    ("重点展示门襟到下摆的轮廓", "门襟一直延伸到弧形下摆。"),
    ("领尖和第一颗纽扣的位置", "第一颗纽扣在两侧领尖之间。"),
    ("袖口纽扣有多少个小孔？", "袖扣有四个小孔。"),
])
def test_specific_answer_in_matching_slot(question, fact):
    p,e,qs,_=subject(question)
    assert inquiry.intent(p,e)["kind"]=="display"
    assert not inquiry.assess(p,e,qs)["action"]=="ready"
    assert check("袖口有纽扣。", question=question)
    assert check("今天看衣服。", question=question, fact=fact)
    assert not check(fact, question=question, fact=fact)


def test_action_and_component_are_different_requests():
    p,e,qs,_=subject(brief="问观众能不能找到袖口上的扣子？从门襟移到衣袖。结尾问下次看领口，还是看下摆？")
    assert inquiry.intent(p,e)["kind"]=="display"
    assert "cuff" in brief_check.requirements(p,e)
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    assert inquiry.intent(p,dict(e,question="抬手后袖口在哪里？"))["kind"]=="sleeve"
    assert inquiry.intent(p,dict(e,question="袖口会勒手吗？"))["kind"]=="comfort"
    assert inquiry.intent(p,dict(e,question="衣袖上这颗扣子在哪里？"))["kind"]=="display"
    assert inquiry.intent(p,dict(e,question="袖口遮住手腕吗？"))["kind"]=="sleeve"


@pytest.mark.parametrize("question", ["这件的袖口长什么样？", "袖口是什么样的？", "想看袖口。", "袖口的外观如何？"])
def test_cuff_appearance_needs_same_part_and_no_wear_test(question):
    p, e, qs, _ = subject(question)
    row = inquiry.assess(p,e,qs)
    assert (row["kind"],row["action"],row["answer"]) == ("display","ready","袖口有纽扣。")
    qs[1]["fact"]="领口有纽扣。"
    missing = inquiry.assess(p,e,qs)
    assert missing["action"]=="verify" and "袖口" in missing["advice"]


@pytest.mark.parametrize("question,kind", [
    ("这件的袖口长什么样？抬手后呢？", "sleeve"),
    ("袖口是什么样的，会盖过手腕吗？", "sleeve"),
    ("这件的袖长合适吗？", "sleeve"),
    ("袖口长什么样，会勒吗？", "comfort"),
    ("袖口的外观如何，会褪色吗？", "unknown"),
    ("袖口防水吗？", "unknown"),
])
def test_cuff_appearance_does_not_waive_specialist_checks(question,kind):
    p,e,qs,_ = subject(question)
    row = inquiry.assess(p,e,qs)
    assert row["kind"] == kind and row["action"] == "verify"


@pytest.mark.parametrize("text", [
    "这是三维示意，不是真人试穿，但点进我的直播间看看。", "不是实物试穿，试穿请到店。",
    "仅做设计展示，头像点进去。", "入口在个人简介的链接里。", "请勿购买，点开链接投票。",
    "点击下方头像，今晚直播间见。", "图片仅演示，实际是真人试穿。"
])
def test_negative_prefix_does_not_mask_an_instruction_or_real_claim(text):
    assert check(text)


@pytest.mark.parametrize("text", [
    "本片为三维示意并非真人试穿。", "非实物试穿，不构成购买建议。", "不是真人试穿，也不是实物销售。",
    "这是三维设计示意，不作为购买依据。", "#三维示意 #非真人试穿", "不提供链接。", "明天整理直播间。"
])
def test_preserve_disclosures_without_actions(text):
    assert not check(text)


def test_direction_must_be_approved_and_referenced_individually():
    p,e,qs,items=subject(goal="convert")
    p["demo"]=False
    s="打开下方链接。"
    qs[1].update(fact=s,source="manual",reference="链接核对单",verified=True,rights=True,enabled=True)
    def evaluate(line):
        return evidence.evaluate(p,e,qs,items,[qs[0]["fact"], line, qs[2]["fact"]],{})
    assert not evaluate(s)
    assert evaluate(s+"点击主页链接。")
    qs[1]["reference"]=""
    assert evaluate(s)
    qs[1].update(reference="链接核对单",fact="本次不要打开下方链接。")
    assert evaluate(s)


@pytest.mark.parametrize("text", ["袖口的纽扣。四个小孔。","袖口纽扣，有四个孔。","袖扣孔数为四。"])
def test_do_not_borrow_a_number_from_the_placket(text):
    assert check(text, fact="门襟扣有四个小孔。")


@pytest.mark.parametrize("statement", ["袖扣有四个小孔，下次看领口还是看下摆？",
                                        "袖扣有四个小孔，不是真人试穿。"])
def test_following_poll_or_disclaimer_does_not_change_the_count(statement):
    assert not check(statement, question="袖口纽扣的小孔有几个？", fact="袖扣有4个小孔。")


@pytest.mark.parametrize("target", ["打开链接", "点下方头像", "直播间见"])
def test_commercial_mode_needs_a_valid_destination(target):
    assert check(target, goal="convert")


def test_noncommercial_batch_cannot_pass_with_only_one_answer():
    task="第一条讲领尖和第一颗纽扣的位置，第二条看门襟到下摆的轮廓，第三条看袖口纽扣的小孔。不要催单。"
    p,e,qs,_=subject(brief=task, goal="convert",fact="袖扣有四个小孔。")
    assert evidence.no_pitch(e, p=p)
    points=brief_check.requirements(p,e)
    assert {"collar_position","front_hem","cuff_holes"}.issubset(points)
    msg=inquiry.assess(p,e,qs)
    assert msg["action"]!="ready" and "领尖" in msg["advice"] and "下摆" in msg["advice"]
    assert inquiry.assess(p,dict(e,brief="看袖扣上的小孔，别讲领尖和第一颗纽扣的位置。"),qs)["action"]=="ready"


@pytest.mark.parametrize("text", ["袖扣有四个孔。", "袖口纽扣的孔数是４。"])
def test_not_proven_by_a_tear_or_another_kind_of_count(text):
    assert check(text, fact="袖口破了四个小孔。")
    assert check(text, fact="袖口有四颗纽扣。")
    assert check(text, fact="门襟纽扣上有四个孔，袖口有两个。")
    assert check(text, fact="袖扣有四个孔或五个孔。")


@pytest.mark.parametrize("outlet", OUTLETS)
def test_do_not_reverse_visible_geometry(outlet):
    assert check("第一颗纽扣在领尖上方。", outlet, fact="第一颗纽扣在领尖下方。")
    assert not check("领尖位于第一颗纽扣上方。", outlet, fact="第一颗纽扣在领尖下方。")
    assert check("从门襟往下看，下摆是平直的。", outlet, fact="门襟延伸到弧形下摆。")


def test_readback_and_reapproval_do_not_trust_a_checkbox(tmp_path, monkeypatch):
    """The real draft saver and confirmation path, with synthetic records only."""
    from studio import accounts, core, notebook
    monkeypatch.setattr(core,"DB",tmp_path/"copy.sqlite3")
    core.setup()
    p=core.save("project",notebook.profile(dict(name="图稿样例",industry="apparel"),demo=True))
    pid=p["id"]
    with core.conn(True) as db:
        item=notebook.new_product(pid,dict(name="衬衫",color="雾蓝",sku="Y04"),db)
    e=notebook.save_entry(pid,dict(topic="details",products=[item["id"]],question="袖口纽扣有几个孔？",
                                  brief="只看设计，不要催单。",ending="下次看领口，还是看下摆？"))
    for i,fact in enumerate(["先看整件衬衫。","袖扣有四个小孔。","看洗标位置。"]):
        a=core.uid()
        core.save("asset",dict(id=a,project=pid,enabled=True,sha=a,type="video"))
        core.save("proof",dict(id=core.uid(),project=pid,topic="details",role=i,products=e["products"],
                   fact=fact,view=fact,source="demo",person="none",motion=False,asset=a,sha=a,work_sha=a,
                   shot=0,start=0,end=6,use="both",verified=True,rights=True,enabled=True))
    doc=drafting.build(pid,e["id"],dict(version=e["version"],method="rule"))
    assert not doc["block"] and doc["no_pitch"] and doc["lines"][-1].endswith(e["ending"])
    assert "商品页" not in str(doc["fields"])
    for caption in ("袖扣有五个小孔。", CTA[0]):
        doc=drafting.edit(pid,doc["id"],dict(version=doc["version"],fields={"caption":caption},review_fields=True))
        assert core.one("candidate",doc["id"])["block"]
        with pytest.raises(core.Problem,match="孔数|引导"):
            accounts.confirm(pid,doc["id"],dict(version=doc["version"],confirm_id=core.uid(),proofs=doc["proofs"],
                            confirmed=True,source_review=True,copy_review=True,accept_ai=True))
        assert not core.many("job",pid)
    doc=drafting.edit(pid,doc["id"],dict(version=doc["version"],fields={"caption":"袖口纽扣有4个孔。"},review_fields=True))
    assert not core.one("candidate",doc["id"])["block"]
