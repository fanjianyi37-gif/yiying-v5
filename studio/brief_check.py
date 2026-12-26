"""Explicit points in the brief. A shot label and a visual suggestion are never testimony.

The check is intentionally small, deterministic and visible. Other requests still
require manual review. The scope of each point is a single fact and its own line.
"""
from __future__ import annotations
import re
from . import detail_claims, editorial

# key -> (operator label, when requested, a specific claim in a reviewed fact)
_RULES = {
    "motive": ("开店原因（由当事人确认）", r"为什么开店|开店的?原因|开店的?初衷|开店的?动机|为何开店|开店是为了",
        r"(?:因为|为了|想让|希望让).{3,38}(?:我才|于是|决定|所以|就|才)?(?:开了|开这|开一|开店|开服装店|开餐馆|开个|开间|盘下|接手)|(?:开店|开这家店|开了这家店|开小店)(?:的初衷|的原因)?(?:是|就是|为了|因为|想).{3,28}"),
    "sweep": ("打扫过程",r"打扫|扫地|清扫|拖地",r"打扫|清扫|扫地|扫了地|拖地|拖了地|擦(?:拭|干净|完|了)?(?:桌|台面|地板|玻璃)|扫.{0,3}店里"),
    "closing": ("收工或打烊",r"打烊|收工|关店",r"打烊|收工|关上店门|关店|结束营业|关门下班|拉下卷帘门"),
    "hanger": ("整理衣架",r"(?:整理|理好|摆好|挪动)衣架",r"(?:整理|理好|摆好|调整|分开|挪动).{0,5}衣架|衣架.{0,7}(?:分开|摆好|理好|整理|挂好)"),
    "route": ("店内动线",r"动线|从入口走|参观路线|店铺路线",r"往左|往右|直走|向左|向右|左转|右转|顺着|沿着|经过|穿过"),
    "seat": ("休息区位置",r"休息区|休息位置",r"休息区|歇脚|(?:坐|沙发|座位|椅子).{0,8}(?:休息|歇)"),
    "wash": ("洗标图案与含义",r"读洗标|看懂洗标|洗标符号|认洗标|解读洗标",r"(?:水盆|方框|圆圈|竖线|三角).{0,10}(?:水洗|晾晒|漂白|干洗|晾干)|(?:水洗|晾晒|漂白|干洗|晾干).{0,10}(?:水盆|方框|圆圈|竖线|三角)"),
    "traffic": ("记录客流的具体办法",r"(?:如何|怎么|怎样|用什么).{0,10}(?:客流|进店|到店人数|来客)|(?:客流|进店人数).{0,8}(?:怎么|怎样|如何|方法|办法|流程)",
        r"客流|进店人数|来客数|来客量|到店人数|每(?:来|进|有|进来)(?:了)?(?:一|1)?(?:位|个|名|人|客)|有人进店|进来一位|每位进店"),
    "silhouette": ("版型或轮廓",r"版型|轮廓",r"版型|廓形|轮廓|直筒|落肩|收腰|宽松|合身|宽版|修身|廓型"),
    "cuff": ("袖口细节",r"袖口",r"袖口|袖扣|袖头"),
    "caliper": ("卡尺核对",r"卡尺|量爪",r"卡尺|量爪"),
    "prep": ("备料与切配",r"备料|切配|切菜",r"切片|切块|切好|切丁|切配|切成|切菜|备料|备好|洗净"),
}
_FOR = {"apparel":{"founder":["motive"],"history":["motive"],"routine":["sweep","closing","hanger"],
                    "tour":["route","seat"],"care":["wash"],"record":["traffic"],"try":["silhouette","cuff"],"details":["cuff"]},
        "food":{"owner":["motive"],"food":["prep"],"opens":["sweep","closing"]},
        "factory":{"factory":["caliper"],"quality":["caliper"]}}
_ACTION = re.compile(r"记(?:录|下|一|在|账|次)|统计|登记|数一|画(?:上|一|个|条|正|下)|加一|累加|按(?:一|下)|划(?:正|一)|计数|打勾|打钩|填写")
_MEANS = re.compile(r"计数器|表格|表里|表上|表中|登记簿|本子|笔记本|一笔|正字|划正|画正|加一|按时段|每小时|分时段|逐个|打勾|打钩|计数表|客流表|计数软件")
_DENIAL = re.compile(r"(?:不想|不做|还没|没有|不再|没能|还未|不曾|没|未曾|不打算|不记|无需|暂不|并未|尚未|并非|不是|未做|未去|不去|不需要|未记录|不统计)")
_FUTURE = re.compile(r"计划|明天|下次|以后|打算|准备|将来|未来|之后再|改天|预计|想要|考虑|可能|希望|如果|将会|预备")
def label(key):
    if key in detail_claims.LABELS:return detail_claims.LABELS[key]
    return ("指定短语“"+key[1:]+"”") if key.startswith("=") else _RULES[key][0]

def requirements(p,e,extra=""):
    topic=e["topic"]
    keys=_FOR.get(p["industry"],{}).get(topic,())
    pieces=[]
    if editorial.preferences(p)["focus"]==topic:
        pieces.append(p.get("instructions",""))
    pieces.extend((e.get("question",""),e.get("brief",""),extra))
    # Do not infer from negated clauses. Long free-form briefs remain operator-reviewed.
    words="。".join(c for part in pieces for c in editorial.positive_clauses(part))
    result=[k for k in keys if re.search(_RULES[k][1],words)]
    if p["industry"]=="apparel" and topic=="details":
        result.extend(detail_claims.requirements(words))
    # A small, explicit option for any industry, intentionally scoped to one entry.
    for v in editorial.positive_clauses("。".join((e.get("question",""),e.get("brief",""),extra))):
        result.extend("="+word for word in re.findall(r'必讲「([^「」]{1,24})」',v))
    return list(dict.fromkeys(result))

def has(key,text):
    text=editorial.normalize(text)
    if key in detail_claims.LABELS:
        return detail_claims.has(key,text)
    if key=="cuff":
        # A separately appended disclosure or closing poll doesn't negate a fact.
        return any(re.search(_RULES[key][2],s) and not _DENIAL.search(s) and not _FUTURE.search(s)
                   for s in detail_claims.sentences(text))
    if key.startswith("="):
        return any(key[1:] in z and not _DENIAL.search(z) for z in re.split("[。!?;]",text))
    if _DENIAL.search(text):return False
    if key not in ("motive",) and _FUTURE.search(text):return False
    if not re.search(_RULES[key][2],text):return False
    if key=="traffic":return bool(_MEANS.search(text) and _ACTION.search(text))
    if key=="motive":
        return not re.search(r"为什么|为何|为了什么|是什么|待补|以后|准备开|还想开|如果|[?？]",text)
    return True

def supported(key,q):
    if key=="motive" and q.get("source") not in ("demo","owner"):return False
    if re.search("待核|待验证|待补|待定|待确认|未核|没核|未测试|未知|未确认|不确定|有待",editorial.normalize(q.get("fact",""))):return False
    return has(key,q.get("fact",""))
def wording(text):
    return re.sub(r"[^a-z0-9一-鿿]","",editorial.normalize(text))
def missing(keys,qs,lines=None):
    """Return explanations for an unfulfilled point. Never use a different shot's evidence."""
    result=[]
    for key in keys:
        indexes=[i for i,q in enumerate(qs) if q and supported(key,q)]
        if not indexes:result.append("缺依据 · "+label(key))
        elif lines is not None and not any(has(key,lines[i]) for i in indexes):
            result.append("口播未说明"+label(key)+"，请核对第"+"、".join(str(i+1) for i in indexes)+"镜。")
    return result
def check_copy(keys,qs,lines,fields,industry,topic):
    errors=missing(keys,qs,lines)
    # A title or line making a specific promise also needs support when the request did not mention it.
    for key in _FOR.get(industry,{}).get(topic,()):
        if key not in {"traffic","motive","closing","sweep","silhouette"}:continue
        for i,line in enumerate(lines):
            if has(key,line) and not supported(key,qs[i]):
                errors.append(f"第 {i+1} 镜没有对应的"+label(key)+"依据。")
        if key in {"motive","traffic"}:
            # Generic topic words do not prove a specific personal reason or a counting method.
            # Require the reviewed assertion itself. Never combine unrelated source sentences.
            for i,line in enumerate(lines):
                if has(key,line) and wording(qs[i]["fact"]) not in wording(line):
                    errors.append(f"第 {i+1} 镜请沿用已核准的"+label(key)+"原句，改写请先重新核准事实。")
            for field in ("title","caption","tags","keywords"):
                for clause in re.split(r"[。！？!?；;]",fields.get(field,"")):
                    if has(key,clause) and not any(supported(key,q) and wording(q["fact"]) in wording(clause) for q in qs):
                        errors.append("发布资料中的"+label(key)+"没有沿用已核原句。")
        title=editorial.normalize(fields.get("title",""))
        if re.search(_RULES[key][1],title) and not any(supported(key,q) and has(key,lines[i]) for i,q in enumerate(qs)):
            errors.append("标题提到"+label(key)+"，但缺少同镜事实和口播。")
    return errors
