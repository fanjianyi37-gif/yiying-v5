"""Conservative comparison of specific claims to a reviewed fact, not an image classifier.

Each group contains one concept and its synonyms. Distinct materials, shapes, directions and
occupations are not interchangeable. An unseen term should be referred back to the operator.
"""
from __future__ import annotations
import re

_SHARED = (
    "左边|左面|左手边|左侧|往左|向左|左方",
    "右边|右面|右手边|右侧|往右|向右|右方",
    "护栏外|护栏以外|护栏的外|围栏外|隔离栏外",
    "护栏内|护栏里|护栏以里|护栏的里|围栏内|隔离栏内",
    "台面|桌面|操作台面", "墙上|墙面|墙壁", "地面|地板",
    "天花板|屋顶", "油渍|油污", "污水", "消毒|杀菌", "证书|持证",
    "主厨|厨师长|行政总厨", "厨师|大厨", "会计|财务|出纳", "学徒|徒弟",
    "总经理|总裁", "设计师", "工程师", "合伙人|合伙创办", "店长", "创始人",
    "当年", "老顾客|老客户|熟客", "签了租约|签下租约|签约", "开业当天|开张当天|开店那天", "巷口|巷子口",
    "从包里|从背包里|从手袋里", "跑进|跑来", "穿上|试过", "获奖|得奖"
)
_FOOD = (
    "土豆|马铃薯|洋芋", "番茄|西红柿", "鸡蛋|鸡子|炒蛋|煎蛋|备蛋", "鸭蛋",
    "排骨|肋排", "猪肉|五花肉", "牛肉|牛腩", "羊肉", "鸡肉|鸡胸|鸡腿", "鸭肉|烤鸭",
    "豆腐|豆干", "米饭|白饭", "面条|下面条|拉面|煮面", "玉米|苞米", "馒头", "锅贴",
    "洋葱", "花生", "牛奶|纯奶", "酸奶", "芝士|奶酪", "黄油", "辣椒", "胡萝卜", "香菜",
    "细丝|切丝|切成丝|刨丝", "薄片|切片|切成片|片状", "切块|切成块|块状",
    "切丁|切成丁|切成小丁", "油炸|炸熟|炸制", "蒸熟|清蒸", "焯水", "炭烤|烤制",
    "小碗", "大碗", "免费|免单", "套餐", "不限量|无限续", "免排队|不用排队",
)
_FACTORY = (
    "卡尺|游标尺", "卷尺", "千分尺|螺旋测微器", "直尺", "手锯|木锯|锯切",
    "圆锯", "角磨机|砂轮机", "电钻|冲击钻", "铣刀|铣床", "车床", "激光切割",
    "砂纸", "砂块|砂砖", "电焊|焊接", "锤子|铁锤", "烘干", "喷涂|喷漆",
    "板宽|板的宽|板子宽|板子的宽|木板宽|宽度|板材宽", "板厚|板的厚|板材厚|木板厚|厚度",
    "板长|板的长|板材长|木板长|长度", "孔距", "内径", "外径", "直径", "半径",
    "直角|方角", "圆角|圆弧角", "锐角", "倒角", "公差", "粗糙度", "硬度",
    "金属管|金属件|钢管|铁管|铝管", "钢材|不锈钢", "铝合金", "塑料管|塑料件", "实木",
    "磨平整|打磨平整|打磨至平整|表面平整|磨得平整|打磨光滑|表面光滑|光滑平整", "全部达标|尺寸精准|完全合格",
    "木材|木料|木板|木样板|板面|板宽|板厚|板长", "多层板", "刨花板", "密度板",
)
_WEAR = ("顺滑|丝滑|顺畅", "整齐|工整", "舒适|舒服|亲肤", "不勒|不紧绷|不卡手|不束缚",
         "透气|透汗", "修身|显瘦|显高", "耐磨|耐穿", "挺括|有垂感")
_GROUPS = {"apparel":_SHARED+_WEAR, "food":_SHARED+_FOOD, "factory":_SHARED+_FACTORY}
_WORDS = {k:tuple(re.compile(t) for t in terms) for k,terms in _GROUPS.items()}
_NEG = re.compile(r"(?:没有|并无|无|不含|没用|不用|不是|并非|不在|禁止|未用|未加|未曾)(?:添加|使用|采用|加|用|含|站在|放在|选用|任何)?$")
def _occurrences(reg, text):
    for match in reg.finditer(text):
        prefix=text[max(0,match.start()-12):match.start()]
        yield match.group(),bool(_NEG.search(prefix))

def unproven(industry,text,basis):
    problems=[]
    for term in _WORDS[industry]:
        for word, negative in _occurrences(term,text):
            if any(negative==neg for _,neg in _occurrences(term,basis)):continue
            problems.append(word)
    return list(dict.fromkeys(problems))

