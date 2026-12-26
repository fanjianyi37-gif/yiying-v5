"""Scope tests: synthetic operator records, not real shoppers or model accuracy."""
from copy import deepcopy
import json
import pytest

from studio import brief_check, catalog, core, drafting, evidence, examples, inquiry, notebook

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.setattr(core,"DB",tmp_path/"isolated.sqlite3")
    core.setup()
    p=core.save("project",notebook.profile(dict(name="临江试衣间",industry="apparel"),demo=True))
    with core.conn(True) as db:
        a=notebook.new_product(p["id"],dict(name="衬衫",color="浅蓝",sku="A01",sizes="M码袖长60cm",price="199元"),db)
        b=notebook.new_product(p["id"],dict(name="长裤",color="米色",sku="B01",price="239元"),db)
    return p,a,b


def facts(store,topic,**opts):
    p,g,_=store
    products=[g["id"]] if topic in ("try","light","details") else []
    with core.conn() as db:
        e=notebook.entry(p,dict(topic=topic,products=products,**opts),db)
    rows=[x for x in json.loads((examples.PACK/"manifest.json").read_text())["apparel"]
          if x["topic"]==("details" if topic=="light" else topic)]
    qs=[dict(id=core.uid(),asset=core.uid(),project=p["id"],topic=topic,role=x["role"],products=products,
             fact=x["fact"],view=x["view"],person=x["person"],consent=x["person"]!="none",
             event="",source="demo",motion=x.get("motion",False),start=0,end=5,rights=True,use="both",
             verified=True,enabled=True,sha=x["sha256"],work_sha=x["sha256"],shot=0,check={}) for x in rows]
    return p,e,qs


def create_try(store,comfort=False):
    p,e,qs=facts(store,"try",question="抬手时会不会勒手？" if comfort else "抬手后袖口在哪里？")
    for q in qs:
        check=dict(kind="sleeve",take="试穿甲",size="M")
        if q["role"]==1:
            q["fact"]="我抬手时袖口到手腕上方"
            if comfort:
                q.update(source="owner")
                q["fact"]+="，我这次没觉得勒手"
                check["quote"]="我这次没觉得勒手"
            check.update(wrist=True,continuous=True,endpoint=2.5)
        q["check"]=inquiry.proof_check(check,q,{"type":"video"})
    return p,e,qs


def create_light(store):
    p,e,qs=facts(store,"light",question="窗前逆光时会不会看见里面的背心？")
    for i,q in enumerate(qs):
        q["view"]=q["fact"]=["这次内搭穿的是背心","顺光时看不见内搭轮廓","逆光时能看见内搭轮廓"][i]
        q["check"]=inquiry.proof_check(dict(kind="light",take="窗前甲",size="M",inner="背心",fixed=True),q,{"type":"video"})
    return p,e,qs


def write(p,e,qs,items):
    lines=drafting.with_end(inquiry.framing(p,e,qs,drafting.make_lines(e,qs)),drafting.closing(p,e))
    return dict(lines=lines,fields=drafting.fields(p,e,lines,items,proofs=qs),options=dict(voice="none",style="plain"))


def test_template_has_no_automatic_truth(store):
    p,e,qs=facts(store,"light")
    assert catalog.catalog()["packs"]["apparel"]["light"]["goods"]==1
    assert inquiry.assess(p,e,qs)["action"]!="ready"
    assert not notebook.coverage(p,e,[],{})["ready"]


@pytest.mark.parametrize("key",["question","audience","brief","once"])
@pytest.mark.parametrize("text,expected",[
    ("窗前能不能看见里面的背心？","light"),("会不会透？","light"),("逆光能看清内搭吗","light"),
    ("试穿时会不会勒手？","comfort"),("袖口会不会卡手","comfort"),
    ("身高155厘米、担心袖子太长","sleeve"),("抬手时露手腕吗？","sleeve"),
    ("衣领会起球吗？","unknown"),("抬手时能看见内搭吗？","mixed"),
])
def test_natural_questions_change_evidence_selection(store,key,text,expected):
    extra=text if key=="once" else ""
    p,e,qs=facts(store,"try",**({key:text} if not extra else {}))
    row=inquiry.assess(p,e,qs,extra)
    assert row["kind"]==expected and row["advice"] and row["action"]!="ready"
    assert not notebook.coverage(p,e,qs,{q["asset"]:q for q in qs},extra=extra)["ready"]


@pytest.mark.parametrize("brief",["不用拍逆光","别提袖长，只看胸袋","只看细节，不讲会不会勒手"])
def test_do_not_invent_question(store,brief):
    p,e,qs=facts(store,"try",brief=brief)
    assert inquiry.intent(p,e)["kind"]=="display"


@pytest.mark.parametrize("kind",["sleeve","comfort","light"])
def test_supported_question_has_useful_answer(store,kind):
    p,e,qs=create_light(store) if kind=="light" else create_try(store,kind=="comfort")
    row=notebook.coverage(p,e,qs,{q["asset"]:q for q in qs})
    assert row["ready"] and row["inquiry"]["answer"],row
    doc=write(p,e,qs,[store[1]])
    assert not drafting.quality(p,e,qs,[store[1]],doc)
    assert row["inquiry"]["idea"]==inquiry.describe(p,e,qs)["idea"]
    assert row["inquiry"]["answer"] in " ".join(doc["lines"])


@pytest.mark.parametrize("kind",["sleeve","comfort","light"])
@pytest.mark.parametrize("field",["lines","title","caption","tags","keywords"])
def test_reversed_conclusion_blocked_at_any_outlet(store,kind,field):
    p,e,qs=create_light(store) if kind=="light" else create_try(store,kind=="comfort")
    doc=write(p,e,qs,[store[1]])
    bad={"sleeve":"我抬手时袖口到手腕下方。","comfort":"我这次觉得勒手。","light":"逆光时看不见内搭轮廓。"}[kind]
    if field=="lines":doc["lines"][2 if kind=="light" else 1]=bad
    else:doc["fields"][field]=bad
    assert drafting.quality(p,e,qs,[store[1]],doc)


@pytest.mark.parametrize("wrong",["这件衣服一定不透。","透出里面的深色衣服。","阳光下看不到背心。","袖口绝不勒手。","这件衬衫能看见内搭。","逆光也看不见内搭。","不挑人，人人都合适。"])
def test_display_never_diagnoses(store,wrong):
    p,e,qs=facts(store,"try")
    lines=[q["fact"] for q in qs]
    assert inquiry.check_copy(p,e,qs,lines,{"caption":wrong})


@pytest.mark.parametrize("case,expected",[
    ("late","trim"),("wrist","trim"),("continuous","trim"),("blocked","trim"),("still","trim"),
    ("unknown","verify"),("size","verify"),("who","verify"),("quote","verify"),("identity","verify"),("end","verify")
])
def test_sleeve_evidence_removed_one_by_one(store,case,expected):
    p,e,qs=create_try(store,True)
    q=qs[1];c=q["check"]
    if case=="late":c["endpoint"]=3.1
    if case=="wrist":c["wrist"]=False
    if case=="continuous":c["continuous"]=False
    if case=="blocked":q["view"]="抬手过程中遮住手腕"
    if case=="still":q["motion"]=False
    if case=="unknown":q["fact"]+="，感觉待核实"
    if case=="size":qs[2]["check"]["size"]="L"
    if case=="who":qs[0]["check"]["take"]="试穿乙"
    if case=="quote":c["quote"]=""
    if case=="identity":q["source"]="visible"
    if case=="end":q["fact"]="我抬手时袖口上移，我这次没觉得勒手"
    assert inquiry.assess(p,e,qs)["action"]==expected


@pytest.mark.parametrize("case",["diff_light","pose","fixed","inner","no_inner","unknown","promise","unseen","size","take","subject"])
def test_light_one_condition_missing(store,case):
    p,e,qs=create_light(store)
    if case=="diff_light":qs[1]["fact"]="逆光也能看见内搭"
    if case=="pose":qs[2]["view"]="机位变了"
    if case=="fixed":qs[2]["check"]["fixed"]=False
    if case=="inner":qs[2]["check"]["inner"]="另一件"
    if case=="no_inner":qs[0]["fact"]="今天来看看这件衬衫"
    if case=="unknown":qs[2]["fact"]+="，结果待核实"
    if case=="promise":qs[2]["fact"]="逆光也绝对看不到内搭"
    if case=="unseen":qs[2]["fact"]="这里有一件衣服"
    if case=="size":qs[0]["check"]["size"]="XXL"
    if case=="take":qs[2]["check"]["take"]="另外一次"
    if case=="subject":qs[2]["products"]=[store[2]["id"]]
    assert inquiry.assess(p,e,qs)["action"]!="ready"


@pytest.mark.parametrize("bad",[
    dict(wrist=False),dict(continuous=False),dict(size=""),dict(take="待核实"),
    dict(endpoint=3.01),dict(endpoint=0),dict(endpoint=True),dict(quote="她觉得挺勒手"),
])
def test_explicit_trial_review_invalid_inputs(store,bad):
    _,_,qs=create_try(store,True);q=qs[1]
    with pytest.raises(core.Problem):inquiry.proof_check({**q["check"],**bad},q,{"type":"video"})


@pytest.mark.parametrize("topic,bad",[
    ("founder","我为什么开店"),("history","我辞职开店"),("customer","她很喜欢并买走了衬衫"),
    ("routine","打烊后我又把衣服收了起来"),("care","所有衣物都能洗"),("record","我挪了衣架，人就更多了"),
])
def test_non_product_has_one_positive_and_one_counterexample(store,topic,bad):
    p,e,qs=facts(store,topic)
    doc=write(p,e,qs,[])
    assert not drafting.quality(p,e,qs,[],doc)
    doc["fields"]["title"]=bad
    assert drafting.quality(p,e,qs,[],doc)
    doc["fields"]["title"]="记录今天"
    doc["lines"][2]="快来下单吧！"
    assert drafting.quality(p,e,qs,[],doc)


def test_motive_cannot_be_replaced_by_an_image(store):
    p,e,qs=facts(store,"founder",question="为什么开店？")
    assert inquiry.assess(p,e,qs)["action"]=="verify"
    qs[1].update(source="owner",fact="我开店是为了让街坊有地方改衣服")
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    doc=write(p,e,qs,[])
    assert not drafting.quality(p,e,qs,[],doc)
    qs[1]["source"]="visible"
    assert drafting.quality(p,e,qs,[],doc)


def test_traffic_report_requires_record_and_date(store):
    p,e,qs=facts(store,"record",question="每天怎么记客流？")
    qs[2].update(source="record",fact="每进一位客人，就在表里画一笔",reference="纸本客流表")
    assert inquiry.assess(p,e,qs)["action"]!="ready"
    qs[2]["reference"]="2026年12月19日，纸本客流表第七页"
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    doc=write(p,e,qs,[])
    assert not drafting.quality(p,e,qs,[],doc)
    doc["fields"]["caption"]="挪了衣架，客流就增加了"
    assert drafting.quality(p,e,qs,[],doc)


def test_creator_and_platform_availability_are_separate(store):
    p,a,b=store
    with core.conn(True) as db:
        e=notebook.entry(p,dict(topic="pair",products=[a["id"],b["id"]],pair_ok=True,main_product=a["id"]),db)
        assert notebook.entry(p,dict(form="story"),db,e)["main_product"]==a["id"]
        assert not notebook.entry(p,dict(products=[b["id"],a["id"]],pair_ok=True),db,e)["main_product"]
        with pytest.raises(core.Problem):notebook.entry(p,dict(main_product="C"),db,e)
        s=notebook.entry(p,dict(topic="details",products=[b["id"]]),db,e)
        assert s["main_product"]==b["id"]
        new=notebook.new_product(p["id"],dict(version=1,price_scope="会员",price_channel="shop",
                    valid_from="2027-01-01",valid_until="2027-01-31"),db,a)
        assert new["version"]==2
        with pytest.raises(core.Problem):notebook.new_product(p["id"],dict(valid_until="2026-01-01",version=2),db,new)


def test_explicit_reassignment_preserves_initial_request(store):
    p,a,_=store
    old=notebook.save_entry(p["id"],dict(topic="try",question="是否会透？",products=[a["id"]],no_pitch=True))
    payload=dict(topic="details",products=[a["id"]],origin_id=old["id"],time="10:15")
    with pytest.raises(core.Problem):notebook.save_entry(p["id"],payload)
    new=notebook.save_entry(p["id"],dict(payload,change_ok=True,origin_version=1))
    assert new["id"]!=old["id"] and new["origin_id"]==old["id"] and new["no_pitch"]
    assert core.one("entry",old["id"])==old


def test_scheduling_gives_one_answer_per_topic_not_per_packaging(store):
    p,e,qs=facts(store,"routine")
    week=notebook.week(p["id"],dict(start="2027-05-02",days=[dict(topic="routine",column="日常周"+"一二三四五六日"[i],
                                channel="shop" if i%2 else "store") for i in range(7)]))
    assets={}
    for q in qs:
        a=dict(id=q["asset"],project=p["id"],type="video",enabled=True,sha=q["sha"])
        assets[q["asset"]]=core.save("asset",a)
        core.save("proof",q)
    notebook.plan_coverage(p,week,qs,assets)
    assert [e["coverage"]["ready"] for e in week]==[True]+[False]*6
    for e in week[1:]:
        assert e["coverage"]["inquiry"]["action"]=="repeat"
        with pytest.raises(core.Problem):drafting.build(p["id"],e["id"],{"version":1})
    draft=drafting.build(p["id"],week[0]["id"],{"version":1})
    assert not draft["block"]


def test_seven_actual_events_make_seven_different_answers(store):
    p,e,qs=facts(store,"routine")
    week=notebook.week(p["id"],dict(start="2027-05-02",days=[dict(topic="routine") for _ in range(7)]))
    evidence_list=[]
    for item in ("花瓶","镜框","木凳","台灯","盆栽","纸箱","花篮"):
        one=deepcopy(qs)
        for q in one:
            q.update(id=core.uid(),asset=core.uid(),event=item,sha=core.uid(),fact=q["fact"]+"，旁边是"+item)
            q["work_sha"]=q["sha"]
            core.save("asset",dict(id=q["asset"],project=p["id"],type="video",enabled=True,sha=q["sha"]))
            core.save("proof",q)
        evidence_list.extend(one)
    notebook.plan_coverage(p,week,evidence_list,{q["asset"]:q for q in evidence_list})
    assert len({x["coverage"]["inquiry"]["idea"] for x in week if x["coverage"]["ready"]})==7
    docs=[drafting.build(p["id"],x["id"],{"version":1}) for x in week]
    assert len({tuple(d["lines"]) for d in docs})==7
    assert not any(d["block"] for d in docs)
    assert all(len({core.one("proof",i)["event"] for i in d["proofs"]})==1 for d in docs)



@pytest.mark.parametrize("kind",["sleeve","comfort","light","motive","traffic"])
def test_bounded_model_can_choose_its_opening_but_not_reverse_protected_lines(store,monkeypatch,kind):
    if kind=="light":p,e,qs=create_light(store)
    elif kind in ("sleeve","comfort"):p,e,qs=create_try(store,kind=="comfort")
    elif kind=="motive":
        p,e,qs=facts(store,"founder",question="我为什么开店？")
        qs[1].update(source="owner",fact="我开店是想让附近的人有地方改衣服")
    else:
        p,e,qs=facts(store,"record",question="怎样记录客流？")
        qs[2].update(source="record",fact="每进一位客人，就在表里画一笔",reference="2026年12月19日，纸本客流表")
    items=[store[1]] if e["products"] else []
    titles,slots=inquiry.editing_choices(p,e,qs,"")
    monkeypatch.setattr(drafting.local,"ready",lambda:True)
    for t in titles:
        for opening in slots[0]:
            raw=dict(title=t,lines=[opening,slots[1][0],slots[2][0]])
            monkeypatch.setattr(drafting.local,"chat",lambda *args,**kwargs:raw)
            lines,title,ai=drafting.direct(p,e,qs,items,"")
            assert title==t and lines==raw["lines"] and ai["raw"]==raw
            assert not ai["repaired"]
            doc=dict(lines=lines,fields=drafting.fields(p,e,lines,items,title,qs),
                     ai=ai,options=dict(voice="none",style="plain"))
            errors=drafting.quality(p,e,qs,items,doc)
            assert not errors,(t,opening,errors)
    raw=dict(title="所有人都能穿",lines=[slots[1][0],slots[2][0],"完全不透"])
    monkeypatch.setattr(drafting.local,"chat",lambda *args,**kwargs:raw)
    lines,title,ai=drafting.direct(p,e,qs,items,"")
    assert title==titles[0] and lines==[opts[0] for opts in slots]
    assert ai["raw"]==raw and ai["repaired"]==["标题","第1镜","第2镜","第3镜"] and not ai["selected"]


def test_scope_selects_one_of_two_answers_from_same_take(store):
    p,e,qs=create_try(store,True)
    position=dict(e,question="抬手后袖口到哪里？")
    assert inquiry.assess(p,e,qs)["idea"]!=inquiry.assess(p,position,qs)["idea"]
    focused=inquiry.scoped(p,position,qs)
    assert "勒手" in qs[1]["fact"] and "勒手" not in focused[1]["fact"]
    assert not drafting.quality(p,position,qs,[store[1]],write(p,position,focused,[store[1]]))


@pytest.mark.parametrize("field",["lines","title","caption","tags","keywords"])
def test_light_inner_layer_cannot_be_rewritten_in_public_copy(store,field):
    p,e,qs=create_light(store)
    doc=write(p,e,qs,[store[1]])
    if field=="lines":doc["lines"][0]="本次内搭穿的是长袖。"
    else:doc["fields"][field]="这次内搭换了黑色吊带"
    assert inquiry.check_copy(p,e,qs,doc["lines"],doc["fields"])


def test_light_contrast_requires_clear_view_and_same_named_layer(store):
    p,e,qs=create_light(store)
    qs[1]["view"]="机位没有变化，手臂没有遮挡，曝光保持不变"
    assert inquiry.assess(p,e,qs)["action"]=="ready"
    qs[2]["fact"]="逆光时看不清内搭轮廓"
    assert inquiry.assess(p,e,qs)["action"]!="ready"
    qs[2]["fact"]="逆光时能看见内搭轮廓"
    qs[0]["fact"]="里面穿了一件黑色吊带"
    assert inquiry.assess(p,e,qs)["action"]!="ready"


@pytest.mark.parametrize("question,kind",[
    ("窗边能透出背心吗？","light"),("内衬显不显？","light"),
    ("袖口紧不紧？","comfort"),("穿上有没有压迫感？","comfort"),
])
def test_alternative_phrasing_does_not_fall_back_to_generic_display(store,question,kind):
    p,e,qs=facts(store,"try",question=question)
    assert inquiry.intent(p,e)["kind"]==kind
    assert inquiry.assess(p,e,qs)["action"]!="ready"

