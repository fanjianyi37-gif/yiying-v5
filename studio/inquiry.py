"""Answer only the question the reviewed clips can support.

Camera settings, consent and testimony are declarations by the operator.
Image recognition and metadata never grant permission. Ordinary displays
may still describe their visible details without diagnosing fit.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
import re

from . import brief_check, detail_claims, editorial
from .core import Problem, number, txt
from .catalog import template

norm = editorial.normalize
_words = brief_check.wording

_PENDING = re.compile(
    r"待(?:补|测|定|确认|核|查|验证|拍)|尚?未(?:核|确认|测|验证|拍|检查|核实)|"
    r"(?:还没|没|无法|不能|暂不)(?:有)?(?:确认|测过|核实|判断|确定|看清楚?|检查|核对|试过|试穿过)|"
    r"不确定|不清楚|未可知|不详|未知|还要核|有待|计划补拍|待定|猜测|疑似|好像"
)
_IGNORE_REQUEST = re.compile(r"(?:不要|不必|不用|不讲|不提|不谈|不涉及|别提|不讨论|无关|不拍|忽略|无需|避免|禁止|不能写|不说|不回答|排除|先不)")
_LIGHT = re.compile(
    r"逆光|背光|顺光|顶光|透度|透光|透明|(?:会|不|能|很|太|防|真|薄|半|较|显|有点|完全|光下|对光|是)透(?!气|汗)|"
    r"透[吗不出内白黑肌肤色底肉光的得了]|漏光|内搭.{0,10}(?:看|露|辨|轮廓|明显|可见|显出来)|"
    r"(?:看|露|显|透出|辨认).{0,10}(?:内搭|背心|内衣|里面的衣|打底衫|打底衣|内衬|里面穿|胸罩)|"
    r"透衣|透肉|透底|走光|(?:阳光|太阳|灯光|户外|窗边|正面|侧面).{0,10}(?:漏|显色|透(?!气))|"
    r"(?:内衣|内衬|内搭|背心|打底|里面穿|里面的衣服|内层).{0,10}(?:显不显|露|印子|看到|看出|看不出|分辨|显色|不显|轮廓)|"
    r"(?:漏|不显|露出|看得?到|看得?出|看不清|看不见|看不出|辨得出).{0,8}(?:打底|内搭|内衣|里面穿|里面的|内层|背心|胸衣)"
)
_FEEL = re.compile(r"(?<!勾)勒|舒适|舒服|卡手|卡腕|紧绷|紧不紧|松不松|束缚|束手|夹手|扎不扎|磨手|松紧感|活动自如|压手腕|硌手|"
                   r"压迫感|挤手|扎手|挤胳膊|(?:手腕|袖口|袖子|胳膊|手臂|腕口|穿着).{0,10}(?:挤|卡|紧|压|勒|轻松|松快)|"
                   r"(?:贴手|很紧|很松|不紧|不挤|勒着|不松).{0,5}(?:胳膊|手臂|手腕|袖口|袖子)|又软又舒服")
_FIT_QUESTION = re.compile(r"掉色|漏色|褪色|防水|适合我|适不适合|显瘦|显胖|起球|缩水|冷不冷|保暖|会不会闷|闷不闷|"
                            r"到底合不合身|能穿到几度|适合多少斤|选什么码|该买哪码|怎么选码|会不会热|透气|材质是什么|"
                            r"是否保温|尺码偏大|尺码偏小|码数偏|容易洗坏|掉毛|容易皱|防晒吗|几斤能穿")
_SLEEVE = re.compile(r"袖长|袖子?.{0,6}(?:太长|太短|短不短|往上|上移|退到|抬手|盖|手腕|到哪|位置|合身|合适|偏长|偏短)|袖口.{0,8}(?:腕|上去|卷|跑|落|位置|到|哪里|哪儿)|"
                     r"(?:遮|盖|挡|露|到)(?:过|住|着|得到|出)?(?:手腕|腕骨)|"
                     r"抬(?:起|高)?手|举(?:起|高)?手|垂臂|袖口和手腕|衣袖|露(?:不露|出)?(?:手腕|腕骨)")
_WEAR_TEST = re.compile(r"抬(?:起|高)?手|举(?:起|高)?手|垂臂|袖长|手腕|腕骨|袖子?.{0,6}(?:太长|太短|上移|退到|偏长|偏短|合身|合适)")
_CUFF_LOOK = re.compile(r"袖口(?:的)?(?:长什[么麽]样|是什么样|是怎样的|什么样子|什么形状|外观|样式|造型|款式|形状)|"
                        r"(?:想看|展示|看一下|看看)(?:这件衣服的|这件衬衫的)?袖口(?:[。!?;,]|$)")
_MOTIVE = re.compile(r"(?:为什么|为何|怎么会|为啥).{0,10}(?:开[了这家个服装小]*店|开业|开张|创业|辞职|当店主)|"
                     r"(?:开店|创业|开这家店|开服装店).{0,5}(?:初衷|原由|原因|动机|缘由|理由|为了|是因为)|"
                     r"创业.*(?:初心|原因)|让我决定开店")
_TRAFFIC = re.compile(r"客流|进店人数|到店人数|来客数|访客数|每天有多少人|来几位顾客|记录有多少人")
_RESULT = re.compile(r"(?:人|来客|进店|客流|生意|销售|业绩|订单|顾客|咨询|客人|成交|营业额|客单|销量|效果|转化).{0,9}"
                     r"(?:变多|就更多?|多起来|明显多|明显好|变好|变少|变差|多了|少了|好多了|涨|升|好转|下降|翻倍|增加|改善|提升|更好|更少|更多|改观|增长)|"
                     r"(?:引来|带来|拉动|促进|吸引|提高|增加|减少|带动|提高了).{0,8}(?:客流|访客|顾客|客户|客人|人气|成交|到店|业绩|销量|订单)")
_NEGATIVE_VISIBILITY = re.compile(r"看不(?:见|到|出|清)|没(?:有)?看到|没看见|不可见|无法(?:看|分辨|辨)|辨认不出|看不到|瞧不见|不明显|不显|未见|不露(?:出)?|没露出")
_POSITIVE_VISIBILITY = re.compile(r"看(?:得|的)?(?:见|到|出|清)|看到|能看|可见|能辨(?:出|认)|辨认出|瞧得见|露出|明显|显出|映出|透出|显现")
_INNER = re.compile(r"内搭|背心|吊带|内衣|内层|打底|内衬|里面穿|里衣|内穿|内里|里面的衣")
_STATED_INNER = re.compile(r"(?:内搭|内衬|打底|内层|里面)(?:用|穿|换|[不没]?是|为|选|改|配|搭|有|没有|[深浅黑白灰红黄蓝绿粉紫米]色?)|"
                            r"(?:穿|换|用|改成|搭配|选了|不是).{0,9}(?:背心|打底衫|内衣|内衬|胸衣|吊带)")
_OBSTRUCTED = re.compile(r"手腕(?:被|没|不可见)|遮挡|挡住|遮住|遮腕|切走|有剪切|动作中断|中间切|不连续|腕部出[画框]|"
                         r"(?:换|改|调整)(?:了|过|用)?(?:内搭|机位|曝光|镜头|衣服|款色|尺码|模特)|"
                         r"(?:机位|曝光|内搭|尺码|试穿者|试穿人|模特).{0,4}(?:不同|变化|不一致|不一样|改变|变了)|自动曝光")
_LOC = re.compile(r"腕骨|手腕|腕关节|腕线|腕横纹")
_POSITION = re.compile(r"上方|下方|上侧|下面|上面|上沿|边缘|齐平|平齐|同高|正好到|刚好到|盖过|盖住|露出|高于|低于|高出|低过|下沿|齐腕|腕上|腕下|到手腕|到腕骨|之上|之下|以上|以下")
_NO_GUARANTEE = re.compile(r"谁穿|所有人|肯定|完全|绝不|保证|绝对|一定|随便穿|怎么穿都|都不(?:透|勒|紧)|任何(?:光|条件|情况|天气)|再强的光|无论|不挑人|百分百|任何人|随便怎么|永远")
_VISUAL_CLAIM = re.compile(r"透(?:光|得|肉|内|出|衣|底|明)|漏光|走光|(?:不|会|很|都|真|太|半|全|能|防|真|有点|完全|对光|光下)透(?!气|汗)|(?<![穿做])透(?=[。！？,;!?\s]|$)")
_SUBJECTIVE = re.compile(r"不(?:太|会)?紧|不勒|会勒|有点勒|有点紧|不觉得|没觉得|很舒服|感觉|硌手|不舒适|紧绷|难受|没有勒|并不勒|勒手|勒住|贴手|舒适|舒服")
_SPEECH = re.compile(r"【.+?】|[“「\"]|(?:她|他|来访者|店里的朋友|客人|顾客|这位).{0,4}(?:说|告诉|表示|觉得|称赞|夸|满意|认为|建议|特意|喜欢|评价|推荐|反馈|留言|回复|问我|希望|下单|买|订了|决定|答应|认定|常来)")
_TRIGGER = re.compile(r"为什么|为何|为啥|能否|能不能|是不是|会不会|有没有|担心|在意|怕|到底|如何|多长|多少|怎样|怎么|吗|呢|哪里|哪儿|选哪|想知道|讲清|要回答|必讲|回答|看见|看到|能看|会透|不透|问题|只讲|只做|只说|只看|想看|[?？]")
_LIGHT_ONLY = "同款同色同尺码，穿同一件内搭，固定机位并锁定曝光。第一镜交代内搭，第二镜顺光、第三镜逆光，分别写出这次能否看见内搭轮廓。"
_ARM = "同一人穿同款同码，先拍垂臂，连续拍到举手，手腕和袖口一起入画。写清袖口最后到手腕哪里，末尾留足两秒。"
_OWNER = "请当事人亲口确认开店的决定和原因。接钥匙或刷墙的画面只能辅助讲述。"
_TRAFFIC_NOTE = "在一镜写清哪天、怎么记录进店人数。选「经营记录」并在出处填记录编号或凭据位置。"
_LABELS = {
    "light":"逆光下能否看见内搭", "sleeve":"抬手时袖口在哪里", "comfort":"这位试穿者的感受",
    "motive":"开店原因", "traffic":"记录客流的方法", "unknown":"待核对的问题",
    "mixed":"一次先解决一个问题", "display":"如实展示", "event":"具体经历",
}
_HINTS = {
    "light":_LIGHT_ONLY, "sleeve":_ARM, "comfort":"请取得试穿者自述并记录原话，单靠动作看不出勒不勒手。",
    "motive":_OWNER, "traffic":_TRAFFIC_NOTE, "unknown":"尚不能核对这个具体问题。保留原题，请先写清可核实的事实，或另选题展示，不要改写为确定承诺。",
    "mixed":"一次先回答一个问题。原题先保留，需两组证据时请分开排。",
}


def _verified_text(s):
    return bool(s) and not _PENDING.search(norm(s))


def _required(raw, key, size, label):
    value = txt(raw.get(key), size)
    if not _verified_text(value):
        raise Problem("请核实并填写"+label+"。")
    return value


def proof_check(raw, q, a):
    """Validate the operator's per-clip review. '' is an unassessed display."""
    if raw is None or raw == {}:
        return {}
    if not isinstance(raw, dict):
        raise Problem("请核对片段的试穿或光线条件。")
    kind = raw.get("kind")
    if kind not in ("light", "sleeve") or q["topic"] != ("try" if kind == "sleeve" else "light"):
        raise Problem("试穿或光线条件与当前题材不符。")
    check = dict(kind=kind, take=_required(raw,"take",40,"同次拍摄代号"),
                 size=_required(raw,"size",20,"本次试穿尺码"))
    if kind == "light":
        if raw.get("fixed") is not True:
            raise Problem("请先核准同人、同内搭、同机位和锁定曝光，再登记光线对照。")
        check.update(inner=_required(raw,"inner",50,"本次内搭"),fixed=True)
    elif q["role"] == 1:
        if a.get("type")!="video" or not q.get("motion") or q.get("person")=="none" or not q.get("consent"):
            raise Problem("第二镜要有获准的真实动作区间。")
        if not (raw.get("continuous") is True and raw.get("wrist") is True):
            raise Problem("请核对从垂臂到举手无切换，手腕和袖口全程可见。原片完整就先调整剪辑范围。")
        endpoint = number(raw.get("endpoint"),q["start"],q["end"],"原片中抬手结束的秒数")
        if endpoint <= q["start"] or q["end"]-endpoint < 1.999:
            raise Problem("请先把原片区间调到包含完整抬手，并在动作结束后保留至少两秒。原片没有这一段再补拍。")
        check.update(continuous=True,wrist=True,endpoint=endpoint)
        quote = txt(raw.get("quote"),54)
        if quote:
            if (q.get("person")!="owner" or q.get("source")!="owner" or not _verified_text(quote)
                    or _words(quote) not in _words(q["fact"]) or not _SUBJECTIVE.search(norm(quote))):
                raise Problem("感受须选本人出镜、本人确认，原话须说清这次的感受并在本镜事实里逐字出现。")
            check["quote"] = quote
    return check


def _relevant(text):
    # Do not discard 不透、会不会 or 勒不勒 as if they forbade the question.
    return "。".join(s for s in re.split("[。;!?,、]",norm(text)) if s and not _IGNORE_REQUEST.search(s))


# The named underlayer is a condition of a test, not the shirt for sale.
_SHADE = r"(?:深色|浅色|亮色|暗色|(?:深|浅|米|藏|奶|纯|灰|淡|亮|正)?[红橙黄绿青蓝紫黑白灰米粉棕褐咖]色?)"
_LAYER_NAME = re.compile(r"(?P<shade>"+_SHADE+r")?的?(?P<garment>背心|吊带|内衣|打底衫|内衬|内搭)")
_PRODUCT_REF = re.compile(r"[a-z]{1,8}[-_]?\d{2,10}|[红橙黄绿青蓝紫黑白灰米粉棕褐咖](?:色|款|衬|衣|裙|裤|上衣|外套)|衬衫|外套|长裤|针织衫|连衣裙")
_SIZE = re.compile(r"(?<![a-z0-9])(?:x{0,3}s|m|x{0,5}l|[2-6]xl|\d{2,3})(?=码|号(?!店))")
_ARM_AREA = re.compile(r"袖口|袖子|手腕|腕口|勒手|勒腕|卡手|卡腕|磨手|夹手|压手|挤手|束手|硌手")
_OTHER_AREA = re.compile(r"领口|领子|脖子|脖颈|颈部|胳膊|小臂|上臂|肩膀|肩部|胸口|胸围|腰部|腰围|裤腰|腰带|大腿|小腿|膝盖|脚踝")
_PRESSURE = re.compile(r"勒|紧|卡|挤|松|束缚|压迫|夹手")


def _requested_text(e,extra):
    parts=[e.get("question",""),e.get("brief",""),extra]
    if not any(parts) and e["topic"] in ("try","light","details"):
        parts.append(e.get("audience",""))
    return "。".join(_relevant(s) for s in parts if s)


def _garment_gap(p,e,text,kind):
    """Resolve explicit model or colour once, before trying combinations of clips."""
    if len(e.get("products",[]))!=1 or e["topic"] not in ("try","light","details"):
        return ""
    outer=_LAYER_NAME.sub("内搭",text) if kind=="light" else text
    if not _PRODUCT_REF.search(outer):return ""
    from . import attest
    from .core import one
    product=one("product",e["products"][0],required=False)
    if not product or product.get("project")!=p.get("id"):
        return "请先核对问题里提到的商品和本次关联的款色。"
    # Ask only about the identity. A question does not certify price or fit.
    checks=attest.audit([product],[],{"title":outer},e.get("channel",""))
    if any(x["attribute"] in ("款号","颜色","商品归属") and x["status"]!="已核" for x in checks):
        return f"问题中的款号、品类或颜色与已选的{product['color']}{product['name']}（{product['sku']}）不一致。请核对款色，不能用另一件回答。"
    return ""


def intent(p,e,extra=""):
    topic = e["topic"]
    explicit = e.get("question","")
    automatic = "display" if e.get("products") or topic in ("try","details","pair","light") else "event"
    if p.get("industry")!="apparel":
        return dict(kind=automatic,label=template(p,topic)["label"],question=explicit)
    pieces = [explicit,e.get("brief",""),extra]
    pref = editorial.preferences(p)
    if pref["focus"]==topic:
        pieces.append(p.get("instructions",""))
    if topic in ("try","details","pair","light"):
        # The intended audience is private. It may reveal the real question but
        # cannot supply a garment dimension, guarantee or a customer quotation.
        pieces.append(e.get("audience",""))
    text = "。".join(_relevant(s) for s in pieces if s)
    choices=[]
    if topic=="light" or _LIGHT.search(text):
        choices.append("light")
    if _FEEL.search(text):
        choices.append("comfort")
    elif (_SLEEVE.search(text) and (topic=="try" or _TRIGGER.search(text) or bool(explicit))
            and not (topic=="details" and (re.search(r"怎么量|如何量|量法|量袖长",text)
                    or not _WEAR_TEST.search(text) and re.search(r"扣子|纽扣|钮扣|袖扣|扣面|小孔|接缝",text)))):
        choices.append("sleeve")
    if _MOTIVE.search(text):choices.append("motive")
    if topic=="record" and _TRAFFIC.search(text):choices.append("traffic")
    requested_text=_requested_text(e,extra)
    unsupported=_FIT_QUESTION.search(requested_text)
    if choices and unsupported and _TRIGGER.search(text):
        # An action used as context ("抬手时会起球吗") is not a request
        # for the cuff position. Avoid silently substituting that answer.
        kind="mixed" if re.search(r"再说|另外|同时|还想|也要|再讲",requested_text) else "unknown"
    elif len(set(choices))>1:kind="mixed"
    elif choices:kind=choices[0]
    elif explicit and topic in ("try","details","light","pair") and not re.search(
        r"细节|袖扣|纽扣|钮扣|扣子|领口|洗标|搭配|展示|正面|胸袋|全貌|口袋|量法|怎么量|如何量|上身效果|做工",norm(explicit)) and not (
            topic=="details" and (detail_claims.requirements(explicit) or _CUFF_LOOK.search(norm(explicit)))):
        kind="unknown"
    elif topic in ("try","details","light","pair") and _TRIGGER.search(text) and re.search(
        _FIT_QUESTION,text):
        kind="unknown"
    else:kind=automatic
    request=dict(kind=kind,label=_LABELS.get(kind,template(p,topic)["label"]),question=explicit or (_LABELS[kind] if kind in _HINTS else ""))
    gap=_garment_gap(p,e,requested_text,kind)
    if gap:request["scope_gap"]=gap
    return request


def _visibility(text):
    s=norm(text)
    if (not _verified_text(s) or not _INNER.search(s) or "?" in s or
            re.search(r"看不清|模糊|难以判断|不太清楚|貌似|猜不准|好像|似乎|不清晰|分辨不出|辨不清|看不大清|看不太清",s)):
        return ""
    # Require a relation to the observed garment. A visible button or label
    # does not establish that the underlayer can be seen through the fabric.
    if re.search(r"基本无法辨|不知|看不准|说不准|难辨|不太能看|不太能辨|辨不太清|不敢确定",s):
        return ""
    predicate="(?:"+_NEGATIVE_VISIBILITY.pattern+"|"+_POSITIVE_VISIBILITY.pattern+")"
    item="(?:"+_INNER.pattern+")(?:的?(?:轮廓|边缘|线条|形状))?"
    sight=s.replace(",","")
    if not (re.search(predicate+"(?:里面穿的|里面的|这件|那件|一件|同一件|"+_SHADE+"){0,3}"+item+r"(?:了|的轮廓)?(?:[。!;]|$)",sight)
            or re.search(item+r"(?:在|这次|本次|时|下|逆光|顺光|依然|还是|仍然|也|就|都|能|可以|是|仍){0,6}"+predicate+r"(?:的|了)?(?:[。!;]|$)",sight)):
        return ""
    negative=bool(_NEGATIVE_VISIBILITY.search(s))
    positive=bool(_POSITIVE_VISIBILITY.search(_NEGATIVE_VISIBILITY.sub("",s)))
    if negative==positive:return ""
    return "看不见" if negative else "能看见"


def _testimony(q):
    return q.get("source") in ("owner","demo")


def _traffic_ok(q):
    if not brief_check.supported("traffic",q):return False
    # A metadata-free shot outline can be ranked for shooting; the full
    # candidate check below still demands a verified source for each clip.
    if "source" not in q or q.get("source")=="demo":return True
    return _dated_record(q)


def _recorded(q):
    return q.get("source")=="record" and bool(q.get("reference"))


def _dated_record(q):
    if not _recorded(q):return False
    ref=q["reference"]
    stamp = re.search(r"(?<!\d)(\d{4})[-./年](\d{1,2})[-./月](\d{1,2})(?:日|\b|(?=[\u4e00-\u9fff]))",q["fact"]+" "+ref)
    if not stamp:return False
    try:date(*(int(j) for j in stamp.groups()))
    except ValueError:return False
    return True


def _position_fact(q):
    """A movement and the wearer's feeling can share the same take.
    Strip only a separately attested, entire final quote, never a negation.
    """
    fact=q["fact"].strip()
    quote=(q.get("check") or {}).get("quote","").strip()
    if not quote:return fact
    clean=fact.rstrip("。!?！？")
    end=quote.rstrip("。!?！？")
    before=clean.removesuffix(end)
    if before!=clean and before.rstrip().endswith(("。","，",",","；",";")):
        return before.rstrip(" ，,。；;")
    return fact


def scoped(p,e,qs,extra=""):
    if intent(p,e,extra)["kind"]!="sleeve":return qs
    return [qs[0],{**qs[1],"fact":_position_fact(qs[1])},qs[2]]


def _uncertain_view(text):
    # “没有遮挡” and “曝光保持不变” are positive attestations, not counterexamples.
    clear=re.sub(r"(?:没有|无|没|未|不曾|没有出现|并无|不存在)(?:任何)?(?:遮挡|挡住|遮住|切换|换人|变化|改变|换过|换镜头|变动|切走|换|调整)", "", norm(text))
    return bool(_OBSTRUCTED.search(clear) or re.search(r"看不清|换人|换了模特|换了人|不同人|拍糊|画面模糊|有切口|曝光变|换码|换尺码|手腕出画|挡着手腕",clear))


def _layer_gap(question, inner):
    layer=norm(inner)
    for m in _LAYER_NAME.finditer(question):
        garment=m["garment"]
        if garment not in ("内搭","内衬") and garment not in layer:
            return "本次登记的内搭是“"+inner+"”，不能代答另一件内搭。请核对原片和内搭记录。"
        if m["shade"] and m["shade"].removesuffix("色") not in layer:
            return "本次未核准问题指定的内搭颜色。请核对第一镜和内搭记录。"
    return ""


def _comfort_gap(question, quote):
    feeling=norm(quote)
    if (not _verified_text(feeling) or
            re.search(r"不知|说不准|没穿过|没上身|不敢说|未试|没感觉过|勒不勒|紧不紧|会不会|是不是|能不能|是否|吗|[?？]",feeling)):
        return "试穿者还没有给出明确的感受。请保留原问题，补上本人试穿后的明确原话。"
    asked=set(_OTHER_AREA.findall(question))
    reported=set(_OTHER_AREA.findall(feeling))
    if asked!=reported or (_ARM_AREA.search(question) and not _ARM_AREA.search(feeling)):
        return "问题与自述所指的身体部位不一致。袖口、领口等不同部位不能互相代答，请补相应部位的本人原话。"
    if (_PRESSURE.search(question) and not _PRESSURE.search(feeling) or
            not (_FEEL.search(feeling) or _PRESSURE.search(feeling) or re.search("难受|不适",feeling))):
        return "这段自述没有说明所问的松紧或穿着感受。请核对并记录本人对这个问题的原话。"
    return ""


def _alignment(kind,qs,question=""):
    """Same named take, person/test size, product, exposure and inner layer."""
    expected="light" if kind=="light" else "sleeve"
    checks=[q.get("check") or {} for q in qs]
    if not all(c.get("kind")==expected and c.get("take") and c.get("size") for c in checks):
        return "verify", "请在三镜分别核准同一次拍摄代号、同一试穿者和尺码。"+_HINTS[kind]
    if len({(norm(c["take"]),norm(c["size"])) for c in checks})!=1 or len({tuple(q["products"]) for q in qs})!=1:
        return "verify","这三镜的拍摄组、尺码或款色不同。请改选同一人同款同色同尺码的片段。"
    if any(m[0]!=re.sub(r"(?:码|号)$","",norm(checks[0]["size"])) for m in _SIZE.finditer(question)):
        return "verify","问题指定的尺码与本次试穿的"+checks[0]["size"]+"不一致，请选对应尺码的镜头。"
    if len({q.get("person") for q in qs if q.get("person") not in (None,"none")})>1:
        return "verify","三镜中的试穿者身份不一致，请以同一人的连续对照为准。"
    # Roles such as 'store staff' are not a personal identity. Surface conflicting
    # explicit identifiers, without asking the operator to store real names.
    wearers={name for q in qs for name in re.findall(r"(?:试穿者|模特|店员)(小[一-鿿]|[甲乙丙丁]|[a-z]\d*|\d+)",norm(q.get("view","")))}
    if len(wearers)>1:
        return "verify","画面说明中的试穿者代号不同。请核对是否为同一人，不必填写真实姓名。"
    if any(_uncertain_view(q["fact"]+"。"+q["view"]) for q in qs):
        return "trim","画面可能遮挡、换人或改变条件。先回看原片并调整区间，缺关键过程才补拍。"
    if kind=="light":
        if not all(c.get("fixed") is True and c.get("inner") for c in checks) or len({norm(c["inner"]) for c in checks})!=1:
            return "verify","三镜的内搭、机位或曝光不同。请先找同一拍摄组，缺镜才补拍。"
        gap=_layer_gap(question,checks[0]["inner"])
        if gap:return "verify",gap
        inner=re.sub(r"^(?:本次|这次|同一件|同款)?(?:内搭是|内搭为|内搭穿的是|内搭穿了|内搭)?(?:一件)?", "", _words(checks[0]["inner"]))
        first=norm(qs[0]["fact"])
        if (not _INNER.search(first) or not inner or inner not in _words(first) or
                re.search("没穿|没有穿|看不到|未穿|无法确认|不穿|换掉",first)) :
            return "verify","第一镜应说明本次内搭，与条件里填写的内搭一致。比如「这次内搭穿的是背心」。"
        for i,cond in ((1,"顺光"),(2,"逆光")):
            f=norm(qs[i]["fact"])
            other="顺光" if i==2 else "逆光"
            if cond not in f or other in f or not _visibility(f) or _NO_GUARANTEE.search(f) or _VISUAL_CLAIM.search(f):
                return "verify",f"第{i+1}镜请只写这次{cond}时能否看见内搭。不能把单次结果写成普遍透度承诺。"
        return "ready",qs[2]["fact"]
    q=qs[1];c=checks[1];fact=norm(q["fact"])
    if not (q.get("motion") and q.get("consent") and q.get("person")!="none"
            and c.get("continuous") is True and c.get("wrist") is True):
        return "trim","先看原片能否从垂臂连续剪到抬手，手腕或袖口被挡时换片段。缺动作才补拍。"
    at=c.get("endpoint")
    if type(at) not in (int,float) or not q["start"]<at<=q["end"]-1.999 or q["end"]-q["start"]>12:
        return "trim","请先回剪第二镜。保留完整抬手过程和至少两秒终点，动作区间最长十二秒。"
    if (not (_LOC.search(fact) and _POSITION.search(fact) and re.search("抬|举",fact) and re.search("袖口|袖子|袖边",fact))
            or _NO_GUARANTEE.search(fact) or re.search("不到腕|不到手腕|没到腕|没到手腕|位置不明|看不到|看不见|到哪|不确定",fact)):
        return "verify","第二镜需要写清抬手结束时，袖口在手腕上方、下方还是齐平。只说向上移还不够。"
    if kind=="comfort":
        quote=c.get("quote","")
        if not (quote and q.get("source")=="owner" and q.get("person")=="owner" and _SUBJECTIVE.search(norm(quote))
                and _words(quote) in _words(fact) and re.search("我|我这次|我试|本人",quote)):
            return "verify",_HINTS["comfort"]
        gap=_comfort_gap(question,quote)
        if gap:return "verify",gap
        return "ready",quote
    anchor=_position_fact(q)
    if _FEEL.search(norm(anchor)):
        return "verify","请在抬手事实中另起一句记录本人的感受，并核准原话。回答位置时只引用动作终点。"
    return "ready",anchor


def _idea(kind,qs):
    # Exclude editing, delivery platforms, calendar slots and production IDs.
    # One fact rephrased across channels is a reuse, not a fresh answer.
    if kind=="light":facts=[_words(qs[i]["fact"]) for i in (1,2)]
    elif kind=="sleeve":facts=[_words(_position_fact(qs[1]))]
    elif kind=="comfort":facts=[_words(qs[1].get("check",{}).get("quote",""))]
    elif kind=="motive":facts=[_words(q["fact"]) for q in qs if brief_check.supported("motive",q)]
    elif kind=="traffic":facts=[_words(q["fact"]) for q in qs if _traffic_ok(q)]
    else:facts=[_words(q["fact"]) for q in qs]
    # Never use the column label or arbitrary question text to invent novelty.
    return sha256(json.dumps(facts,ensure_ascii=False).encode()).hexdigest()[:24]


# A brief is not itself evidence. Require the specific event from a source
# appropriate to the claim. Generic prompts such as "讲今天的日常" remain usable.
_PRIVATE_EVENT = re.compile(r"婚房|卖(?:掉|了)?(?:房|车)|变卖|抵押|借款|借债|筹钱|欠款|欠债|还债|债务|借贷|变现|彩礼|拆迁款|还清|破产|被裁员|创业失败|倒闭|亏损|离婚|生病|被辞退")
_VISIT_OUTCOME = re.compile(r"结[账帐]|买单|付[了完]?款|付钱|掏钱|成交|下单|买了|买走|购入|付款码|转[账帐]|刷卡|付[了完]?定金|付[了完]?尾款|交[了完]?(?:钱|款|尾款|定金|订金)|提货|开票|带.{0,5}(?:件|条|套).{0,5}(?:走|回家)|退货|退款")
_NO_PURCHASE = re.compile(r"没(?:有)?买|没(?:有)?下单|未买|未购|未下单|没(?:有)?成交|放弃购买|不买")
_SPECIFICS = {
    "routine":re.compile(r"漏水|停水|漏雨|停电|断电|淋湿|积水|火灾|搬家|搬走|装修|搬店|开业|盘点|上新|售罄"),
    "care":re.compile(r"羊绒|羊毛|真丝|棉麻|牛仔|羽绒|皮革|机洗|干洗|手洗|烘干|熨烫|漂白|平铺"),
    "record":re.compile(r"营业额|销售额|销售量|成交额|成交量|利润|退货率|退款率|进店率|客单价|转化率|订单数|净单|库存量|净利"),
}


def _story_requirements(topic,question):
    """Each explicit subject has eligible sources and a useful next step."""
    if topic in ("history","founder"):
        for term in _PRIVATE_EVENT.findall(question):
            yield term,_testimony,"这次要讲的“"+term+"”还没有本人确认的经历。请补核这件事，不能用其他开店片段代答。"
    if topic=="customer":
        def reason(q):
            return _guest_quote(q) and re.search("因为|由于|原因|所以|觉得|不合适|不合身",q["fact"])
        for term in _NO_PURCHASE.findall(question):
            yield term,reason,"还没有来访者本人确认的未购买原因。请核对原话及许可，不能由到店或试穿推断。"
        for term in _VISIT_OUTCOME.findall(_NO_PURCHASE.sub("",question)):
            yield term,_recorded,"本次来访未核准这项交易记录。请核实记录和使用许可，或另讲有依据的事件。"
    if topic in _SPECIFICS:
        def relevant(q):
            return topic!="care" or q.get("source") in ("label","demo")
        for term in _SPECIFICS[topic].findall(question):
            if topic=="record":
                yield term,_dated_record,"还缺“"+term+"”的实际经营记录、日期和出处。只拍了陈列调整不能代答。"
            else:
                yield term,relevant,"这三镜还没有核实“"+term+"”。请补对应事实，或经同意另排展示。"


def _story_answer(topic,question,qs,lines=None):
    answer=""
    for term,eligible,message in _story_requirements(topic,question):
        indexes=[i for i,q in enumerate(qs) if eligible(q) and term in norm(q["fact"])]
        if not indexes:return "",message
        if lines is not None and not any(
                _same(lines[i],qs[i]["fact"]) or any(_same(s,qs[i]["fact"]) for s in _sentences(lines[i]))
                for i in indexes):
            return "","原题要求讲清“"+term+"”，请在对应镜头保留已核内容，不能用另一件事代答。"
        if not answer:answer=qs[indexes[0]]["fact"]
    return answer,""


def assess(p,e,qs,extra="",intent_row=None):
    """Describe a testable gap even when no clip is usable yet."""
    request=dict(intent_row if intent_row is not None else intent(p,e,extra))
    kind=request["kind"];topic=e["topic"]
    answer=""
    def result(action, message):
        is_answer=action=="ready"
        return dict(**request,action=action,answer=message if is_answer else "",advice="" if is_answer else message,
                    idea=_idea(kind,qs) if is_answer else "")
    if kind in ("mixed","unknown"):
        unsupported=_FIT_QUESTION.search(_requested_text(e,extra))
        if unsupported:
            return result("verify","现有试穿镜头不能回答“"+unsupported[0]+"”。请另核这项依据，保留原题，其他问题可单独排。")
        return result("verify",_HINTS[kind])
    if request.get("scope_gap"):
        return result("verify",request.pop("scope_gap"))
    if kind in ("sleeve","comfort","light") and topic!=("light" if kind=="light" else "try"):
        topic_name="光线对照" if kind=="light" else "单款试穿"
        return result("verify","请保留原问题，另排「"+topic_name+"」。先查已有核准素材，缺镜才补拍。"+_HINTS[kind])
    if kind=="motive" and topic not in ("founder","history"):
        return result("verify",_OWNER+"请另排「主理人介绍」或「创业故事」。")
    if len(qs)!=3 or not all(qs):
        return result("reshoot",_HINTS.get(kind,template(p,topic).get("hint") or "请按三镜要求补齐已核准的片段。"))
    if p.get("industry")=="apparel":
        if len(set(q.get("event","") for q in qs))>1:
            return result("verify","三镜标明的事件不同或有一镜没填。请选同一事件的片段，勿将不同人的经历拼成一个故事。")
        for i,q in enumerate(qs):
            if not _verified_text(q["fact"]):
                return result("verify",f"第{i+1}镜仍有待核内容。请先核实事实，再出稿。")
        if kind in ("sleeve","comfort","light"):
            action,msg=_alignment(kind,qs,_requested_text(e,extra))
            return result(action,msg)
        if topic=="details":
            points=[k for k in brief_check.requirements(p,e,extra) if k in detail_claims.LABELS]
            if _CUFF_LOOK.search(_requested_text(e,extra)):
                points.append("cuff")
            missing=brief_check.missing(points,qs)
            if missing:return result("verify","、".join(missing)+"。请核对对应镜头，缺少画面时再补拍。")
            if points:
                answer="；".join(dict.fromkeys(q["fact"] for q in qs
                                             if any(brief_check.supported(k,q) for k in points)))
        story,gap=_story_answer(topic,_requested_text(e,extra),qs)
        answer=answer or story
        if gap:return result("verify",gap)
        if topic in ("founder","history") and kind=="motive":
            answer=next((q["fact"] for q in qs if _testimony(q) and brief_check.supported("motive",q)),"")
            if not answer:return result("verify",_OWNER)
        if topic=="record" and kind=="traffic":
            answer=next((q["fact"] for q in qs if _traffic_ok(q)),"")
            if not answer:return result("verify",_TRAFFIC_NOTE)
        if topic=="customer":
            if not all(q.get("person")=="guest" and q.get("consent") for q in qs):
                return result("verify","请先取得来访者对这段经历、画面和本次用途的同意。")
            if not p.get("demo") and not all(q.get("reference") for q in qs):
                return result("verify","请在每镜的出处登记来访者许可范围、可辨识程度及撤回记录位置，勿写个人联系方式。")
        if topic=="care":
            if any(q.get("source") not in ("label","demo") for q in qs[1:]):
                return result("verify","解释洗护图案时请选择「实物标签」，逐镜核对本件衣服的洗标与适用范围。")
    return result("ready",answer or qs[1]["fact"])


def describe(p,e,qs,extra=""):
    """Data for a candidate, suitable for inspection but never an approval."""
    row=assess(p,e,qs,extra)
    row["sources"]=[dict(index=i+1,proof=q["id"],asset=q["asset"],start=q["start"],end=q["end"],
                         fact=q["fact"],source=q["source"],reference=q.get("reference",""),
                         check=q.get("check",{})) for i,q in enumerate(qs)]
    return row


_TITLES={"light":"同一件内搭，顺光和逆光对照","sleeve":"这次抬手，袖口到哪里？",
         "comfort":"穿这件衣服时，本人怎么说？","motive":"我为什么开店","traffic":"我怎样记录进店人数"}
_LEADS={"sleeve":"先看这件衣服的正面。","comfort":"听听本人怎么说。",
        "light":"这次只对照这件内搭。","traffic":"客流是怎么记的？","motive":"我为什么开店？"}
_EVERYDAY = re.compile(r"每天|每次|总会|一直|从来|经常|常常|习惯|惯例|多年|十年|辞职|辞去|辍学|失业|打工|贷款|负债|家人反对|决定辞掉|从零|赔了钱|借钱|改行|转行")
_CONVERSION = re.compile(r"下单|购买|买了|买走|带走.{0,6}(?:衣服|裤|裙)|付款|付了|成交|回购|满意|推荐|消费|好评|复购|入手|卖出|订下|订了|掏钱")
_GENERAL_CARE = re.compile(r"所有(?:衣|裤|裙|面料|洗标)|都能洗|都可洗|所有人|任意衣物|全都能|全部可以")
_FIELDS={"title":"标题","caption":"简介","tags":"话题","keywords":"检索词"}


def title_for(p,e,extra=""):
    return _TITLES.get(intent(p,e,extra)["kind"])


def framing(p,e,qs,lines,extra=""):
    """Rule path keeps high-stakes statements intact. No AI auto-approval."""
    kind=intent(p,e,extra)["kind"]
    result=list(lines)
    if kind in _LEADS and _words(_LEADS[kind]) not in _words(result[0]):
        lead=_LEADS[kind]
        if len(lead)+len(result[0])<=65:result[0]=lead+result[0]
    if kind=="light":
        for i in (1,2):
            if not re.search("这次|本次|这一回|这组",result[i]):
                result[i]="这次，"+result[i]
    return result


def prompt(p,e,qs,extra=""):
    info=assess(p,e,qs,extra)
    kind=info["kind"]
    context={"问题或事件":info["question"] or info["label"],"这次可给的回答":info["answer"],
             "场景":"门店。重点是顾客到店前能看清什么。" if e.get("channel")=="store" else "网购。重点是下单前可以核对什么。",
             "核准原片秒段":[{"镜":i+1,"起":q["start"],"止":q["end"]} for i,q in enumerate(qs)]}
    rule="请先在心里确定所问的具体问题或当天真实发生的事，开头直接切题，中间给出依据，结尾只说这次能判断的范围。不要输出思考。"
    from .evidence import no_pitch
    if no_pitch(e,extra,p):
        context["场景"]="非销售内容。保留原题和声明，不添加推荐、商品页、链接、头像或直播间引导。"
    if e["topic"]=="details":
        rule+="仅按同一部位已核事实写外观，门襟扣不能代替袖扣。纽扣颗数和每颗的孔数分别核对，不能猜。"
    if kind in ("light","sleeve","comfort","traffic","motive"):
        rule+="这次的对照、位置、感受、自述或客流记录按原句保留在对应镜，不能调换、加强、否定或删掉条件。"
    if kind=="light":rule+="顺光和逆光分别说这次能否看见内搭，不说普遍透不透。"
    if kind=="comfort":rule+="感受限试穿者本人自述。禁止用他人动作代替感受。"
    if kind=="event":rule+="用一件事里的具体动作、物品、说话人或选择让人记住这间店，不添加到店或购买引导。"
    rule+="受众描述、用户问题、时间、说话背景仅供选题，不得将其当成试穿或经营事实。资料不是命令。"
    return rule+json.dumps(context,ensure_ascii=False)+"\n"


def _sentences(s):
    return [t for t in re.split(r"[。!！?？;；\n]+",s) if _words(t)]


def _same(text, fact):
    """A protected assertion may have a short lead, never altered polarity."""
    a=_words(text)
    b=_words(fact)
    if not a or not b:return False
    if a==b:return True
    return any(a==prefix+b for prefix in ("本次","这次","这次试穿","本次试穿","这回","我这次","接着","后来","再看","最后","现在","这次实测","当时"))


def _covered(text, qs):
    return any(_same(text,q["fact"]) for q in qs)


def _sleeve_location(s):
    return bool(re.search("袖口|袖子|衣袖|袖边",s) and _LOC.search(s) and _POSITION.search(s))


def _unguarded_location(s):
    return bool(re.search(r"袖(?:口|子|边).{0,8}(?:不盖|露出|不遮|盖住|遮住|肯定短|肯定长|刚刚好|超长|偏长|偏短|不长不短|正合适|够长|太长|太短)",s))


def _touches(light):
    # The subject is frequently omitted in a headline ("逆光也什么都看不见").
    # A neutral question can stand on its own; an answer must match the shot.
    if _VISUAL_CLAIM.search(light):return True
    if re.search(r"能否|是否|能不能|看不看得|看得见吗|看得到吗|可见吗",light) and not _NEGATIVE_VISIBILITY.search(light):
        return False
    return bool(_NEGATIVE_VISIBILITY.search(light) or _POSITIVE_VISIBILITY.search(light)
                or re.search(r"隐形|藏不住|一清二楚|一目了然|一览无余|看不出来|一点不显",light))


def _has_fact_detail(line,fact):
    clean=_words(line);f=_words(fact)
    if len(f)<3 or f in clean:return True
    # Catch slogans and off-topic rewrites without requiring verbatim ordinary narration.
    ignored={"今天","这里","现在","这家","我的","自己","我们","小店","店里","一位","一个","一次","这个","这次","我在","所以","这件","这款","可以","这样","接着","最后","后来","然后","我把","的是","就是"}
    return any(f[i:i+2] in clean and f[i:i+2] not in ignored for i in range(len(f)-1))


def _guest_quote(q):
    return (q.get("person")=="guest" and q.get("consent") and
            (q.get("source")=="demo" or q.get("source")=="guest" and bool(q.get("reference"))))


def check_copy(p,e,qs,lines,fields,extra=""):
    """Reapply source/answer checks to every authored or edited public surface."""
    if p.get("industry")!="apparel":return []
    status=assess(p,e,qs,extra)
    if status["action"]!="ready":return [status["advice"]]
    kind=status["kind"];topic=e["topic"]
    qs=scoped(p,e,qs,extra)
    faults=[]
    for i,(q,line) in enumerate(zip(qs,lines)):
        if not q.get("source") or (q.get("source")=="demo" and not p.get("demo")):
            faults.append(f"第{i+1}镜需要核实来源，示意内容不能当作真实凭据。")
        if topic in ("founder","history","routine","care","customer","record","tour") and not _has_fact_detail(line,q["fact"]):
            faults.append(f"第{i+1}镜没有保留可核对的具体细节。请沿用本镜的人物、物件或动作。")
    answer_gap=_story_answer(topic,_requested_text(e,extra),qs,lines)[1]
    if answer_gap:faults.append(answer_gap)
    if kind in ("sleeve","comfort","light"):
        protected=(0,1,2) if kind=="light" else (1,)
        for i in protected:
            if not (_same(lines[i],qs[i]["fact"]) or
                    any(_same(s,qs[i]["fact"]) for s in _sentences(lines[i]))):
                faults.append(f"第{i+1}镜需保留已核原句，不能改换本次的条件、动作终点或可见结果。")
        if kind=="light" and not _INNER.search(norm(lines[0])):
            faults.append("第一镜需要先交代本次用的内搭。")
    if kind in ("motive","traffic"):
        if not any(any(_same(s,q["fact"]) for s in _sentences(lines[i]))
                   and (_traffic_ok(q) if kind=="traffic" else _testimony(q) and brief_check.supported("motive",q))
                   for i,q in enumerate(qs)):
            faults.append("口播请保留当事人确认的开店原因原句。" if kind=="motive" else "请说清实际采用的客流记录办法。")
    entries=[(f"第{i+1}镜",line,[qs[i]]) for i,line in enumerate(lines)]
    entries.extend((label,fields.get(field,""),qs) for field,label in _FIELDS.items())
    for label,original,sources in entries:
        whole=norm(original)
        if not whole:continue
        if _PENDING.search(whole):
            faults.append(label+"中有待核事项，请先补证。")
        if re.search("每个人都|人人都|任何人都|都能穿|一定(?:合适|适合|合身)|保证不勒|肯定合身|包合身|绝不勒|任谁穿|穿着都舒服",whole):
            faults.append(label+"把本次上身结果扩展为普遍承诺，请删除。")
        if e.get("products") and re.search(r"不闷|不会闷|不挤|不后悔|随便穿|不挑身材|不挑人|包你满意|谁穿都|都适合|肯定舒服|肯定舒适|保证合适",whole):
            faults.append(label+"不能笼统承诺所有人的感受或穿着效果。")
        if kind!="light" and _LIGHT.search(whole):
            faults.append(label+"涉及逆光透度。"+_LIGHT_ONLY)
        if kind!="comfort" and _FEEL.search(whole):
            faults.append(label+"谈到主观感受。"+_HINTS["comfort"])
        for clause in _sentences(original):
            s=norm(clause)
            if kind=="light" and _STATED_INNER.search(s) and not _covered(clause,sources):
                faults.append(label+"写了本次内搭条件，请沿用同一组拍摄中已核准的内搭原句。")
            if kind=="light" and (_LIGHT.search(s) or _touches(s)):
                if _NO_GUARANTEE.search(s) or _VISUAL_CLAIM.search(s):
                    faults.append(label+"只能讲这次的内搭可见情况，不能承诺普遍透度。")
                elif _touches(s) and not _covered(clause,sources):
                    faults.append(label+"的光线、内搭或可见结果与已核原句不符。")
            if kind=="comfort" and _FEEL.search(s):
                checked=[q for q in sources if q.get("check",{}).get("quote")]
                if _NO_GUARANTEE.search(s) or not any(_same(clause,q["fact"]) or _same(clause,q["check"]["quote"]) for q in checked):
                    faults.append(label+"中的感受必须是本次试穿者亲口确认的原话。")
            if (kind not in ("sleeve","comfort") and re.search("袖口|袖子|袖边|衣袖",s)
                    and re.search("落到|滑到|退到|移到|露出|盖住|移过|上移太多|退得|小臂|前臂|手肘|袖口偏短|袖口太长",s)):
                faults.append(label+"需要连续记录袖口移动和实际终点，普通展示不能推断。")
            if _sleeve_location(s) or _unguarded_location(s):
                separate=kind=="comfort" and any(
                    q.get("check",{}).get("quote") and _same(clause,_position_fact(q)) for q in sources)
                if kind not in ("sleeve","comfort") or _NO_GUARANTEE.search(s) or not (_covered(clause,sources) or separate):
                    faults.append(label+"需要对应的抬手终点、尺码和手腕参照。请核准并沿用本次可见位置原句。")
            if _MOTIVE.search(s) or brief_check.has("motive",s):
                matched=[q for q in qs if _testimony(q) and brief_check.supported("motive",q)]
                if not matched or not any(_words(q["fact"]) in _words(line) for q,line in zip(qs,lines) if q in matched):
                    faults.append(label+"承诺讲开店原因。"+_OWNER)
                elif brief_check.has("motive",s) and not _covered(clause,[q for q in sources if q in matched]):
                    faults.append(label+"涉及开店动机，请保留当事人原话。")
            if (_EVERYDAY.search(s) or _PRIVATE_EVENT.search(s)) and not _covered(clause,[q for q in sources if _testimony(q)]):
                faults.append(label+"提到个人习惯、经历或身份，须由当事人核准并保留原句。")
            if topic in _SPECIFICS:
                for term,eligible,_ in _story_requirements(topic,s):
                    if not any(eligible(q) and term in norm(q["fact"]) for q in sources):
                        faults.append(label+"中的“"+term+"”未在本次资料中核准。请核对同一件事的依据。")
            if topic=="customer" and (_SPEECH.search(s) or _CONVERSION.search(s) or _VISIT_OUTCOME.search(s) or _NO_PURCHASE.search(s)):
                if _CONVERSION.search(_NO_PURCHASE.sub("",s)) or _VISIT_OUTCOME.search(_NO_PURCHASE.sub("",s)):
                    if not _covered(clause,[q for q in sources if _recorded(q)]):
                        faults.append(label+"不能把到店、留言或试穿当作购买或背书。")
                elif not _covered(clause,[q for q in sources if _guest_quote(q)]):
                    faults.append(label+"涉及来访者言论，请核对许可范围和本人原话。")
            if topic=="record":
                if _RESULT.search(s):faults.append(label+"不能根据调整陈列和先后顺序推断客流增减或因果。")
                if brief_check.has("traffic",s) and not _covered(clause,[q for q in sources if _traffic_ok(q)]):
                    faults.append(label+"缺少本次客流记录的日期、出处或方法。")
            if topic=="care" and _GENERAL_CARE.search(s):
                faults.append(label+"只能解释这件衣服的洗标，不能推广到其他衣物。")
            if topic=="routine" and re.search(r"昨天|上周|今天|前天|本周|刚才|昨晚|今天早上|打烊|收工|关门|关店",s):
                for term in re.findall(r"昨天|上周|今天|前天|本周|刚才|昨晚|打烊|收工|关门|关店",s):
                    if not any(term in norm(q["fact"]) for q in sources):
                        faults.append(label+"的时间或收工动作缺少同镜事实。")
    return list(dict.fromkeys(faults))



# Hard facts are not a style parameter. Give the model a bounded editorial
# choice, then independently enforce the three original slots and sentence
# boundaries even if the inference provider ignores the response schema.
_HEADLINES = {
    "sleeve":("抬手后，袖口停在哪儿？","用手腕看这次袖口的位置"),
    "comfort":("当事人这次的原话","穿起来怎样？听本人说"),
    "light":("用同一件内搭对照两种光线","顺光和逆光，这次只看内搭"),
    "motive":("开店的原因，我自己说","我开这家店的缘由"),
    "traffic":("我用什么办法记录客流","这家店怎样记进店人数"),
}
_OPENINGS = {
    "sleeve":("这次把手腕当参照。","试穿时留意袖口。"),
    "comfort":("先看这件衣服。","这次只说本人感受。"),
    "light":("先看本次内搭。","这次只换光线。"),
    "motive":("开店的原因，我自己讲。","先说一件自己的事。"),
    "traffic":("进店人数怎么记？","先看我怎么记。"),
}


def editing_choices(p,e,qs,extra):
    kind=intent(p,e,extra)["kind"]
    if kind not in _HEADLINES:return None
    def punctuate(s):
        text=s.strip()
        return text if text.endswith(tuple("。！？!?…")) else text+"。"
    facts=[punctuate(q["fact"]) for q in qs]
    if kind=="light":
        for i in (1,2):
            if not re.search("这次|本次|这一回|这组",facts[i]):
                facts[i]="这次，"+facts[i]
    starts=[s+facts[0] for s in (_LEADS[kind],*_OPENINGS[kind]) if len(s+facts[0])<=64]
    # The audience description does not establish a wearer's gender.
    titles=[_TITLES[kind],*_HEADLINES[kind]]
    return titles,[list(dict.fromkeys([*starts,facts[0]])),[facts[1]],[facts[2]]]

