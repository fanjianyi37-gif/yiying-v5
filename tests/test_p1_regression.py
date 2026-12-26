"""Exercise the selected question and the actual copy on independent synthetic records."""
from copy import deepcopy
import json

import pytest

from studio import core, drafting, examples, inquiry, notebook


@pytest.fixture
def shop(monkeypatch, tmp_path):
    monkeypatch.setattr(core, 'DB', tmp_path/'question.sqlite3')
    core.setup()
    p = core.save("project", notebook.profile(dict(name="测试店", industry="apparel"), demo=True))
    with core.conn(True) as db:
        item = notebook.new_product(p["id"], dict(name="衬衫", color="浅蓝", sku="TEST-01"), db)
        notebook.new_product(p["id"], dict(name="衬衫", color="浅蓝", sku="TEST-02"), db)
    return p,item


def scenario(shop, topic="try", text="", quote="我这次没觉得勒手", mark="，", layer="背心"):
    p,item=shop
    items=[item] if topic in ("try","light") else []
    ids=[x["id"] for x in items]
    with core.conn() as db:
        e=notebook.entry(p,dict(topic=topic,question=text,products=ids),db)
    rows=json.loads((examples.PACK/"manifest.json").read_text())["apparel"]
    qs=[]
    for clip in [r for r in rows if r["topic"]==("details" if topic=="light" else topic)]:
        fact=clip["fact"];i=clip["role"]
        q=dict(id=core.uid(),asset=core.uid(),project=p["id"],topic=topic,role=i,products=ids,
               fact=fact,view=clip["view"],person=clip["person"],consent=clip["person"]!="none",
               source="demo",motion=clip["motion"],start=0,end=5,rights=True,use="both",verified=True,
               enabled=True,sha=clip["sha256"],work_sha=clip["sha256"],shot=0,check={})
        if topic in ("light","try"):
            check=dict(kind="light" if topic=="light" else "sleeve",take="A",size="M")
            q.update(person="owner",consent=True)
            if topic=="light":
                q["fact"]=q["view"]=["这次内搭穿的是"+layer,"顺光时看不见内搭轮廓","逆光时能看见内搭轮廓"][i]
                check.update(inner=layer,fixed=True)
            elif i==1:
                q.update(source="owner",fact="我抬手时袖口到了手腕上方"+mark+quote,motion=True)
                check.update(quote=quote,continuous=True,wrist=True,endpoint=2.5)
            q["check"]=inquiry.proof_check(check,q,{"type":"video"})
        qs.append(q)
    return p,e,qs,items


def doc(p,e,qs,items):
    scoped=inquiry.scoped(p,e,qs)
    lines=drafting.with_end(inquiry.framing(p,e,qs,drafting.make_lines(e,scoped)),drafting.closing(p,e))
    return dict(lines=lines,fields=drafting.fields(p,e,lines,items,proofs=qs),options=dict(voice="none",style="plain"))


@pytest.mark.parametrize("text",[
    "领口会勒脖子吗？","抬手时袖子会不会起球？","抬手后袖口到哪里，洗后会缩水吗？",
    "米色衬衫抬手时袖口在哪？","只讲L码抬手后袖口在哪里？","TEST-02抬手后袖口到哪里？",
])
@pytest.mark.parametrize("source",["question","brief","extra","audience"])
def test_wrong_body_size_product_or_second_intent(shop,text,source):
    p,e,qs,_=scenario(shop)
    if source!="extra":e[source]=text
    row=inquiry.assess(p,e,qs,text if source=="extra" else "")
    assert row["action"]!="ready" and not row["answer"] and row["advice"]


@pytest.mark.parametrize("quote",["我感觉颜色很好看","我这次感觉领口有点紧","我今天穿着感觉不错","我不知道勒手不勒手"])
def test_unrelated_or_undecided_feelings_are_not_an_answer(shop,quote):
    p,e,qs,_=scenario(shop,text="袖口勒不勒手？",quote=quote)
    assert inquiry.assess(p,e,qs)["action"]=="verify"


@pytest.mark.parametrize("quote",["我这次没觉得勒手","我这次手腕有点勒"])
@pytest.mark.parametrize("mark",["，","。","；"])
def test_separate_sentences_preserve_position_and_actual_quote(shop,quote,mark):
    p,e,qs,items=scenario(shop,text="这件浅蓝衬衫M码，抬手时袖口会不会勒手？",quote=quote,mark=mark)
    assert inquiry.assess(p,e,qs)["answer"]==quote
    output=doc(p,e,qs,items)
    assert not drafting.quality(p,e,qs,items,output)
    for old,new in ((quote,"我觉得颜色很好"),("手腕上方","手腕下方")):
        wrong=deepcopy(output)
        wrong["lines"][1]=wrong["lines"][1].replace(old,new)
        assert drafting.quality(p,e,qs,items,wrong)


@pytest.mark.parametrize("question",[
    "米色款逆光能看见内搭吗？","逆光时能看到白色吊带吗？",
    "TEST-02逆光下能看到背心吗？","L码逆光下看得到内搭吗？",
])
def test_light_cannot_borrow_other_conditions(shop,question):
    p,e,qs,_=scenario(shop,"light",question)
    assert inquiry.assess(p,e,qs)["action"]=="verify"


@pytest.mark.parametrize("line",[
    "逆光时能看见内搭的洗标","逆光时内搭只是打底，能看见袖扣","逆光下看到的是袖扣，内搭还没检查",
    "逆光时内搭轮廓基本无法辨认",
])
def test_visibility_must_be_about_the_underlayer(shop,line):
    p,e,qs,_=scenario(shop,"light","逆光时看得见内搭吗？")
    qs[2]["fact"]=line
    assert inquiry.assess(p,e,qs)["action"]=="verify"


@pytest.mark.parametrize("field",["title","caption","tags","keywords","lines"])
@pytest.mark.parametrize("claim",["窗前逆光也什么都看不见","本次顺光能看见，逆光反而看不见。","窗前什么都看不见。"])
def test_omitted_subject_cannot_deny_visible_result(shop,field,claim):
    p,e,qs,items=scenario(shop,"light","浅蓝衬衫逆光下能看见黑色背心吗？",layer="黑色背心")
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    output=doc(p,e,qs,items)
    assert not drafting.quality(p,e,qs,items,output)
    if field=="lines":output["lines"][2]+=claim
    else:output["fields"][field]=claim
    assert drafting.quality(p,e,qs,items,output)


def test_two_staff_and_change_of_take(shop):
    p,e,qs,_=scenario(shop,"light","逆光时能看见内搭吗？")
    for q in qs:q["view"]="店员小朱"
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    qs[2]["view"]="店员小黄"
    assert inquiry.assess(p,e,qs)["action"]=="verify"


@pytest.mark.parametrize("topic,question",[
    ("customer","她试完后为什么没有买？"),("routine","只讲今天漏水后怎么处理的。"),
    ("history","第一次创业失败后怎么还清欠款？"),("care","这件羊绒大衣能不能机洗？"),
    ("record","讲今天具体营业额。"),
])
def test_unrelated_story_cannot_count_as_requested_event(shop,topic,question):
    p,e,qs,items=scenario(shop,topic)
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    assert not drafting.quality(p,e,qs,items,doc(p,e,qs,items))
    e["brief"]=question
    assert inquiry.assess(p,e,qs)["action"]=="verify"


@pytest.mark.parametrize("topic,wrong",[
    ("customer","她当场结账，带了三件回家"),("founder","她卖掉婚房筹钱开店"),
])
@pytest.mark.parametrize("field",["title","caption","tags","keywords","lines"])
def test_unverified_story_claims_rechecked_after_edit(shop,topic,wrong,field):
    p,e,qs,items=scenario(shop,topic)
    output=doc(p,e,qs,items)
    assert not drafting.quality(p,e,qs,items,output)
    if field=="lines":output["lines"][1]+=wrong
    else:output["fields"][field]=wrong
    assert drafting.quality(p,e,qs,items,output)


@pytest.mark.parametrize("topic,ask,answer,source",[
    ("routine","只讲今天漏水后做了什么","今天墙角漏水，我先把木架搬开","visible"),
    ("history","怎么还清欠款的","我用积蓄还清了欠款","owner"),
    ("customer","她为什么没有买","因为颜色不合适，我没有买","guest"),
    ("record","今天的订单数是多少","今天的订单数一共12笔","record"),
    ("care","这件能否机洗","这件洗标写着不能机洗","label"),
])
def test_story_question_follows_evidence_to_its_own_line(shop,topic,ask,answer,source):
    p,e,qs,items=scenario(shop,topic)
    e["brief"]=ask
    qs[0].update(fact=answer,source=source,reference="2026年12月19日 测试用模拟记录")
    found=inquiry.assess(p,e,qs)
    assert found["action"]=="ready" and found["answer"]==answer
    output=doc(p,e,qs,items)
    assert not drafting.quality(p,e,qs,items,output)
    output["lines"][0]=answer[-4:]+"。"
    assert any("原题要求" in s for s in drafting.quality(p,e,qs,items,output))


def test_record_title_needs_valid_dated_basis(shop):
    p,e,qs,_=scenario(shop,"record","只讲今天的订单数。")
    qs[0].update(fact="今天的订单数是12笔",source="record",reference="2026年2月30日 测试记录")
    assert inquiry.assess(p,e,qs)["action"]=="verify"
    qs[0].update(reference="2026年2月28日 测试记录")
    assert inquiry.assess(p,e,qs)["action"]=="ready"


@pytest.mark.parametrize("topic,extra",[
    ("routine","开门以后又停电"),("record","今天订单数揭晓"),("care","羊绒洗护小知识"),
    ("customer","她结完账又刷卡交了尾款"),("history","欠债后我决定卖车"),
])
def test_extra_story_claim_added_at_handoff(shop,topic,extra):
    p,e,qs,items=scenario(shop,topic)
    output=doc(p,e,qs,items)
    output["fields"]["title"]=extra
    assert drafting.quality(p,e,qs,items,output)


def test_missing_light_on_wrong_template_first_checks_existing_material(shop):
    p,e,qs,_=scenario(shop,"try","这件衬衫会不会透？")
    decision=inquiry.assess(p,e,qs)
    assert decision["action"]=="verify" and "先查已有" in decision["advice"]
    assert decision["question"]==e["question"] and not decision["answer"]
    p,e,qs,_=scenario(shop,"light",e["question"])
    assert inquiry.assess(p,e,qs[:2])["action"]=="reshoot"
    assert inquiry.assess(p,e,qs)["action"]=="ready"
