"""Bounded statement checks for Chinese apparel copy.

Only records selected for each line may support its claims.  An “已核” row
means a statement matched that record, not that a person inspected the final
picture, audio or the garment.  The separate handoff audit covers these.
"""
from __future__ import annotations
from datetime import date
from decimal import Decimal
import re

from . import claims

_FIELDS = {"title": "发布标题", "caption": "简介", "tags": "话题", "keywords": "搜索词", "cover": "封面"}
_GROUPS = {
    "shirt": "衬衫 衬衣", "tee": "t恤 t-shirt 体恤", "sweater": "毛衣 针织衫 羊绒衫 羊毛衫 针织",
    "sweat": "卫衣 帽衫", "tank": "背心 吊带", "jacket": "西装 西服 西装外套",
    "coat": "夹克 茄克 风衣 大衣 外套 外衣 马甲", "down": "羽绒服 羽绒衣",
    "pants": "长裤 牛仔裤 阔腿裤 休闲裤 西裤 裤装 裤子 直筒裤 运动裤 工装裤",
    "tights": "打底裤", "shorts": "短裤 热裤", "dress": "连衣裙 裙子 裙装 衬衫裙",
    "skirt": "半身裙 半裙 短裙", "scarf": "围巾 丝巾", "belt": "腰带 皮带",
    "socks": "袜子 袜套 长袜 短袜", "shoe": "鞋子 鞋款 靴子 运动鞋 短靴 跑鞋 凉鞋 皮鞋", "hat": "帽子 鸭舌帽", "bag": "包包 手袋 挎包 背包 手提包",
}
_TOP = {"shirt","tee","sweater","sweat","tank","jacket","coat","down"}
_GENERIC = {"上衣": _TOP, "上装": _TOP, "下装": {"pants","shorts","tights","skirt"},
            "裙": {"dress","skirt"}, "裤": {"pants","shorts","tights"}, "外套": {"jacket","coat","down"}}
_GROUP = {word:k for k, group in _GROUPS.items() for word in group.split()}
_GARMENT = re.compile("|".join(sorted(_GROUP, key=len, reverse=True)))
_COLOR = re.compile(
    r"雾霾蓝|雾蓝|湖蓝|宝蓝|天蓝|海军蓝|藏蓝|藏青|牛仔蓝|灰蓝|蓝灰|水蓝|孔雀蓝|冰蓝|"
    r"米白|奶白|奶油白|象牙白|暖白|冷白|珍珠白|雪白|乳白|灰白|"
    r"卡其|驼色|酒红|玫红|砖红|正红|粉红|草绿|墨绿|军绿|橄榄绿|豆绿|薄荷绿|"
    r"焦糖|咖啡色|杏色|香槟色|藕粉|淡紫|黑白|(?:深|浅|淡|亮|暗|正|纯)?[红橙黄绿青蓝紫黑白灰米粉棕褐咖]")
_BODY = re.compile(r"(?P<prefix>写给|面向|讲给|拍给|分享给|给|针对)"
                   r"(?:身高|个子)?[1-2]\d{2}(?:厘米|公分|cm)"
                   r"(?=(?:左右)?(?:的|、|,|且|并)?(?:关注|关心|想看|想知道|想了解|在意|的人|人群|朋友|女生|男生|姐妹|读者|观众|顾客|你|大家|小个子))")
_FIT = re.compile(r"(?:一定|肯定|保证|刚好|正好|绝对|都|就|准|完全|特别|非常)(?:能穿|可穿|适合|合适|合身|合体|显瘦|好看|能驾驭|不会勒)"
                  r"|(?:身高|体重|cm|厘米|斤|kg).{0,10}(?:能穿|建议穿|建议选|推荐穿|推荐选|合身|适合|选.{0,3}码|穿.{0,3}码)"
                  r"|(?:适合|建议|推荐).{0,8}\d{2,3}(?:厘米|cm|斤|kg)")
_PRICE = re.compile(
    r"(?P<prefix>[¥￥]|rmb|cny|(?:仅售|售价?|只卖|卖价?|收你|收您|到手价?|到店价?|门店价|网店价|店里价|会员价?|券后价?|活动价|特惠价|促销价|折后价|实付|现价|特价|价格|只要|只需要?|仅需要?|只用|才卖|只售|统统|定价|原价|单价|优惠价|标价|零售价|报价)(?:低至|是|为|[:约])?[¥￥]?)?"
    r"(?<![\d.])(?P<n>"+claims.NUM+r")(?P<unit>元|块钱|块|rmb)?")
_WRITTEN = r"[零〇一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟]"
_SPOKEN_PRICE = re.compile(
    r"(?:(?:售(?:价)?|单价|卖(?:价)?|收你|只要|只需|到手|价格|报价|定价)(?:是|为|[:约])?"+_WRITTEN+r"{2,}"
    r"|"+_WRITTEN+r"{2,}(?:元|圆|块钱?|大洋)(?!布|面料|衣料|儿)"
    r"|"+_WRITTEN+r"+(?:百|佰|千|仟|万)"+_WRITTEN+r"*(?=$|元|块|一件|一条|带走|拿走))")
_RANGE = re.compile(r"(?:约|大概|大约|差不多|低至|不到|不超|起价|至少)[¥￥]?\d"
                    r"|\d(?:元|块钱?|rmb)?(?:起(?:步|售|价)?|以上|以下|上下|左右|多元|多块|不等|[~\-—至到][¥￥]?\d)")
_NEG_PRICE = re.compile(r"(?:不(?:是|再|会|为|要)?|并非|没有|未)(?:按|卖|售|收你|售卖|出)?(?:价格|售价|单价|这个价|价)?[:¥￥]?$")
_SCOPE = {
    "券后": re.compile(r"券后|领券|优惠券|用券|抵扣券|扣券|券抵"),
    "会员": re.compile(r"会员|vip"),
    "门店": re.compile(r"(?:门店|到店|店里|店内)(?:价|售价|单价|卖|只卖|只要|只需|仅需|价格|专享|限定|\d)|线下"),
    "电商": re.compile(r"电商|线上|网店|直播间|网购|网上|平台价|网售"),
}
_CHANNEL = {"门店": "store", "电商": "shop"}
# A condition named in a denial must not count as an affirmative match.
# Keep the negative scoped to the condition, e.g. not to “不含配件”.
_NO_CONDITION = r"(?:不(?:用|需要?|必|要|是|限|办|开|领|论|管)?|无(?:须|需|论)?|非|免|没(?:有)?)"
_MEMBER = r"(?:会员(?:卡|资格)?|vip)"
_NEGATED_SCOPE = {
    "会员": re.compile(_NO_CONDITION + r"(?:是否|是不是|先|再|是|成为|加入|开通|办(?:理)?|开|注册|有|限|购买|付费|新老|本店){0,5}" + _MEMBER
                     + r"|(?:所有人|人人|任何人|普通顾客|普通用户)(?:都|也|均)?(?:同价|可享|能享|享受|能买|可买)"),
    "券后": re.compile(_NO_CONDITION + r"(?:先|再|要|有|领(?:取)?|使用|用|抵扣|抢|凑|拿|叠加){0,4}(?:优惠|抵扣|店铺|折扣)?券"),
    "门店": re.compile(r"(?:并非|不是|不限|非)(?:门店|到店|线下|店内)(?:价|专享|限定)?"),
    "电商": re.compile(r"(?:并非|不是|不限|非)(?:网店|线上|电商|直播间|平台)(?:价|专享|限定)?"),
}
_INELIGIBLE = re.compile(r"^(?:的|顾客|用户|者|人|则|就|也|均|将|都){0,4}(?:不(?:可|能|得|享|适用|参与)|无法|无权|没有资格)")
_MULTIPLE = re.compile(
    r"(?<![第a-z0-9])(?:[2-9]|[1-9]\d+|[两二三四五六七八九十百千][零〇一二三四五六七八九十百千]*|一[十百千][零〇一二三四五六七八九十百千]*)"
    r"(?:件|套|条|份|双|组|包|款)")
_BUNDLE = re.compile(r"合起来|加起来|一起(?:卖|买|拿|带走|只要|才|收|$)|合计|总价|总共|一共|打包价?|买到|拿下|拿走|带走|包揽|换到|买齐")
_OTHER_PRICE = re.compile(r"限时|团购|秒杀|折后|打折|低至|到手|最低价|特惠|促销|优惠价|原价|活动价|批发价|拍下价")
_NUMBER = "一二三四五六七八九十"
_REF = re.compile(r"(?:第(?P<ordinal>[1-9]\d?|[一二三四五六七八九十])(?:个|条|段)?|首(?:个|条|段)?|(?P<last>最后一?|末|尾)(?:个|条|段)?)(?P<unit>句|镜(?:头)?|秒)"
                  r"|(?P<start>开场|一开场|开头|开篇|起头|上来|一开始|头一句|先(?=报|说价|讲价|标价|读价|说售价))")
_QUOTE = re.compile(r"报价|报(?:了|过|出|的是|的|完|出过)?.{0,12}(?:钱|价)|价格|价钱|多少钱|价位|售价|明码标价|提到.{0,8}价|价码")
_SPOKEN = re.compile(r"口播|口头|念|朗读|读出|说(?!明)|讲|配音|旁白|听(?:得?[到见清]|一听|听|第|首|最后|我|了|这|报价)|语音|声音|喊|男声|女声")
_PLACE = re.compile(r"(?:没(?:有)?|不|未)?(?:写|出现|放|标|藏|提|读|说|讲|报|听|请看|请听|请见)?(?:在|到|见|看|听)$")
_STANDALONE_REF = re.compile(r"(?:的|在|里|中|字幕|口播|原声|就|已经|报了|写了|呢|看|听|提到)*$")
_UNCLEAR = re.compile(r"待核(?:实|准|验|对)?|未核(?:实|准|验|对)?|未确认|待确认|估价|尚不确定|待补充|待定")
_SKU = re.compile(r"(?<![a-z0-9])(?:[a-z]{1,8}[-_]?\d{2,10}[a-z]?)(?![a-z0-9])")
_NEG = re.compile(r"(?:并非|不是|不选|不为|不穿|非|并不是|不是选|不是用|没有选|不是说|不卖)(?:那件|那款|这件|这个|这个颜色|一件|一条|的)?$")
_CLOCK = re.compile(r"第(?:\d+|[一二三四五六七八九十])(?:个|段|条)?(?:镜头|镜|秒|句)")
_SIZES = re.compile(r"(?<![a-z0-9])(?:xxxs|xxs|xs|s|m|l|x{1,5}l|[2-6]xl)(?=码|号|的?(?:肩宽|胸围|衣长|腰围|臀围|袖长|裙长|裤长))")


def _norm(value):
    return claims.norm(re.sub(r"[\u200b-\u200f\u2060\ufeff\s]", "", str(value or "")))


def _audience(text):
    if _FIT.search(text):
        return text
    return _BODY.sub(lambda m: m["prefix"] + "这类身高", text)


def _money(text, allow_number=False):
    for m in _PRICE.finditer(text):
        if not m["unit"] and not m["prefix"]:
            after = text[m.end():]
            if not ((allow_number and m.group() == text)
                    or (not after and re.search(r"(?:件|条|套|款|卖|售|价|衫|裤|衣|装|围巾|裙|背心|外套|夹克|上衣|裙子|裤子|腰带|衬衣|t恤|下装|袜子)[:=]?$", text[:m.start()]))
                    or claims.IMPLICIT_MONEY.match(after)
                    or re.match(r"(?:一件|一条|一套|一双)$", after)):
                continue
        yield m


def _basic(color):
    return color.removesuffix("色")


def _compatible(color, reference):
    color, reference = _basic(color), _basic(_norm(reference))
    if not reference:
        return False
    # A broad "蓝" can describe "浅蓝", never the reverse.
    return color == reference or (len(color) == 1 and color == reference[-1])


def _label(item):
    if not item:
        return ""
    name = item.get("name", "")
    color = item.get("color", "")
    return ("" if not color or name.startswith(_basic(color)) else color) + name


def _record(item):
    return " ".join(x for x in (_label(item), item.get("sku", ""), item.get("price", "")) if x)


class _Scope:
    """Resolve only explicit names, aliases and codes in the selected list."""
    def __init__(self, products):
        self.items = products
        self.names = [_norm(g.get("name")) for g in products]
        self.groups = [{_GROUP[m[0]] for m in _GARMENT.finditer(name)} for name in self.names]
        self.skus = [_norm(g.get("sku")) for g in products]
        self.colors = [_norm(g.get("color")) for g in products]
        self.labels = "、".join(_record(g) for g in products) or "没有选商品"
        names = set(_GROUP) | set(_GENERIC) | set(self.names) | {s for s in self.skus if len(s)>1}
        names.discard("")
        self.pattern = re.compile("|".join(re.escape(n) for n in sorted(names, key=lambda x: (-len(x), x))))

    def mentions(self, clause):
        result = []
        for m in self.pattern.finditer(clause):
            name = m[0]
            if name == "裤" and clause[m.end():].startswith(("腰","脚","线","长","腿","口","缝","边")):
                continue
            if name in self.skus and re.search(r"[a-z0-9]", name):
                if re.search("[a-z0-9]$", clause[:m.start()]) or re.match("[a-z0-9]", clause[m.end():]):
                    continue
            ids = {i for i, key in enumerate(self.skus) if name == key}
            if not ids:
                ids = {i for i, key in enumerate(self.names) if name == key}
            if not ids:
                types = _GENERIC.get(name, {_GROUP.get(name)})
                ids = {i for i, classes in enumerate(self.groups) if classes & types}
            result.append((m, ids))
        return result

    def subject(self, refs, clause):
        if not refs:
            return self.items[0] if len(self.items) == 1 else None
        ids = set.intersection(*(ids for m, ids in refs))
        if len(ids) > 1:
            colors = [color for color, *_ in self.colors_in(clause, refs)]
            if len(colors) == 1:
                ids = {i for i in ids if _compatible(colors[0], self.colors[i])}
        return self.items[next(iter(ids))] if len(ids) == 1 else None

    def colors_in(self, clause, refs):
        for m in _COLOR.finditer(clause):
            color = m.group()
            after = clause[m.end():]
            left = [r for r in refs if r[0].end() <= m.start()]
            right = [r for r in refs if r[0].start() >= m.end()]
            alias = next((r for r in refs if r[0].start()==m.start() and r[0].group().startswith(color)), None)
            following = right[0] if right and re.fullmatch(
                r"色?(?:的|款|这件|那件|这条|一件|一条|一款|短袖|长袖|直筒|高腰|低腰|修身|宽松|纯棉|真丝|羊毛|羊绒|翻领|牛仔){0,4}",
                clause[m.end():right[0][0].start()]) else None
            preceding = left[-1] if left and re.fullmatch(
                r"(?:的|选|用|挑|配|选用|挑选|选了|选的是|搭|挑了|穿|选择|采用|使用|颜色|这个|色号|主色|主色调|是|为|这次|就是|只有|偏|偏向|略偏|换成|这件|这条|那件|那条|不是|并非|不选|不为|不穿|非|不卖|[:=]){0,5}",
                clause[left[-1][0].end():m.start()]) else None
            standalone = (after.startswith("色") or color.endswith("色") or
                          (m.end()==len(clause) and len(color)>1))
            if not (alias or following or preceding or standalone):
                continue
            if re.match("色?的?(?:纽扣|扣子|背景|帽子|书包|腰带|内搭|背心|手袋|腕带|包边|印花|花纹|拼接|格纹|标牌|墙|灯光|花朵|沙发|缝线|吊牌|门|线条)", after) and not (alias or preceding):
                continue
            if color in ("米", "白") and re.search(r"(?:厘|毫|明|留|空|黑|告)$", clause[:m.start()]):
                continue
            target = alias or following or preceding or (left[-1] if left else None)
            yield color, target, bool(_NEG.search(clause[:m.start()]))

def _denials(text):
    """'非会员也能买' removes a condition. '非会员不能享受' preserves it."""
    for key, pattern in _NEGATED_SCOPE.items():
        if any(not _INELIGIBLE.search(text[m.end():]) for m in pattern.finditer(text)):
            yield key


def _sale_context(text):
    return bool(_OTHER_PRICE.search(text) or any(test.search(text) for test in _SCOPE.values())
                or any(_denials(text)) or (_MULTIPLE.search(text) and _BUNDLE.search(text)))


def _price_error(item, amount, clause, channel, negative, plan_date=None):
    if not item:
        return "待核", "请明确是哪一款的单价，不要把配件、整套或未选款的金额写给已选商品。"
    if re.search(r"卖(?:出|了)|卖出过|售出|已售|营收|净赚|利润|支付了|赚了|花了|成本|成交了|收了|进货价|拿货价", clause):
        return "待核", "商品单价不能证明销售记录、成本或实付金额。"
    amount = Decimal(amount)
    price = _norm(item.get("price"))
    offers = list(_money(price, allow_number=True))
    if not offers or _UNCLEAR.search(price):
        return "未知", "档案还没有核准的数字售价，请补记录或删掉报价。"
    if len(offers) != 1 or _RANGE.search(price) or re.search(r"[-~至到]\d|起价|/件起", price):
        return "待核", "本次需要一个确定的单件报价。请分开原价、区间价和条件价。"
    if _MULTIPLE.search(price) or _MULTIPLE.search(clause):
        return "待核", "商品档案只核准单件价格，不能推断多件打包价。请明示单件报价或另核组合价。"
    if _RANGE.search(clause):
        return "待核", "已核单价不能证明起售价、范围价或约数，请只写确定的报价。"
    for key, side in (("valid_from", -1), ("valid_until", 1)):
        if item.get(key):
            try:
                day = date.fromisoformat(str(item[key]))
                planned = date.fromisoformat(str(plan_date)) if plan_date else date.today()
            except ValueError:
                return "待核", "商品报价的有效日期有误，请重新核对。"
            if any((d - day).days * side > 0 for d in (date.today(), planned)):
                return "冲突", "当前或计划日不在报价有效期内，请先更新价格资料。"
    if (item.get("price_channel") or "both") not in ("both", channel):
        return "冲突", "卖价对应的渠道与本条不同，请切换渠道或重新绑定价格。"
    required = {k for k, v in _SCOPE.items() if v.search(price)}
    scope = item.get("price_scope") or "单件"
    if scope not in ("单件", *_SCOPE):
        return "待核", "请先核准单件、券后、会员、门店或电商的价格条件。"
    if scope != "单件":
        required.add(scope)
    removed = required.intersection(_denials(clause))
    if removed:
        return "冲突", "这句话否定了已核的报价条件“"+"、".join(sorted(removed))+"”，请恢复条件或删去报价。"
    for cond in required:
        if cond in _CHANNEL and _CHANNEL[cond] != channel:
            return "冲突", "报价只在"+cond+"有效，请勿跨渠道引用。"
    stated = {k for k, v in _SCOPE.items() if v.search(clause)}
    if not required.issubset(stated):
        return "冲突", "报价请带上已核条件“"+"、".join(sorted(required-stated))+"”。"
    for cond in stated - required:
        if cond not in _CHANNEL or _CHANNEL[cond] != channel:
            return "冲突", "这笔单价没有对应的“"+cond+"”依据。"
    if any(m[0] not in price for m in _OTHER_PRICE.finditer(clause)):
        return "冲突", "不能把普通报价写成活动价、原价或到手价。"
    if negative:
        if amount == Decimal(offers[0]["n"]):
            return "冲突", "否定了档案中已核准的售价。"
        return "待核", "请只写已核准的正面报价，比较价需另核。"
    if amount != Decimal(offers[0]["n"]):
        return "冲突", "报价与这件商品的价格记录不同，请改正金额。"
    if re.search(r"整套|套装|全套|一套(?:共|价|卖|只要)|一共|合计|总共|总价|合起来|加起来|打包价|含配件|包(?:括|含).{0,4}(?:裤|裙|鞋|衣|衫)|(?:买|赠|送)[一二两\d]", clause):
        return "待核", "单件售价不能当成组合总价或赠品承诺。"
    return "已核", ""


def _segments(text):
    """Retain the possible subject of a comma-separated clause."""
    previous = ""
    for piece in re.split(r"([。!?;；！？#、,，\n])", text):
        if piece in ("。", "!", "?", ";", "；", "！", "？", "#", "、", "\n"):
            previous = ""
        elif piece and piece not in (",", "，"):
            yield piece, previous
            previous = piece


def _medium_error(text, options):
    """A script, an audio track and on-screen captions are distinct evidence."""
    voice = (options or {}).get("voice")
    style = (options or {}).get("style")
    if "原声" in text or (re.search(r"字幕|写在|屏幕上|打在画面", text) and style in (None, "none")):
        return "待核", "原声或屏幕字幕缺少对应证据，请改为不依赖声轨或字幕的说明。"
    if _SPOKEN.search(text) and voice in (None, "none", "original"):
        return "待核", "当前没有对应的合成旁白，请勿把稿件或字幕当作口头报价。"
    if voice in ("none", "original") and style == "none":
        return "待核", "成片没有合成旁白和画面字幕，不能用外置字幕证明此处报价。"
    return "已核", ""


def _ref_error(text, marker, lines, products_by_line, options):
    """Check the current lines. The prior version and review checkbox cannot substitute."""
    ordinal = marker["ordinal"] or "1"
    n = int(ordinal)-1 if ordinal.isdigit() else _NUMBER.index(ordinal)
    kind = marker["unit"] or "镜"
    if kind == "秒":
        return "待核", "无法从整镜文稿确定这一秒的金额，请删除秒点说法或改成实际报价。"
    if kind == "句":
        units = [(i, s) for i, line in enumerate(lines)
                 for s in re.split(r"[。!！?？;；\n]", line) if s.strip()]
    else:
        units = list(enumerate(lines))
    if marker["last"]:
        n = len(units)-1
    if n < 0 or n >= len(units):
        return "冲突", "此处指向的句子或镜头在当前版本不存在。"
    i, unit = units[n]
    actual = _norm(unit)
    positive = [m for m in _money(actual) if not _NEG.search(actual[:m.start()])]
    denied = bool(re.search(r"(?:没(?:有)?|未|不)(?:再|曾|会)?(?:报|写|说|读|提|讲|显示|标|出现|放|在|含)", text))
    if denied != (not positive):
        return "冲突", "请核对当前第 "+str(i+1)+" 镜。所引用位置"+("仍有报价" if positive else "没有明确报价")+"，可删掉位置说明，只保留真实售价。"
    if any(Decimal(m["n"]) not in {Decimal(p["n"]) for p in positive} for m in _money(text)):
        return "冲突", "引用的价格与当前稿该位置的报价不一致。"
    applicable = _Scope(products_by_line[i])
    named = applicable.mentions(text)
    if named and (not applicable.subject(named, text) or
                  applicable.subject(named, text) != applicable.subject(applicable.mentions(actual), actual)):
        return "冲突", "那一处报的不是这件商品的价格，请核对款色与镜号。"
    return _medium_error(text, options)


def _reference_clauses(text):
    for sentence in re.split(r"[。！？!?；;#\n]", text):
        clauses = re.split(r"[,，]", sentence)
        for index, piece in enumerate(clauses):
            # Only bridge a comma when the reference lacks its own predicate.
            # “第二句，报价219元” links the two clauses. “第二句看领口，
            # 衬衫售价219元” leaves them independent.
            refs = list(_REF.finditer(piece))
            if refs and _STANDALONE_REF.fullmatch(piece[refs[-1].end():]):
                if index and _QUOTE.search(clauses[index-1]) and not list(_money(clauses[index-1])) and not _REF.search(clauses[index-1]):
                    piece = clauses[index-1] + piece
                if index+1 < len(clauses) and not _REF.search(clauses[index+1]):
                    piece += clauses[index+1]
            yield piece


def _references(text, lines, parts, options):
    for sentence in _reference_clauses(text):
        markers = list(_REF.finditer(sentence))
        if not markers and (_QUOTE.search(sentence) or list(_money(sentence))) and re.search(
                r"听(?:得?[到见清]|一听|听)|原声|口播|配音|旁白|字幕|语音", sentence):
            status, reason = _medium_error(sentence, options)
            if reason:
                yield "报价形式", status, reason
        for i, marker in enumerate(markers):
            # Both “第二句有价格” and “价格写在第二句” assert a location.
            # Keep a plain amount in another clause independent of this claim.
            next_pos = markers[i+1].start() if i+1 < len(markers) else len(sentence)
            before = sentence[markers[i-1].end() if i else 0:marker.start()]
            fragment = sentence[marker.start():next_pos]
            if next_pos < len(sentence):
                fragment = _PLACE.sub("",fragment)
            if i == 0 or _PLACE.search(before):
                fragment = before + fragment
            if not (_QUOTE.search(fragment) or list(_money(fragment))):
                continue
            status, reason = _ref_error(fragment, marker, lines, parts, options)
            yield marker[0], status, reason


def _label_error(item, key, phrase):
    if not item:
        return "待核", "请明确哪一款、哪个尺码的资料能支持这句话。"
    available = {k for field in ("facts", "sizes", "price")
                 for k, _ in claims.items(item.get(field, "") or "", field == "price")}
    if key not in available:
        return "未知", "这件商品没有“"+phrase+"”的依据，请补充事实或删去这段。"
    for field in ("facts", "price", "sizes"):
        source = _norm(item.get(field, ""))
        if phrase in source and _UNCLEAR.search(source):
            return "待核", "依据中有待核内容，不能把“"+phrase+"”写成确定结论。"
    return "已核", ""


def _check(scope, field, index, raw, channel, *, colors_only=False, plan_date=None):
    location = "第 "+str(index+1)+" 镜" if index is not None else _FIELDS.get(field, field)
    text = _norm(raw)
    reviewed = _audience(text)

    def event(item, kind, value, status, reason="", negative=False, condition="", source="商品档案"):
        return dict(location=location, field=field, index=index, text=raw,
                    subject=_label(item), product_id=(item or {}).get("id", ""),
                    sku=(item or {}).get("sku", ""), version=(item or {}).get("version"),
                    attribute=kind, value=value, negative=bool(negative), condition=condition,
                    source=source, status=status,
                    reason=(location+"「"+value+"」"+reason+" 本处已选 "+scope.labels if reason else ""))

    if not colors_only:
        if _FIT.search(text):
            yield event(None, "适穿承诺", "身材与尺码", "待核", "受众身高不等于实际合身，改为本次试穿所见或建议核对实测尺寸。")
        if reviewed != text:
            yield event(None, "受众", "身高", "已核", source="受众称呼，非试穿者数据")
        for m in _SKU.finditer(text):
            if m[0] in scope.skus:
                item = scope.items[scope.skus.index(m[0])]
                yield event(item, "款号", m[0], "已核")
            elif scope.items or re.search(r"款号|货号|sku", text):
                yield event(None, "款号", m[0], "冲突", "款号未被选中，请核对该款资料。")

    carry = []
    last_size = ""
    last_item = None
    reviewed = re.sub(r"(?i)([a-z0-9]{1,5}(?:码|号))[,、](?=肩宽|衣长|裤长|裙长|胸围|腰围|袖长|臀围)", r"\1", reviewed)
    pieces = list(_segments(reviewed))
    for position, (piece, previous) in enumerate(pieces):
        refs = scope.mentions(piece)
        if not previous:
            carry = []
        if scope.items:
            companion = bool(re.search(r"内搭|打底|带上|常穿|穿惯|自备|用自己|不含|不包括|不包含|不算|不带|不赠", piece))
            if not colors_only and not companion:
                names = [m[0] for m, ids in refs if not ids and m[0] not in ("上衣","上装","下装","裙","裤")]
                for other in dict.fromkeys(names):
                    yield event(None, "商品归属", other, "冲突", "没有选这件商品，请按本镜款色改写或另选商品。")
            if not colors_only and not companion and re.search(r"^(?:这(?:笔|个)?(?:价格|价钱|价))?(?:包(?:含|括)|含|附送|送|赠送?|带)(?:一|两|1|2)?(?:件|条|个|双)?",piece):
                if refs and list(_money(previous)):
                    yield event(None,"价格范围",piece,"待核","已核单价不能证明还包含其他商品，请确认报价范围。")
            codes = [ref for ref in refs if ref[0].group() in scope.skus]
            if len(codes)==1 and any(not ids & codes[0][1] for _,ids in refs):
                yield event(None, "款号", piece, "冲突", "款号和商品名称不一致，请分别核对。")
            for color, target, negative in scope.colors_in(piece, refs):
                if target and not target[1] and companion:
                    continue
                if target:
                    item = scope.subject([target]+(codes if len(codes)==1 else []), piece)
                else:
                    item = scope.subject(refs or scope.mentions(previous), piece)
                if item is None:
                    yield event(None, "颜色", color, "待核", "请把颜色写在对应已选商品旁边。", negative)
                    continue
                value = item.get("color", "")
                if not value:
                    code = _COLOR.search(_norm(item.get("name")))
                    if not code:
                        continue
                    value = code[0]
                if _compatible(color, value) == negative:
                    yield event(item, "颜色", color, "冲突", "与"+_label(item)+"的颜色记录不符，请按款色改写。", negative)
                else:
                    yield event(item, "颜色", color, "已核", negative=negative)
        if colors_only:
            continue
        if refs:
            carry = refs
        item = scope.subject(carry, piece if refs else previous)
        # Do not propagate one product's amount or a prior comma qualifier to
        # a different product. A standalone leading condition may precede a name.
        leading = (previous and not list(_money(previous)) and not scope.mentions(previous)
                   and _sale_context(previous)
                   and not (position > 1 and pieces[position-1][1] and list(_money(pieces[position-2][0]))))
        context = previous+","+piece if previous and (not refs or leading) else piece
        # A condition after a comma still qualifies this quote, unless it
        # obviously starts a new sale. Do not borrow it across sentence ends.
        if position + 1 < len(pieces):
            after, preceding = pieces[position + 1]
            if preceding and not list(_money(after)) and not scope.mentions(after) and _sale_context(after):
                context += ","+after
        # A separate sentence cannot prove that an earlier offer is valid.
        # It can contradict that offer, e.g. “会员价219元。非会员也同价。”
        if item and not list(_money(piece)) and not previous and position and re.search(
                r"也(?:能|可以|可)?(?:享|买|拿|拍)|同价|这个价|一样的价|均可享|无需|不用|不需要", piece):
            prior = pieces[position-1][0]
            if list(_money(prior)) and scope.subject(scope.mentions(prior), prior) == item:
                conditions = {item.get("price_scope")} | {k for k,v in _SCOPE.items() if v.search(_norm(item.get("price")))}
                if conditions.intersection(_denials(piece)):
                    yield event(item, "报价条件", piece, "冲突", "这句否定了前一句报价需要的条件。")
        for numeric in _SPOKEN_PRICE.finditer(piece):
            yield event(item, "价格", numeric[0], "待核", "请把口语金额改成档案中可核对的数字和元。")
        if _UNCLEAR.search(piece) and (_QUOTE.search(piece) or list(_money(piece))):
            yield event(item, "价格", piece, "待核", "营业报价不能用待核描述占位。")
        for m in _money(piece):
            prefix = piece[:m.start()]
            neg = bool(_NEG.search(prefix) or _NEG_PRICE.search(piece[:m.start("n")]))
            status, why = _price_error(item, m["n"], context, channel, neg, plan_date)
            condition = (item or {}).get("price_scope") or "单件"
            yield event(item, "价格", m[0], status, why, neg, condition)
        sizes = (item or {}).get("sizes", "")
        for tag in _SIZES.findall(piece):
            if not re.search(r"(?<![a-z])"+re.escape(tag)+r"(?![a-z])", _norm(sizes)):
                yield event(item, "尺码", tag.upper()+"码", "未知", "这件商品没有这个尺码的实测资料。")
        # A size can apply to multiple dimensions in the *same* sentence,
        # never to a different product or a later sentence.
        if not previous or item is not last_item:
            last_size = ""
        tags = list(claims.SIZE_TAG.finditer(claims.normalized_claim(piece)))
        provenance = (last_size + "码，" if last_size and not tags else "") + piece
        if tags:
            last_size = tags[-1]["size"] or tags[-1]["number"]
        last_item = item
        for msg in claims.size_check(item or {}, provenance):
            yield event(item, "规格", piece, "冲突", msg)
        for key, phrase in claims.items(piece):
            if key[1] == "元":
                continue
            if key[1] == "offer" and re.fullmatch(r"(?:[1一](?:件|条|份|双)"+claims.NUM+r"(?:元|块钱?)|"+claims.NUM+r"(?:元|块钱?)/?[一1](?:件|条|份|双))",phrase):
                # The amount itself has already been checked above.
                continue
            status, why = _label_error(item, key, phrase)
            kind = {"tag": "商品描述", "offer": "促销或数量"}.get(key[1], "规格")
            yield event(item, kind, phrase, status, why, key[2])


def audit(products, lines, fields, channel, options=None, line_products=None, *, plan_date=None):
    """Return structured, displayable rows. Input products must be server-owned.

    line_products contains the allowed product records for each shot. Product
    evidence is narrower in a single-item shot than in the title of a pair.
    The caller keeps its usual revision locks and selected proof ids.
    """
    parts = line_products if line_products is not None else [products] * len(lines)
    if len(lines) != len(parts):
        raise ValueError("每一镜应有独立的商品范围")
    docs = [("lines", i, t, parts[i]) for i, t in enumerate(lines)]
    docs.extend((key, None, value, products) for key, value in fields.items() if key in _FIELDS)
    rows = []
    for field, index, raw, allowed in docs:
        scope = _Scope(allowed)
        rows.extend(_check(scope, field, index, raw, channel, plan_date=plan_date))
        for ref, status, message in _references(_norm(raw), lines, parts, options):
            location = "第 "+str(index+1)+" 镜" if index is not None else _FIELDS.get(field, field)
            rows.append(dict(location=location, field=field, index=index, text=raw, subject="本版稿件",
                             product_id="", sku="", version=None, attribute="报价位置",
                             value=ref, negative=False, condition="", source="本版逐镜原文，交接前仍需核对终片",
                             status=status, reason=location+"「"+ref+"」"+message if message else ""))
    return rows


def problems(rows):
    return list(dict.fromkeys(r["reason"] for r in rows if r["status"] != "已核"))


def color_errors(products, text):
    if not products:
        return []
    return problems(_check(_Scope(products), "核准片段", None, text, "", colors_only=True))


def other_numbers(text, products):
    """Leave general time/quantity/identity guards in place.

    Remove exact spans that have already passed through a more specific
    validator, not every occurrence of a number found in the catalog.
    """
    s = _audience(_norm(text))
    s = _CLOCK.sub("", s)
    for match in reversed(list(_money(s))):
        s = s[:match.start()]+"、"+s[match.end():]
    s = claims.MEASURE.sub(lambda m: "、" if m["unit"] else m.group(), s)
    for item in products:
        sku = _norm(item.get("sku"))
        if sku and re.search(r"[a-z]", sku):
            s = re.sub(r"(?<![a-z0-9])"+re.escape(sku)+r"(?![a-z0-9])", "", s)
    return s


# The old editor has no light-pair or wearer-testimony fields. It may show
# the material, ask an open question or suggest checking it. It may not
# assert either outcome from the product name, photo or copy alone.
_LEGACY_LIGHT = re.compile(
    r"透(?:光(?:性)?[好差强弱]|出|白|黑|底|肉|内|肤|明|衣|得|了)|漏光|走光|"
    r"(?:不|能|会|有点|挺|完全|绝对|非常|真|太|很|也|防|光下|薄|微|半|略|较|显|清楚|偏)透(?!气|汗)|"
    r"(?:看不?[清见到出]|看得[清见到出]|能看|可见|露出|不露|漏出|辨[认出]|能辨|显出|能见|不显|清楚).{0,10}"
    r"(?:内搭|背心|内衣|打底|内层|里衣|里面穿|里面的衣|胸罩)|"
    r"(?:内搭|背心|内衣|打底|内层|里衣|里面穿|里面的衣|胸罩).{0,10}"
    r"(?:看不?[清见到出]|看得[清见到出]|可见|轮廓|显露|清晰|露出|明显|能看|显出|能辨|看起来)|"
    r"(?:逆光|顺光|阳光|背光).{0,8}(?:看不见|看得见|看得到|看不到|能看到|能看见|露出)|"
    r"(?:会|较|不|非常|挺|有点)透气|不闷汗|透气不闷")
_LEGACY_FEEL = re.compile(
    r"舒适|舒服|紧绷|刺痒|扎肤|扎人|扎手|闷热|不闷|勒手|勒腕|勒住|会勒|不勒|卡手|卡腕|"
    r"束缚|磨手|贴肤|亲肤|硌手|不紧|紧得|很紧|太紧|有点紧|不(?:太|会)?扎|活动自如|松紧适[中合]")
_NEUTRAL = re.compile(
    r"(?:请|先|需要|自己|到店|试穿|注意|留意|检查|判断|看看|看下|建议|确认|核实|观察|再看|还要|不知|无法|不能|别猜|不要|不承诺|不保证|不判断|不确定)*"
    r"(?:这件|衣服|抬手|时|袖口|袖子|试穿|穿着|穿起来|会不会|是不是|是否|能不能|有没有|看不看得见)*"
    r"(?:透不透|勒不勒(?:手|腕)?|紧不紧|舒不舒服|松紧感|透度|透光情况|会不会透|是否透|是否勒手|会不会勒手|"
    r"(?:不?透|勒手|舒适|舒服|紧绷|透光|合身)(?:吗|不|与否))"
    r"(?:呢|请到店试穿|要看实物|还要另核|需试穿|请自行确认|请另行核对)?")


def _legacy_observations(lines, fields):
    texts = [("第 "+str(i+1)+" 镜", t) for i,t in enumerate(lines)]
    texts.extend((_FIELDS.get(k,k), value) for k,value in fields.items())
    for location, value in texts:
        for phrase, _ in _segments(_norm(value)):
            if _NEUTRAL.fullmatch(phrase):
                continue
            if _LEGACY_LIGHT.search(phrase):
                yield location+"「"+phrase+"」涉及透度。旧单品没有同款、同内搭的光线对照，请改成可见细节，或到账号页核准顺光和逆光镜头。"
            if _LEGACY_FEEL.search(phrase):
                yield location+"「"+phrase+"」涉及穿着感受。请改为袖口等可见位置，或到账号页登记试穿者本人原话。"


def legacy_issues(plan, product):
    """Compatibility path for the original single-item editor and paired cuts.

    A human-approved sales binding, when present, replaces old display data.
    Eligibility to *deliver* a real sales package is decided separately.
    """
    item = {**product, **(product.get("sale_binding") or {})}
    fields = {k: plan[k] for k in _FIELDS if k in plan and isinstance(plan[k], str)}
    lines = [c["text"] for c in plan["clips"]]
    issues = problems(audit([item], lines, fields, plan["mode"], plan.get("options"), plan_date=plan.get("date")))
    issues.extend(_legacy_observations(lines, fields))
    return list(dict.fromkeys(issues))


