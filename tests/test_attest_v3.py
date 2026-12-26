"""Product statements. Input fixtures are fictional. No platform or model calls."""
from datetime import date, timedelta
from copy import deepcopy
import pytest
from studio import attest, evidence


SHIRT = dict(id="s", sku="A01", name="衬衫", color="浅蓝", price="199元", version=2,
             sizes="M码袖长60cm；L码袖长62cm", facts="浅蓝色，袖口有浅色纽扣，单侧胸袋")
PANTS = dict(id="p", sku="B01", name="长裤", color="米色", price="239元", facts="米色长裤", version=5)
SCARF = dict(id="c", sku="SF36", name="格纹围巾", color="酒红色", price="86.50元", facts="羊毛", version=7)
DRESS = dict(id="d", sku="DR57", name="连衣裙", color="米白", price="436", facts="棉95%，氨纶5%", version=8,
             sizes="M码裙长113cm；L码裙长118cm")
PAIR = [SHIRT, PANTS]


def inspect(text, products=(SHIRT,), channel='shop', lines=(), options=None, field='caption'):
    return attest.audit(list(products), lines, {field:text}, channel, options)


@pytest.mark.parametrize("text,items,bad", [
    ("今天这套，衬衫选浅蓝色，长裤选米色。", PAIR, False),
    ("今天这套，米色衬衫搭浅蓝色长裤。", PAIR, True),
    ("今天这套，衬衫选米色，长裤选浅蓝色。", PAIR, True),
    ("这件衬衫售价199元。", [SHIRT], False),
    ("这件衬衫售价239元。", [SHIRT], True),
    ("这条长裤售价199元。", [SHIRT], True),
    ("衬衫是深蓝色，长裤是米色。", PAIR, True),
    ("衬衫是浅蓝色，不是米色衬衫。长裤是米色。", PAIR, False),
    ("这件衬衫售价199元，这个价格不包含长裤。", [SHIRT], False),
    ("写给身高155厘米、关心袖长的人。", [SHIRT], False),
    ("这件衬衫衣长155厘米。", [SHIRT], True),
    ("写给155厘米的人。", [SHIRT], False),
    ("面向身高155cm的朋友。", [SHIRT], False),
    ("写给身高155厘米的人，衣长155厘米。", [SHIRT], True),
    ("身高155厘米就一定合身。", [SHIRT], True),
    ("写给身高155厘米的人，保证合身。", [SHIRT], True),
    ("模特身高155厘米。", [SHIRT], True),
    ("M码袖长60厘米。", [SHIRT], False),
    ("L码袖长62厘米。", [SHIRT], False),
    ("M码袖长62厘米。", [SHIRT], True),
    ("袖长60厘米。", [SHIRT], True),
    ("M码衣长60厘米。", [SHIRT], True),
    ("这件春款有XXXL号。", [SHIRT], True),
    ("试穿时请先核对尺码表。", [SHIRT], False),
    ("白色内搭在里面。", [SHIRT], False),
    ("这次内搭穿的是背心。", [SHIRT], False),
    ("这次顺光能看见内搭轮廓。", [SHIRT], False),
    ("这里的背心也卖199元。", [SHIRT], True),
    ("那一条裙子，售价199元。", [SHIRT], True),
    ("这条裤子卖１９９块钱。", [SHIRT], True),
    ("这件衬衫并不是深蓝色。", [SHIRT], False),
    ("这件衬衫不是浅蓝色。", [SHIRT], True),
    ("长裤配浅蓝色，衬衫选米色。", PAIR, True),
    ("浅蓝衬衣搭这条米色的长裤。", PAIR, False),
    ("长裤和衬衣合计199元。", PAIR, True),
    ("这套199元。", PAIR, True),
    ("长裤239元，衬衣199元。", PAIR, False),
    ("衬衣239元，长裤199元。", PAIR, True),
    ("长裤239元，衬衫239元。", PAIR, True),
    ("这件衣服卖199元。", [], True),
    ("这次不带商品。", [], False),
    ("今天穿米白色的连衣裙。", [DRESS], False),
    ("浅蓝色的连衣裙。", [DRESS], True),
    ("连衣裙选米白，围巾用酒红。", [DRESS,SCARF], False),
    ("连衣裙选酒红，围巾用米白。", [DRESS,SCARF], True),
    ("酒红围巾卖86.5元。", [SCARF], False),
    ("格纹围巾售价86.51元。", [SCARF], True),
    ("这款连衣裙的M码裙长113厘米。", [DRESS], False),
    ("这款连衣裙的M码裙长118厘米。", [DRESS], True),
    ("连衣裙棉95%，氨纶5%。", [DRESS], False),
    ("连衣裙氨纶95%，棉5%。", [DRESS], True),
    ("连衣裙是羊毛的。", [DRESS,SCARF], True),
    ("围巾是羊毛的。", [DRESS,SCARF], False),
    ("这身是纯棉。", [DRESS,SCARF], True),
    ("商品编号DR57售价436元。", [DRESS,SCARF], False),
    ("商品编号SF36售价436元。", [DRESS,SCARF], True),
    ("衬衫A01售价199元。", [SHIRT], False),
    ("这款B01的衬衫售价199元。", [SHIRT], True),
    ("只要199元，仅剩两件。", [SHIRT], True),
    ("这件衬衫售价不是199元。", [SHIRT], True),
    ("这件价格待定。", [SHIRT], True),
    ("这件每件卖199元，两件总共398元。", [SHIRT], True),
])
def test_assigned_values(text, items, bad):
    rows = inspect(text, items)
    assert bool(attest.problems(rows)) == bad, rows


@pytest.mark.parametrize("location", ["caption","title","tags","keywords","cover","lines"])
def test_all_writing_surfaces(location):
    for phrase,bad in (("长裤售价199元",True),("衬衫售价199元",False),("深蓝衬衣",True),("蓝衬衫",False)):
        rows = (attest.audit([SHIRT],[phrase],{},"shop") if location=="lines"
                else inspect(phrase, field=location))
        assert rows and all(r['field']==location for r in rows)
        assert bool(attest.problems(rows))==bad


@pytest.mark.parametrize("price,scope,chan,text,target,bad", [
    ("199元","券后","both","券后199元","shop",False),
    ("199元","券后","both","售价199元","shop",True),
    ("199元","券后","both","会员价199元","shop",True),
    ("199元","会员","both","会员可享199元","shop",False),
    ("199元","会员","both","领券后199元","shop",True),
    ("199元","单件","both","券后199元","shop",True),
    ("199元","单件","both","会员价199元","shop",True),
    ("199元","单件","store","门店价199元","shop",True),
    ("199元","单件","store","店里卖199元","store",False),
    ("199元","单件","both","直播间售价199元","store",True),
    ("199元","门店","store","这件门店售价199元","store",False),
    ("199元","电商","shop","电商价199元","shop",False),
    ("199元","电商","shop","售价199元","shop",True),
    ("券后199元","单件","both","售价199元","shop",True),
    ("券后199元","单件","both","领券后199元","shop",False),
    ("待核199元","单件","both","售价199元","shop",True),
    ("","单件","both","售价199元","shop",True),
    ("199元起","单件","both","售价199元","shop",True),
    ("199-239元","单件","both","售价239元","shop",True),
    ("199元","单件","both","今天限时199元","shop",True),
    ("199元","单件","both","秒杀199元","shop",True),
])
def test_conditions(price,scope,chan,text,target,bad):
    item = dict(SHIRT, price=price, price_scope=scope, price_channel=chan)
    assert bool(attest.problems(inspect(text,[item],target)))==bad


def test_time_range():
    today = date.today()
    def item(a,b):
        return dict(SHIRT,valid_from=(today+timedelta(days=a)).isoformat(),valid_until=(today+timedelta(days=b)).isoformat())
    assert not attest.problems(inspect("售价199元",[item(0,0)]))
    assert attest.problems(inspect("售价199元",[item(1,30)]))
    assert attest.problems(inspect("售价199元",[item(-10,-1)]))
    assert attest.problems(inspect("售价199元",[dict(SHIRT,valid_until="待核")]))
    assert not attest.problems(inspect("袖口有纽扣。",[item(-10,-1)]))


@pytest.mark.parametrize("current,claim,voice,style,bad", [
    ("浅蓝衬衫，售价199元。","开头第一句就报了衬衫价格，199元。","none","plain",False),
    ("先看全貌。","开头第一句就报了衬衫价格，199元。","none","plain",True),
    ("先看全貌。","这件衬衫售价199元。","none","plain",False),
    ("先看全貌。售价199元。","第一句就报价了。","none","plain",True),
    ("先看全貌。售价199元。","第一镜就报价了。","none","plain",False),
    ("先看全貌。售价199元。","第二句报了价格。","none","plain",False),
    ("先看全貌。售价199元。","第一秒就报价了。","none","plain",True),
    ("先看全貌。","第二句报了价格。","none","plain",False),
    ("先看全貌。","第2句的字幕有价格。","none","plain",False),
    ("先看全貌。","第二句口播有价格。","none","plain",True),
    ("先看全貌。","第二句口播有价格。","original","plain",True),
    ("先看全貌。","第二句的原声有价格。","ting","plain",True),
    ("先看全貌。","第二镜的字幕有价格。","ting","none",True),
    ("先看全貌。","第二镜旁白讲了价格。","ting","plain",False),
    ("先看全貌。","第1镜没有报价。","ting","plain",False),
    ("先看全貌。","第二镜没有报价。","ting","plain",True),
    ("先看全貌。","第一镜已报价格。","ting","plain",True),
    ("先看全貌。","先报了价格再看全貌。","ting","plain",True),
])
def test_location(current,claim,voice,style,bad):
    rows = inspect(claim,lines=[current,"衬衫售价199元。","请看袖口。"],options=dict(voice=voice,style=style))
    assert bool(attest.problems(rows))==bad,rows


def test_same_category_disambiguation():
    other = dict(SHIRT,sku="A02",id="s2",color="深蓝",price="159元")
    pair = [SHIRT, other]
    assert attest.problems(inspect("衬衫卖159元。",pair))
    assert not attest.problems(inspect("深蓝衬衫卖159元。",pair))
    assert not attest.problems(inspect("A02衬衫卖159元。",pair))
    assert attest.problems(inspect("A01衬衫卖159元。",pair))
    assert attest.problems(inspect("A01深蓝衬衫卖199元。",pair))
    assert attest.problems(inspect("A02浅蓝衬衫。",pair))


def test_shot_scope_and_trace():
    parts=[[SHIRT],[PANTS],PAIR]
    for wrong in ("长裤售价199元","长裤售价239元","衬衫售价239元"):
        errors=attest.problems(attest.audit(PAIR,[wrong,"下装","同框"],{},"store",line_products=parts))
        assert errors and "第 1 镜" in errors[0]
    rows=attest.audit(PAIR,["衬衫售价199元","长裤售价239元","同框"],
                      {"title":"衬衫和米色长裤"},"store",line_products=parts)
    assert not attest.problems(rows)
    assert [(r["index"],r["sku"],r["version"]) for r in rows if r["attribute"]=="价格"]==[(0,"A01",2),(1,"B01",5)]


def test_account_number_scope():
    p,e=dict(industry="apparel"),dict(goal="convert",topic="details",channel="shop")
    qs=[dict(products=["s"],person="none",fact="看胸袋",motion=False,view="看胸袋") for _ in range(3)]
    for sentence,bad in [
        ("写给身高155厘米、关心袖长的人。",False),
        ("写给身高155厘米、关心袖长的人。尺码实测为155厘米。",True),
        ("M码袖长60厘米。",False),
        ("M码袖长62厘米。",True),
        ("这款一共卖了199件。",True),
        ("这是A01。",False),
        ("价格199元。",False),
        ("只卖了199元。",True),
    ]:
        errs=evidence.evaluate(p,e,qs,[SHIRT],["看胸袋。"]*3,dict(caption=sentence))
        assert bool(errs)==bad,(sentence,errs)


@pytest.mark.parametrize("mode",["store","shop"])
def test_legacy_binding(mode):
    p=dict(SHIRT,sale_binding=dict(SHIRT,price="200元",price_channel=mode))
    frozen=deepcopy(p)
    plan=dict(mode=mode,clips=[{"text":"衬衫售价200元。"}],title="浅蓝衬衫",caption="",tags="",keywords="", options={"voice":"none","style":"plain"})
    assert not attest.legacy_issues(plan,p)
    assert attest.legacy_issues({**plan,"mode":"shop" if mode=="store" else "store"},p)
    for key in ("title","caption","tags","keywords"):
        assert attest.legacy_issues({**plan,key:"长裤售价200元"},p)
        assert attest.legacy_issues({**plan,key:"衬衫售价199元"},p)
        assert attest.legacy_issues({**plan,key:"深蓝衬衫"},p)
    assert p==frozen


@pytest.mark.parametrize("text,items,bad", [
    ("这条裤子，今天活动，售价199元。",[SHIRT],True),
    ("A01长裤。",[SHIRT],True),
    ("A01长裤售价199元。",PAIR,True),
    ("A01衬衫和B01长裤。",PAIR,False),
    ("这件售价199元，含一条长裤。",[SHIRT],True),
    ("衬衫售价199元，包含腰带。",[SHIRT],True),
    ("衬衫售价199元，不含腰带。",[SHIRT],False),
    ("售价199元，不含裤子和配件。",[SHIRT],False),
    ("长裤199。",[SHIRT],True),
    ("长裤仅需199。",[SHIRT],True),
    ("长裤人民币199元。",[SHIRT],True),
    ("这条裤子卖199元一条。",[SHIRT],True),
    ("深蓝衬衫售价199元，米色长裤239元。",PAIR,True),
    ("衬衣售价199元一件。",[SHIRT],False),
    ("这件衬衫的颜色偏深蓝一点。",[SHIRT],True),
    ("这条裤子是米色的，衬衫偏浅蓝。",PAIR,False),
    ("衬衫颜色是浅蓝的，袖口有浅色纽扣。",[SHIRT],False),
    ("M码，袖长60厘米。",[SHIRT],False),
    ("M码，袖长62厘米。",[SHIRT],True),
    ("M码、袖长60厘米。",[SHIRT],False),
    ("只谈衣长，不拿袖长替代。",[SHIRT],False),
    ("写给身高155厘米，关心袖长的人。",[SHIRT],False),
    ("写给身高155厘米的女生，一件M码正好合身。",[SHIRT],True),
    ("穿这条裤子去看看吧。",[SHIRT],True),
    ("带上常穿的裤子，到店试试这两种。",[SHIRT],False),
    ("看看这件和下装的比例。",[SHIRT],False),
    ("白色背心作为内搭。",[SHIRT],False),
    ("内搭的背心是白色的。",[SHIRT],False),
    ("穿的是白色背心，这条裙子售价199元。",[SHIRT],True),
    ("背心是白色的，报价199元。",[SHIRT],True),
    ("袜子价格199元。",[SHIRT],True),
    ("换成另一件衬衫。",[SHIRT],False),
])
def test_extra_sales(text, items, bad):
    rows=inspect(text,items)
    assert bool(attest.problems(rows))==bad,rows


@pytest.mark.parametrize("text,bad",[
    ("离近看，袖口翻折了一下。",False),
    ("同一件蓝衬衫，是敞开还是扣上？",False),
    ("留意动起来时的松紧。",False),
    ("试一下再决定。",False),
    ("看看这件衣服的袖口。",False),
    ("勒不勒手？",False),
    ("袖口会不会勒手？",False),
    ("舒不舒服？",False),
    ("透不透？",False),
    ("这件会不会透？",False),
    ("穿着很舒服。",True),
    ("袖口不勒手。",True),
    ("袖子并不紧绷。",True),
    ("回头客说很舒服。",True),
    ("谁穿都很舒适。",True),
    ("即使逆光也完全不透。",True),
    ("这件很透。",True),
    ("逆光时可以看到里面的背心。",True),
    ("日光下看不清里面的内搭。",True),
    ("内搭轮廓清晰可见。",True),
    ("我觉得这件会透。",True),
    ("这次我穿着不勒，推荐大家都来。",True),
    ("透不透？不会透！",True),
])
def test_legacy_original_clips_do_not_certify_wearer_or_light(text,bad):
    p=dict(SHIRT,sale_binding=dict(SHIRT,facts="很舒服、绝不透"))
    for mode in ("store","shop"):
        plan=dict(mode=mode,clips=[{"text":text}],title="衬衫细节",options={"voice":"none","style":"plain"})
        issues=attest.legacy_issues(plan,p)
        assert bool(issues)==bad,(text,issues)


def test_schedule_stays_inside_quote_window():
    today=date.today()
    p=dict(SHIRT,valid_from=today.isoformat(),valid_until=today.isoformat())
    for offset,bad in ((0,False),(1,True),(-1,True)):
        planned=(today+timedelta(days=offset)).isoformat()
        rows=attest.audit([p],[],{"title":"衬衫199元"},"shop",plan_date=planned)
        assert bool(attest.problems(rows))==bad,rows


@pytest.mark.parametrize("text,bad", [
    ("浅蓝衬衫一百九十九块。", True),
    ("衬衫售价两百块。", True),
    ("衬衫售价两百。", True),
    ("衬衫只要壹佰玖拾玖圆。", True),
    ("袖口和衣身用的是同一块布。", False),
    ("这两块面料都是浅蓝色。", False),
    ("这件衬衫收你219。", True),
    ("衬衫不是199元。", True),
    ("衬衫不卖199元。", True),
    ("衬衫不再卖199元。", True),
    ("衬衫卖199元。", False),
    ("衬衫199元起。", True),
    ("衬衫售价约199元。", True),
    ("衬衫价格在199元左右。", True),
    ("衬衫199元，需领券。", True),
    ("衬衫199元，会员专享。", True),
    ("衬衫199元，限时活动。", True),
    ("衬衫199元，门店专享。", True),
    ("门店只需要199元。", True),
    ("衬衫199元，今天看门店的试穿效果。", False),
    ("衬衫199元，单件不含配件。", False),
])
def test_spoken_price_and_suffix(text,bad):
    rows=inspect(text)
    assert bool(attest.problems(rows))==bad,rows


def test_adjacent_conditions_belong_only_to_one_quote():
    member = dict(SHIRT,price_scope="会员")
    assert not attest.problems(inspect("衬衫199元，会员专享。",[member]))
    assert attest.problems(inspect("衬衫199元。会员专享。",[member]))
    assert not attest.problems(inspect("长裤239元，会员衬衫199元。",[member, PANTS]))
    assert attest.problems(inspect("长裤239元，会员专享，衬衫199元。",[member, PANTS]))

