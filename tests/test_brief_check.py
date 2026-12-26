"""Story intent, not variable IDs or changed dates, is the acceptance criterion."""
import pytest
from studio import brief_check as brief, editorial, evidence, notebook

def req(topic,text,industry="apparel",scope="instructions"):
    p=dict(industry=industry)
    e=dict(topic=topic)
    (p if scope=='instructions' else e)[scope]=text
    return brief.requirements(p,e)

@pytest.mark.parametrize("topic,text,expected",[
    ("try","试穿袖口与版型",["silhouette","cuff"]),
    ("founder","只讲主理人为什么开店，不谈商品、试穿、尺码或销售",["motive"]),
    ("try","只讲主理人为什么开店，不谈商品、试穿、尺码或销售",[]),
    ("founder","不讲为什么开店，只拍开门",[]),
    ("routine","记录开门打扫、整理衣架和收工日常，全程无营销",["sweep","closing","hanger"]),
    ("routine","开店日常，不用拍收工，没有打扫",[]),
    ("tour","探访空间，介绍店铺动线和休息区，不卖货",["route","seat"]),
    ("care","分享怎么读洗标，不要引导试穿和下单",["wash"]),
    ("record","只讲店铺换陈列后怎么记录客流",["traffic"]),
    ("record","开店日常和经营记录，不要讲客流",[]),
    ("record","主理人、打扫、洗标和记录客流的具体方法",[]),
])
def test_requirements(topic,text,expected):
    assert req(topic,text)==expected

@pytest.mark.parametrize("phrase",["请勿带货","杜绝营销","不要卖东西","不谈商品，试穿，尺码或销售","不要任何营销","禁止引导成交","不能促销"])
def test_no_pitch_language(phrase):
    p=editorial.preferences(dict(industry="apparel",instructions=phrase))
    assert p["ban_sales"] and not p["focus"]

@pytest.mark.parametrize("s",["以后准备记客流","记录本上画了木架的位置","不记客流","客流多少，未来会在表格里记录","记录客流的方法","表格里没有记录客流","我统计过进店人数","用表格记录营业额"])
def test_not_a_counting_method(s):
    assert not brief.has('traffic',s)

@pytest.mark.parametrize('s',["每来一位客人，就在表里画一笔","我把进店人数按时段登记在表格里","客流表上，每进一位画一笔"])
def test_real_method(s):
    assert brief.has('traffic',s)

def test_motive_requires_testimony_and_corresponding_line():
    text='我开店是想让附近的人有地方改衣服。'
    bad='后来，我接过一把钥匙。'
    assert not brief.has('motive',bad)
    assert not brief.has('motive','我为什么开店？')
    assert not brief.supported('motive',dict(fact=text,source='visible'))
    q=[dict(fact=bad,source='owner'),dict(fact=text,source='owner'),dict(fact='我挂衣服。',source='visible')]
    assert not brief.missing(['motive'],q,[bad,text,'我挂衣服。'])
    assert brief.missing(['motive'],q,[text,bad,'我挂衣服。'])
    assert brief.check_copy([],q,[bad,bad,'我挂衣服。'],dict(title='我为什么开店'),'apparel','founder')
    assert brief.check_copy(['motive'],q,[bad,'我开店是为了给游客拍照。','我挂衣服。'],{},'apparel','founder')
    assert brief.check_copy(['motive'],q,[bad,text,'我挂衣服。'],dict(title='我开店是为了给游客拍照'),'apparel','founder')

def test_custom_single_shot_no_concatenation():
    k=req('factory','拍打样，必讲「砂块打磨」','factory','brief')
    assert k==['=砂块打磨']
    assert brief.missing(k,[dict(fact='砂块'),dict(fact='打磨')])
    assert brief.missing(k,[dict(fact='砂块打磨')],['没有砂块打磨'])
    assert not brief.missing(k,[dict(fact='我用砂块打磨')],['在板面上用砂块打磨。'])
    assert not req('routine','不用必讲「打扫」',scope='brief')
    assert req('factory','说明卡尺核验方法','factory','brief')==['caliper']
    assert req('food','展示切配到出餐','food','brief')==['prep']

def test_lock_before_automatic_fit():
    p=dict(id='A',industry='apparel',instructions='只讲怎么记录客流')
    e=dict(topic='record',goal='learn',products=[],selected={})
    def q(n,role,fact):
        return dict(id=n,asset=n,sha=n,work_sha=n,project="A",topic="record",role=role,
                    rights=True,verified=True,enabled=True,use="neutral",products=[],person="none",fact=fact)
    qs=[q('A',0,'窗边空着。'),q('B',1,'移开木架'),q('C',2,'以后准备记客流'),q('D',2,'每来一位客人，就在表里画一笔。')]
    assets={r["id"]:dict(sha=r["id"],enabled=True) for r in qs}
    auto=notebook.coverage(p,e,qs,assets)
    assert auto["ready"] and auto["shots"][-1]["proof"]=="D"
    manual=notebook.coverage(p,dict(e,selected={'2':'C'}),qs,assets)
    assert not manual["ready"] and manual["gaps"] and manual["shots"][-1]["proof"]=="C"

@pytest.mark.parametrize('s,bad',[
    ('点我头像，橱窗有同款。',True),('同款链接在主页，快去买吧。',True),
    ('欢迎进店选购。',True),('想要的姐妹直接拍。',True),('不需要下单。',False),('请勿购买。',False),
    ('今天不卖货，只看看这只袖口。',False),('不需要下单，但欢迎进店选购。',True),
    ('今天先拍橱窗，接着直接拍店面。',False),('正门就在橱窗右边。',False),
    ('从门口走到橱窗。',False),('点我头像。',True),('喜欢可以私信我。',True),
    ('请勿购买，来店选购。',True),('点\u200b击我的头像。',True),('点击主页看款。',True),
])
def test_no_sales_every_field(s,bad):
    p=dict(industry="apparel",ban_sales=True);e=dict(topic='try',goal='convert',channel='store')
    qs=[dict(fact=s,person='none',view=s,motion=False,products=[]) for _ in range(3)]
    for field in ('lines','title','caption','tags','keywords'):
        lines=['','',''];fs={}
        if field=='lines':lines[2]=s
        else:fs[field]=s
        assert bool(evidence.evaluate(p,e,qs,[],lines,fs))==bad,(field,s)

@pytest.mark.parametrize("s,sales",[("走进小店看看",False),("点进小店看看",True),("走进橱窗旁的门",False),("点开我的小店",True),("进主页看链接",True)])
def test_physical_store_vs_sales_invitation(s,sales):
    assert bool(evidence._INVITE.search(s))==sales

def test_caption_does_not_break_neighbours_or_initial_motive():
    from studio import render,drafting
    line='我开店是想给街坊一个改衣服的地方'
    before='后来，'+line+'。'
    assert "街\n坊" not in render.capcut_caption(before)
    assert "街\n坊" not in render.capcut_caption(line+'。')
    assert drafting.make_lines({'form':'story'},[{'fact':s} for s in ['我缝了一件衬衫',line,'陈列由我来做']])[1]==line+'。'
