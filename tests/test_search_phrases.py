from studio import search_phrases as m, drafting
import pytest
@pytest.mark.parametrize("industry,fact,line,expected",[
 ('apparel','我给街坊改衣服','接着，我给街坊改衣服。',['改衣服']),
 ('apparel','真丝不能机洗','可以机洗',[]),
 ('apparel','客流增长没有证据','客流增长',[]),
 ('apparel','打算用木架记录客流','用木架记录客流',[]),
 ('apparel','没有胸袋','胸袋',[]),
 ('food','番茄片下锅','番茄片下锅。快来下单。',['番茄','下锅']),
 ('factory','按图纸核对板宽','按图纸核对板宽。合格。',['图纸','板宽']),
 ('factory','按照图纸看板厚','按照图纸看板宽',['图纸']),
 ('apparel','袖口有浅色扣子','不展示袖口',[]),
 ('apparel','来看看我的橱窗','看看我的橱窗',['橱窗']),
 ('apparel','电话 12345678 请问袖口','袖口',[]),
 ('apparel','我来试穿','试穿。想买同款请选码。',[]),
 ('food','番茄炒蛋','顾客说推荐番茄炒蛋。',[]),
 ('apparel','周女士的袖口','周女士的袖口',['袖口']),
])
def test_keyword_overlap(industry,fact,line,expected):
    vals=m.choices(dict(industry=industry),{},[line],[dict(fact=fact)])
    assert [a['term'] for a in vals]==expected
    assert all(a['shot']==1 for a in vals)

def test_scope_order_and_removal():
    p=dict(industry="apparel",city="杭州",name="小店")
    e=dict(channel="store",column="经营记录",topic="record",form="compare",audience="第一次来的街坊")
    qs=[dict(fact=f) for f in ["窗边","木架","我记下客流"]]
    lines=["窗边","木架","我记下客流"]
    d=drafting.fields(p,e,lines,[],proofs=qs)
    assert d["keywords"]=="杭州经营记录 · 小店 · 窗边 · 木架 · 客流"
    assert m.choices(p,e,lines[1:]+lines[:1],qs)==[]
    assert m.keywords(p,dict(e,channel="shop"),lines[:2]+["画一笔"],[],qs)=="经营记录 · 小店 · 窗边 · 木架"
