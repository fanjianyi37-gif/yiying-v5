"""Narrow apparel checks against reviewed text, independent of any model.

requirements() describes what the current question must resolve. has() checks
one fact or one line at a time. problems() checks *assertions* even when a
question did not request a number. A count in a different shot or on a
different part of a garment must never justify a matching digit here.
"""
from __future__ import annotations

import re
from .editorial import normalize

LABELS = {
    "cuff_button": "袖口的纽扣",
    "cuff_holes": "袖扣上的孔",
    "cuff_count": "袖扣本身的明确孔数",
    "collar_position": "第一颗纽扣与领尖的具体位置关系",
    "front_hem": "门襟到下摆的轮廓形状",
}

_CUFF = r"(?:袖口|袖扣|袖头|袖边|袖缘|衣袖)"
_FRONT = r"(?:门襟|前襟|衣襟|前排扣)"
_BUTTON = r"(?:纽扣|钮扣|钮子|扣子|袖扣|扣面|扣上|扣位|襟扣|领扣)"
_SITE = re.compile(r"(?P<cuff>"+_CUFF+r")|(?P<front>"+_FRONT+r")|(?P<neck>领口|衣领|领尖|领扣)|(?P<pocket>口袋|胸袋)")
_SITE_LABEL = {"cuff":"袖口", "front":"门襟", "neck":"领口", "pocket":"口袋"}
_FIRST = re.compile(r"(?:第[一1]|首|最上面?的?[一1]?)(?:颗|枚|粒|个)?(?:纽|钮)?扣子?")
_UNCERTAIN = re.compile(r"不清|没看|模糊|不确定|不详|猜|大概|可能|或许|疑似|约有|假设|如果|计划|明天|下次|待核|待补|尚未|未确认|未见|无法|不能|并非|不是|没有|未必|不止|不含|不对|并无|几[个枚颗]?孔|多少|能否|是否|吗|呢|\?")
_NUMBER = r"[0-9零〇一二两三四五六七八九十百千万]+"
_HOLES = re.compile(
    r"(?<![第.\d])(?P<before>"+_NUMBER+r")(?:个|枚|处)?(?:穿线|缝线|线|小|圆|细|针)?孔(?:眼|洞)?"
    r"|孔数(?:一共|总共|共|总计)?(?:为|是|有|:)?(?P<after>"+_NUMBER+r")(?![.\d元件分秒%折码])")
_DIGITS = str.maketrans("零〇一二两三四五六七八九", "001223456789")
_CURVE = re.compile(r"弧形|弧度|弧线|圆弧|微弧|弯曲|弧状|弧边|弧摆|圆摆")
_STRAIGHT = re.compile(r"平直|直线|横平|平齐|平整|直边|直摆|平摆|平下摆")
_RELATION = re.compile(r"之间|中间|两侧|两边|上方|上面|下方|下面|之上|之下|高于|低于|齐平|同高|对齐")


def requirements(words):
    """Read positive clauses of the brief. A future closing poll is not a second task."""
    parts = [s for s in re.split(r"[。!?;]", normalize(words))
             if s and not re.search(r"下次|下一期|改天|下回|结尾问|最后问", s)]
    keys = []
    for s in parts:
        if re.search(_CUFF, s) and re.search(_BUTTON, s):
            if re.search(r"孔数|(?:几|多少)(?:个|枚)?(?:小|圆|穿线)?孔|孔.{0,3}(?:几个|多少)", s):
                keys.append("cuff_count")
            elif "孔" in s:
                keys.append("cuff_holes")
            else:
                keys.append("cuff_button")
        if "领尖" in s and _FIRST.search(s):
            keys.append("collar_position")
        if "下摆" in s and re.search(_FRONT, s) and re.search(r"轮廓|形状|外形|走向|线条|廓形|弧|平直", s):
            keys.append("front_hem")
    return list(dict.fromkeys(keys))


def _number(value):
    value = value.translate(_DIGITS)
    if value.isdecimal() and len(value) <= 3:
        return int(value)
    # Common Chinese numerals up to 99. Never guess a malformed or larger value.
    if re.fullmatch(r"[1-9]?十[1-9]?", value):
        tens, ones = value.split("十")
        return int(tens or 1) * 10 + int(ones or 0)
    return None


def sentences(text):
    # A line break is a hard boundary between records, even without punctuation.
    s=normalize(text.replace("\n","。"))
    # A trailing poll or disclaimer is separate from the reported observation.
    # Don't split arbitrary commas: a qualifying “看不清” may apply to a later count.
    s=re.sub(r",(?=(?:下次|下回|下期|下一期|(?:并非|不是|非)(?:真人|实际|实物)试穿))","。",s)
    return re.findall(r"[^。!?;#]+[?]?",s)


def _measurements(text, *, proof=False):
    """Yield (site, count). Unknown or ambiguous scope cannot be silently repaired."""
    sites_in_text = {m.lastgroup for m in _SITE.finditer(normalize(text))}
    for sentence in sentences(text):
        for match in _HOLES.finditer(sentence):
            before = sentence[:match.start()]
            near = before.rsplit(",",1)[-1]
            sites = {m.lastgroup for m in _SITE.finditer(near)}
            if not sites:
                sites = {m.lastgroup for m in _SITE.finditer(sentence)}
            if not sites:
                sites = sites_in_text
            site = next(iter(sites)) if len(sites)==1 else ("ambiguous" if sites else "")
            value = _number(match["before"] or match["after"])
            if (_UNCERTAIN.search(sentence) or re.search("破了|破损|破洞|布面|面料|起洞|裂开|或者|还是|或",sentence)
                    or proof and not re.search(_BUTTON, sentence)):
                value = None
            yield site, value


def _shape(sentence):
    if "下摆" not in sentence or not re.search(_FRONT, sentence):
        return ""
    # Only attribute geometry around the hem, not a curved collar elsewhere.
    span = re.search(r"[^,]{0,8}下摆[^,]{0,12}", sentence)[0]
    if _CURVE.search(span):
        return "弧形"
    if _STRAIGHT.search(span):
        return "平直"
    return ""


def _position(sentence):
    first = _FIRST.search(sentence)
    if not first or "领尖" not in sentence:
        return ""
    match = _RELATION.search(sentence)
    if not match:
        return ""
    word = match[0]
    if word in ("之间","中间","两侧","两边"):
        return "居中"
    if word in ("齐平","同高","对齐"):
        return "同高"
    higher = word in ("上方","上面","之上","高于")
    # “扣子在领尖下方” and “领尖在扣子上方” state the same relation.
    return "扣子在上" if higher == (first.start()<sentence.index("领尖")) else "扣子在下"


def has(key, text):
    if key=="cuff_count":
        vals = {n for site,n in _measurements(text,proof=True) if site=="cuff"}
        return len(vals)==1 and None not in vals and 0 not in vals
    for s in sentences(text):
        if _UNCERTAIN.search(s):
            continue
        if key=="collar_position" and _position(s):
            return True
        if key=="front_hem" and _shape(s):
            return True
        if key in ("cuff_holes","cuff_button"):
            sites = {m.lastgroup for m in _SITE.finditer(s)}
            if sites=={"cuff"} and re.search(_BUTTON,s) and (key=="cuff_button" or "孔" in s):
                return True
    return False


def strip_hole_counts(text):
    """Run the generic quantity check on the rest, including unrelated identical digits."""
    return _HOLES.sub("孔", text)


def problems(text, facts):
    """Check one public field or one spoken line against separate approved facts."""
    issues=[]
    facts=tuple(facts)
    if "孔" in text:
        support = {}
        for fact in facts:
            for site,value in _measurements(fact,proof=True):
                if site in _SITE_LABEL and value is not None:
                    support.setdefault(site,set()).add(value)
        for site,value in _measurements(text):
            if not site and len(support)==1 and len(facts)==1:
                site = next(iter(support))
            if value is None or not site or support.get(site)!={value}:
                issues.append("请核对"+_SITE_LABEL.get(site,"这颗纽扣的部位和")+"孔数，需有同一部位的明确数字依据。")
    for word,extract,tip in (("领尖",_position,"领尖与第一颗纽扣的位置关系"),("下摆",_shape,"门襟到下摆的轮廓")):
        if word not in text:
            continue
        known={extract(s) for fact in facts for s in sentences(fact) if not _UNCERTAIN.search(s)}-{""}
        for s in sentences(text):
            attr=extract(s)
            if attr and (known!={attr} or _UNCERTAIN.search(s)):
                issues.append("请核对"+tip+"，当前文字与已核画面依据不符。")
    return list(dict.fromkeys(issues))
