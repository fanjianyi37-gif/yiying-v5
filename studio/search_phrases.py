"""Pick subject words, never a product promise. No external search, ranking or platform access."""
from __future__ import annotations
import re
from .editorial import normalize
# Longest match first. A token must occur in both the actual spoken line and
# the corresponding human-approved fact. Do not pass free user names or numbers.
_TERMS = {
    "apparel": """开店 改衣服 自己做的衣服 服装店 改衣 缝纫机 蓝布 衣服 布料 缝衣服 钥匙 衣架
        衣架图案 门口 招牌 刷墙 刷漆 滚筒 墙面 卷帘门 打扫 扫地 吊灯 收工 打烊 门店
        沙发 休息区 橱窗 正门 来访者 明信片 雪山 帆船 留言板 洗标 水盆图案 晾晒标识
        衣服内侧 侧缝 进入人数 进店人数 客流 木架 窗边 陈列 草图 表格 画一笔
        长袖衬衫 浅蓝衬衫 胸袋 单侧胸袋 袖口 袖扣 缝线 浅色扣子 版型 轮廓 抬手 纽扣
        衬衫 长裤 米色长裤 上衣 下装 裤脚 下摆 袖长 肩缝 口袋 布料""",
    "food": """番茄炒蛋 番茄鸡蛋 西红柿炒鸡蛋 西红柿 番茄 炒鸡蛋 鸡蛋 牛肉汤 牛肉面 面条
        黄瓜 豆腐 青菜 炒饭 米饭 白盘 切块 切片 备料 切配 翻炒 下锅 入锅 锅铲 出餐台
        案板 碗筷 台面 雨棚 柜台 双人桌 点餐 收银机 取餐 窗口 小碗 大碗 家常菜 后厨 开档""",
    "factory": """木板 木料 木架 木件 板宽 板厚 量爪 量具 图纸 卡尺 游标卡尺 直尺 卷尺
        打样 样板 样件 备料 开料 锯切 锯开 木锯 护目镜 工具架 工作台 手锯 砂块 砂纸
        打磨 抛光 护栏 工作垫 车间 样品区 板面 搁板 圆角 材料 规格 核价 询价清单""",
}
_PATTERNS={ind:re.compile("|".join(sorted(set(words.split()),key=lambda t:(-len(t),t)))) for ind,words in _TERMS.items()}
_SKIP=re.compile(r"不|没|无|未|别|勿|非|禁止|计划|还要|想要|假如|如果|拟|打算|将会|准备|据说|可能|预计|用户说|顾客说|推荐|代言|买家秀|点赞|下单|购买|同款|链接|咨询|到店时间|扫码|领券|联系方式|微信|电话|\d{7,}")
def choices(p,e,lines,proofs):
    rx=_PATTERNS.get(p["industry"])
    if not rx:return []
    result=[]
    for i,(line,q) in enumerate(zip(lines,proofs),1):
        fact=normalize(q["fact"])
        if _SKIP.search(fact):continue
        used=0
        for s in re.split("[。!！?？;；]",normalize(line)):
            if _SKIP.search(s):continue
            for m in rx.finditer(s):
                word=m.group()
                if word not in fact or used>=2 or any(word==x["term"] for x in result):continue
                result.append(dict(term=word,shot=i));used+=1
    return result

def keywords(p,e,lines,items,proofs):
    area=p["city"] if e["channel"]!="shop" else ""
    # Account or product and topic are identification, not visual claims.
    subject="、".join(x["name"] for x in items) or p["name"]
    bits=[area+e["column"],subject,*[x['term'] for x in choices(p,e,lines,proofs)]]
    parts=[]
    for word in dict.fromkeys(bits):
        if word and len(" · ".join(parts+[word]))<=170:parts.append(word)
    return " · ".join(parts)
