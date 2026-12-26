"""Conservative checks for common apparel sales claims. Manual review is still required."""
from __future__ import annotations
import re,unicodedata
from decimal import Decimal,InvalidOperation

NUM=r"\d{1,12}(?:\.\d{1,6})?"
AMOUNT=r"(?:[¥￥]|(?:仅售|售价|到手价?|活动价|到手只要|特惠价|促销价|折后价|实付|卖价|现价|特价|价格|只要|只需|定价|原价|单价|优惠价)(?:低至|是|为|[:约])?[¥￥]?)"
MEASURE=re.compile(r"(?P<money>"+AMOUNT+r")?(?<![\d.])(?P<n>"+NUM+r")(?P<unit>块钱|块|元|斤|折|厘米|公分|cm|毫米|mm|公斤|kg|%|码|件库存|件现货|件包邮)?")
FACT=re.compile(r"百分百棉|全棉|纯棉|真丝|羊绒|真皮|纯羊毛|羊毛|亚麻|桑蚕丝|涤纶|聚酯纤维|锦纶|氨纶|羽绒|鸭绒|鹅绒|牛皮|羊皮|防水|抗菌|防晒|防静电|不起球|不掉色|不褪色|零甲醛|进口面料|现货|包邮|运费险|七天无理由|仅剩\d+件")
NEG=re.compile(r"(?:不|无|非|禁止|不可|没有|未|并非|尚未|不一定|不保证|疑似|不能|否认)(?:是|含有?|支持|提供|包含|属于|采用|承诺|保证|使用|具备|属于|任何|为|全国|有|做){0,3}$")
DIM=re.compile(r"(肩宽|衣长|裤长|裙长|胸围|下摆围|袖长|腰围|臀围|身高|体重|内侧长|裤脚围|腰宽)(?:约|是|为|有|约为|:|在|实测|适合|达|≈)*$")
FIBER=re.compile(r"聚酯纤维|再生纤维素纤维|氨纶|锦纶|腈纶|粘纤|黏纤|氯纶|涤纶|亚麻|苎麻|棉纤维|棉|羊毛|羊绒|山羊绒|真丝|桑蚕丝|莱赛尔纤维|莫代尔|鸭绒|鹅绒")
COUNT=r"(?:\d+|[零〇一二两三四五六七八九十百千万]+)"
# Sales promises require a matching, affirmative fact. Avoid treating “翻一折” as a sale.
PROMO=re.compile(
    r"(?:全场|全店|整店|本店|第二件|第2件)?(?:半价|免邮费?|免运费|包邮|限量|清仓|特价)"
    r"|(?:全场|全店|整店|本店|第二件|第2件)?(?:打|低至)?[二三四五六七八九][零一二三四五六七八九]?折"
    r"|(?:全场|全店|整店|本店|第二件|第2件|打|低至)一折"
    r"|(?:全场|全店|整店|本店|第二件|第2件)"+NUM+r"折"
    r"|(?:只剩|仅剩|还剩|剩下|最后|余下|限量|库存)(?:下|有|最后|仅有|仅剩)?"+COUNT+r"(?:件|份|套|条|单|个|双)"
    r"|"+NUM+r"(?:元|块钱?)[/／]?"+COUNT+r"(?:件|条|份|套|双)"
    r"|"+COUNT+r"(?:件|条|份|套|双)(?:共|只要|总共|合计|仅需|只需)?"+NUM+r"(?:元|块钱?)"
    r"|买"+COUNT+r"(?:件|份|套|条|单|个|双)?(?:就)?(?:赠送|送|赠)"+COUNT+r"(?:件|份|套|条|单|个|双)?"
    r"|(?:立减|直降|满减|省下|优惠|满"+COUNT+r"(?:元)?减)"+COUNT+r"(?:元|块)?"
    r"|[零〇一二两三四五六七八九十百千万]+(?:元|块钱|厘米|毫米|公分)"
    r"|百分之[零〇一二两三四五六七八九十百千万]+(?:点[零〇一二两三四五六七八九]+)?(?:的)?(?:"+FIBER.pattern+r")?")
IMPLICIT_MONEY=re.compile(r"(?:就能|就可|即可|就|能|可)?(?:带走|入手|买到|拿下|拿走|拍下|包邮)")
# The dimension parser and the numeric guard must see the same measurement label.
ALIASES={
    "袖长":r"袖子?(?:的)?长(?:度)?",
    "衣长":r"衣服(?:的)?长(?:度)?|衣身(?:的)?长(?:度)?",
    "裤长":r"裤子?(?:的)?长(?:度)?",
    "裙长":r"裙子?(?:的)?长(?:度)?",
    "肩宽":r"肩膀?(?:的)?宽(?:度)?",
    "腰围":r"腰部(?:的)?围(?:度)?",
    "胸围":r"胸部(?:的)?围(?:度)?",
    "臀围":r"臀部(?:的)?围(?:度)?",
}
def normalized_claim(t):
    text=norm(t)
    for label,pattern in ALIASES.items():text=re.sub(pattern,label,text)
    return text

def norm(t):
    t=re.sub(r"[ \t\u3000]+","",unicodedata.normalize("NFKC",t).lower())
    return re.sub(r"(?<!\d)\d{1,3}(?:,\d{3})+(?!\d)",lambda m:m[0].replace(",",""),t)
def items(t,price=False):
    text=normalized_claim(t)
    for m in MEASURE.finditer(text):
        unit=m["unit"] or ""
        before=text[max(0,m.start()-18):m.start()]
        if (m["money"] or unit in ("元","块","块钱") or
                (not unit and (price and re.fullmatch(NUM,text) or IMPLICIT_MONEY.match(text[m.end():])))):
            unit="元"
        if not unit:continue
        if unit in ("公分","厘米"):unit="cm"
        if unit=="公斤":unit="kg"
        if unit=="毫米":unit="mm"
        try:num=Decimal(m["n"])
        except InvalidOperation:continue
        attr=DIM.search(before)
        material=None
        if unit=="%":
            after=re.sub(r"^(?:的|是|为|含有?|采用|属于){1,3}","",text[m.end():m.end()+20])
            prefix=re.sub(r"(?:的|含量|占比|比例|约|达到|为|是|占|:){1,4}$","",before)
            right=FIBER.match(after) or FACT.match(after)
            left=next((q for reg in (FIBER,FACT) for q in reg.finditer(prefix) if q.end()==len(prefix)),None)
            # Distinguish “棉95%氨纶5%” from “95%棉5%氨纶”.
            if right and left and re.match(NUM+"%",after[right.end():]):material=left
            else:material=right or left
        neg=bool(NEG.search(before))
        yield (num,unit,neg,attr[1] if attr else (material[0] if material else "")),m[0]+(material[0] if material else "")
    for m in PROMO.finditer(text):
        before=text[max(0,m.start()-12):m.start()]
        yield (m[0],"offer",bool(NEG.search(before)),""),m[0]
    for m in FACT.finditer(text):
        before=text[max(0,m.start()-12):m.start()]
        compound=re.search(r"(?:不含|没有|不使用|无|未含|不采用)[^,。；\n]{1,10}(?:或|和|与|及|、)$",before)
        yield (m[0],"tag",bool(NEG.search(before) or compound),""),m[0]
def unsupported(p,text):
    # A store name, product title or caption is not a material, size or price certificate.
    available={key for name in ("facts","sizes","price") for key,_ in items(p.get(name,"") or "",name=="price")}
    missing=[]
    for key,phrase in items(text):
        if key not in available:
            missing.append(phrase)
    return list(dict.fromkeys(missing))


# Only bind explicit dimensions to their own size, never to all sizes of an item.
# A sentence break resets the size context. Ambiguous values require human input.
SIZE_TAG=re.compile(
    r"(?<![a-z0-9])(?P<size>xxxs|xxs|xs|s|m|l|x{1,5}l|[2-6]xl)(?=码|号|[，,:、]|的?(?:肩宽|衣长|裤长|裙长|胸围|下摆围|袖长|腰围|臀围|内侧长|裤脚围|腰宽|平铺))"
    r"|(?<![\d.])(?P<number>\d{2,3})码")
DIMENSION=re.compile(r"(?P<label>肩宽|衣长|裤长|裙长|胸围|下摆围|袖长|腰围|臀围|内侧长|裤脚围|腰宽)"
    r"(?:约为|实测|约|是|为|有|:|在|达|≈)*(?P<value>"+NUM+r")(?P<unit>厘米|公分|cm|毫米|mm)?")
def dimensions(t):
    """Normalized measurement snippets for both the editor and the final guard."""
    for sentence in re.split(r"[\n。;；!?！？]",normalized_claim(t)):
        tags=list(SIZE_TAG.finditer(sentence))
        for match in DIMENSION.finditer(sentence):
            nearest=next((tag for tag in reversed(tags) if tag.end()<=match.start()),None)
            size=(nearest["size"] or nearest["number"]).upper() if nearest else ""
            unit=match["unit"] or ""
            unit={"公分":"cm","厘米":"cm","毫米":"mm"}.get(unit,unit)
            value=Decimal(match["value"])
            yield size,match["label"],value,unit

def size_check(p,text):
    verified=set(dimensions(p.get("sizes","")))
    result=[]
    for size,label,value,unit in dimensions(text):
        tag=(size+"码" if size else "")+label+str(value)+unit
        if not unit:
            result.append("请给“"+tag+"”写明厘米或毫米，并核对档案。")
        elif size and (size,label,value,unit) not in verified:
            result.append("实测尺寸中没有“"+tag+"”。请核对尺码与部位，避免将其他码的数据写进来。")
        elif not size and len({s for s,l,_,u in verified if s and l==label and u})>1:
            result.append("档案有多个尺码，请给“"+tag+"”标明对应尺码。")
    return list(dict.fromkeys(result))

def measure_snippets(p):
    rows=[]
    for size,label,value,unit in dimensions(p.get("sizes","")):
        if not unit:continue
        snippet=(size+"码" if size else "")+label+str(value)+("厘米" if unit=="cm" else "毫米")
        if snippet not in rows:rows.append(snippet)
    return rows

