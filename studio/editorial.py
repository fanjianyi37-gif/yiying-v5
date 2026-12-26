"""Small auditable set of account preferences. Do not infer permission from a topic."""
from __future__ import annotations
import re
import unicodedata

# Only positive mentions can set a default. Multiple matches require a person
# to choose the subject. Free prose never supplies facts, rights or a CTA.
_TOPICS = {
    "apparel": {
        "founder":r"主理人|店主人设|店主(?:的)?经历|为什么开店",
        "history":r"创业|开店历程|筹备开店|开业经历",
        "routine":r"门店日常|开店日常|收工日常|开门打扫|店铺日常",
        "tour":r"探店|探访空间|店铺动线|门店路线|走进店里",
        "customer":r"来访者|来访故事|顾客故事|顾客的故事|来访的朋友",
        "care":r"洗标|洗涤标|洗护方法|洗护知识",
        "record":r"记录客流|记录进店|经营记录|经营复盘|陈列调整|客流记录",
        "try":r"试穿|单款上身|抬手看袖口",
        "pair":r"整套搭配|两件搭配|上衣和下装",
        "details":r"商品细节|服装细节|做工细节"},
    "food": {
        "owner":r"主理人|开店经历|为什么开店",
        "food":r"做菜过程|出餐过程|备菜到出餐|一道菜的过程|烹饪步骤",
        "opens":r"开档日常|开档准备", "space":r"用餐环境|餐厅环境",
        "ingredient":r"食材笔记|原料介绍", "special":r"今日推荐|今日菜品",
        "order":r"点餐指南|怎么点餐"},
    "factory": {
        "owner":r"创办经历|厂长经历|办厂经历",
        "factory":r"打样流程|打样过程|工艺流程",
        "opens":r"车间日常|开工准备", "space":r"车间走访|参观车间",
        "quality":r"核验方法|尺寸核对|检测方式",
        "sample":r"看样咨询|看样要求", "quote":r"询价准备|询价清单"}
}
_NEG=r"(?:不要|不用|不能|不得|不许|禁止|无需|不|非|拒绝|避免|别|全程无|不允许|请勿|切勿|杜绝|严禁|没有|不需要)"
_ACTION=r"(?:再|做|加|谈|有|出现|强行|直接|任何|额外|引导|带|含|插入|添加|附加|加入|给出|进行|写|设置|硬|要|做成|的|说|请|提及|提|使用|式|强制|包含|鼓励|以|附带|作)"
_SELL=r"(?:cta|行动号召|引流|导购|促销|推销|销售|下单|营销|咨询|转化|卖货|带货|购买|卖衣|广告|成交|叫卖|卖东西|卖商品|卖产品|卖款|引导试穿|催单|逼单|催购|卖实物)"
_NO_PITCH=re.compile(_NEG+_ACTION+"{0,6}"+_SELL+"|"+_NEG+r"(?:谈|推荐|引导|提|出现)[^。；，,！!？?]{0,20}(?:或|和|与|、)"+_SELL)
_NO_DESTINATION=re.compile(
    _NEG+_ACTION+r"{0,6}(?:跳转|挂车|(?:商品|外部|购物|购买)?链接|外链|直播间|点头像|(?:真实|实物)销售)"
    r"|(?:不能|不得|不要|禁止|别)(?:把.{1,12})?写成[^。;!?]{0,20}(?:真实|实物)销售"
    r"|不(?:用|作|作为|可作为|能作为)购买依据")
_POLL_CLOSER=re.compile(
    r"(?:^|[。;!?,])(?:在)?(?:结尾|收尾|最后一句)(?:只|就|仅|用|请|让|问|给|邀请|观众|大家){1,6}"
    r"(?:选(?:择)?下(?:一处|一期|次)|[“「]?下(?:次|回|期)看.{1,12}还是)")
def normalize(s):
    return re.sub(r"[\s\u200b\u200c\u200d]","",unicodedata.normalize("NFKC",s)).lower()
def prohibits(s):
    text=normalize(s)
    return bool(_NO_PITCH.search(text) or _NO_DESTINATION.search(text) or _POLL_CLOSER.search(text) or re.search(
        _NEG+r"(?:谈|说|聊|提|拍|写|讲|引导|出现|包含|做)(?:(?:商品|价格|尺码|款式|品牌|产品|衣服|试穿|优惠|链接|购买|促销|销售)[、,或和与]){1,6}"+_SELL,text))
def protected(p):
    return bool(p.get("ban_sales") or prohibits(p.get("instructions","")))
def positive_clauses(text):
    """Omit a negated list, including continuations such as 不谈商品，试穿，尺码或销售."""
    skip=False
    for part in re.split(r"([,。;！？!?])",normalize(text)):
        if not part or part==",":continue
        if part in "。;！？!?":
            skip=False
            continue
        # A polar question ("能不能找到袖扣") doesn't prohibit that topic.
        tested=re.sub(r"能不能|会不会|有没有|可不可以|是不是|看不看得见","",part)
        if re.search(_NEG+r"|排除",tested):
            skip=True
            continue
        if skip and not part.endswith(("可以拍","可以讲","可以写","可以做")) and not re.match(r"(?:只|改|再|但|想|希望|仅|请|可以|记录|需要|介绍|拍|讲|展示|分享|说|重点|主打)",part):
            continue
        skip=False
        yield part
def preferences(p):
    text=normalize(p.get("instructions",""))
    positive=list(positive_clauses(text))
    hits={k for k,pat in _TOPICS.get(p.get("industry"),{}).items() if any(re.search(pat,v) for v in positive)}
    focus=next(iter(hits)) if len(hits)==1 else ""
    only=bool(focus and any(re.search(r"(?:只讲|全周只|整周只|只做|只写|只拍|只记录|仅讲|仅拍|仅做)",v)
                     and re.search(_TOPICS[p["industry"]][focus],v) for v in positive))
    return dict(focus=focus,exclusive=only,ambiguous=len(hits)>1,ban_sales=protected(p))
