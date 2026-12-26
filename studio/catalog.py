"""Industry-specific editorial defaults. A topic is a set of evidence requests, not a finished script."""
from __future__ import annotations
from .core import Problem
INDUSTRIES={"apparel":"服装店","food":"餐饮","factory":"工厂"}
GOALS={"life":"记录生活","learn":"分享经验","convert":"商业转化"}
METRICS={"follows":"新增关注","saves":"收藏","leads":"有效咨询","visits":"到店","clicks":"点击","orders":"订单"}
GOAL_METRICS=dict(life=["follows","saves"],learn=["saves","follows"],convert=["leads","visits","clicks","orders"])
STYLES={"story":"人物故事","log":"现场记录","guide":"步骤说明","compare":"细节对照"}
SOURCES={"visible":"画面可见","owner":"本人确认","guest":"来访者原话","label":"实物标签","record":"经营记录","manual":"负责人核准","demo":"演示设定"}
USE={"neutral":"只准非销售","commercial":"只准商业用途","both":"两种用途均许可"}
PEOPLE={"none":"无人出镜","owner":"本人或店员","guest":"已获同意的来访者"}
PACKS={}
def register(ind,key,label,goal,form,title,who,roles,*,goods=0,metric=None,badge=None,cta="",hint=""):
    PACKS.setdefault(ind,{})[key]=dict(key=key,label=label,goal=goal,form=form,title=title,who=who,
        roles=roles.split("｜"),goods=goods,metric=metric or GOAL_METRICS[goal][0],
        badge=badge or label[:4],cta=cta,hint=hint)
# A proof must match its specific narrative position. Real motion is required only where explicitly marked.
register("apparel","founder","主理人介绍","life","story","我和这家服装店","第一次认识我们的街坊","个人经历或手艺｜一个转折或开店原因｜现在的选择",badge="主理人",hint="给出一件真实经历和一次选择。不要替人物添加身份或年份。")
register("apparel","routine","开店日常","life","log","开门后的三件事","好奇小店日常的人","开门第一步｜准备工作｜整理完成",hint="只说今天实际做过的事。若要说收工，先补收工素材。")
register("apparel","tour","门店探访","life","guide","从入口走到店里","第一次来店的人","入口位置｜路线参照物｜空间落点",badge="店内路线")
register("apparel","customer","来访故事","life","story","一次特别的来访","关心小店的老朋友","来访缘由｜发生的事｜留在店里的记忆",hint="来访者同意与素材许可分开确认。不添加评价、身份或交易。")
register("apparel","care","洗标科普","learn","guide","一张洗标怎么看","想看懂洗标的人","洗标所在位置｜水洗标识｜晾晒标识",hint="有标签才能说符号。有依据才能说明温度、手洗和晾晒要求。")
register("apparel","record","经营记录","learn","compare","店里的一个小变化","关心门店经营的人","调整前｜改动过程｜观察或后续打算",hint="分清计划、观察和已完成的统计。没有数据不推断增长。")
register("apparel","try","单款试穿","convert","compare","正面、抬手和袖口细节","想看上身活动量的人","同款正面｜抬手动作｜袖口近景",goods=1,cta="想试可以先问到店时间。",hint="第二镜需要同款在这段时间里真的抬手，不能拿一张袖口照片代替。")
register("apparel","pair","整套搭配","convert","compare","上衣和下装怎么配","需要整套搭配的人","上衣单看｜下装单看｜同框全身",goods=2,cta="试搭可以先问店里。",hint="先选上衣，再选下装。两件分开看完，最后必须同框。")
register("apparel","history","创业故事","life","story","小店是怎样开起来的","想了解小店来历的人","最初的决定｜筹备经历｜开业记忆",hint="逐条核对经历。没有给日期或营业结果时不要添加。")
register("apparel","details","商品细节","convert","compare","细节要看哪几处","关心做工和尺码的人","款式全貌｜细节近景｜标签与量法",goods=1,metric="clicks",cta="选码时请核对这款的商品页实测数据。")
register("food","food","一道菜的过程","learn","guide","这道菜是怎么做的","对做法好奇的食客","备料与切配｜下锅制作｜完成出餐",badge="后厨笔记",hint="只讲经核实的步骤和可见食材，不作健康功效承诺。")
register("food","owner","主理人故事","life","story","我和这家餐馆","第一次认识我们的食客","个人出场｜亲手做的步骤或转折｜最后的动作或体会")
register("food","opens","开档日常","life","log","开档前的准备","常来的街坊","进店｜整理台面｜开档准备")
register("food","space","用餐环境","life","guide","走进小店看看","第一次来的食客","门头入口｜点餐位置｜用餐区域")
register("food","ingredient","食材笔记","learn","compare","看看食材处理前后","关注食材的人","原料实物｜处理细节｜完成状态")
register("food","special","今日推荐","convert","compare","今天这一份有什么","考虑来吃饭的人","菜名与实物｜主料近景｜出餐成品",metric="visits",cta="今天的供应情况，可以提前问店里。")
register("food","order","点餐指南","convert","guide","第一次来怎么点","第一次来用餐的人","点餐入口｜可选内容｜取餐位置",cta="有忌口，点餐前请先确认。")
register("factory","factory","打样流程","learn","guide","一个样件怎样做出来","需要了解工艺的人","备料或开料｜加工与打磨｜样件核对",badge="车间手记",hint="核对不等于合格。精度、交期、认证与产能只能来自明确记录。")
register("factory","owner","创办经历","life","story","我和这间工厂","第一次认识工厂的人","人物与工场｜筹备或选择｜现在的工作")
register("factory","opens","车间日常","life","log","车间开工前","关注一线生产的人","现场环境｜工具准备｜当日安排")
register("factory","space","车间走访","life","guide","走进车间看看","了解现场的人","安全区域｜作业区远景｜样品区")
register("factory","quality","核验方法","learn","compare","样件怎样核对","关注验收方法的人","核对依据｜检测过程｜记录方式")
register("factory","sample","看样咨询","convert","compare","打样前先对齐这几项","有打样需求的客户","需求与图纸｜样件局部｜确认方式",cta="如需打样，请先确认图纸和用途。")
register("factory","quote","询价准备","convert","guide","询价前要准备什么","采购人员","需求清单｜材料规格｜核价依据",cta="请带上规格和数量。")
ORDER={"apparel":["founder","routine","care","pair","tour","try","record"],
       "food":["food","opens","special","owner","ingredient","space","order"],
       "factory":["factory","opens","sample","owner","quality","space","quote"]}
# PACKS lists the seeded examples. Never invent a transparency test for the demo shirt.
# Camera conditions and observed visibility require the user's own approved comparison.
ADDITIONAL={"apparel":{"light":dict(key="light",label="光线对照",goal="convert",form="compare",
    title="同一件内搭，顺光和逆光对照",who="担心逆光能否看见内搭的人",
    roles=["同款及内搭","顺光下的内搭","逆光下的内搭"],goods=1,metric="clicks",badge="光线",
    cta="",hint="同人同款同色同尺码和内搭，固定机位，锁定曝光。顺光和逆光分别写出这次能否看见内搭。")}}
def templates(p):
    ind=p["industry"]
    return {**PACKS[ind],**ADDITIONAL.get(ind,{})}
def template(p,t):
    if not isinstance(t,str) or t not in templates(p):raise Problem("这个选题不属于当前行业，请重新选择。")
    return templates(p)[t]
def required_items(topic,ids,i):
    if topic=="pair" and i in (0,1):return ids[i:i+1]
    return ids
def week_topics(p,counts,focus=""):
    ind=p["industry"];book=templates(p);rest=dict(counts);order=ORDER[ind][:]
    if focus:
        f=template(p,focus);goal=f["goal"]
        if rest[goal]==0:raise Problem("优先题材与当前目的数量冲突，请先增加相应条数。")
        if focus in order:order.remove(focus)
        order.insert(0,focus)
    topics=[]
    for key in order+list(book)*7:
        goal=book[key]["goal"]
        if rest[goal]>0 and (key not in topics or all(k in topics for k,x in book.items() if x["goal"]==goal)):
            topics.append(key);rest[goal]-=1
        if len(topics)==7:return topics
    raise Problem("当前题材与数量不兼容。")
def catalog():
    return dict(industries=INDUSTRIES,goals=GOALS,forms=STYLES,sources=SOURCES,use=USE,people=PEOPLE,
                metrics=METRICS,valid_metrics=GOAL_METRICS,packs={i:templates({"industry":i}) for i in PACKS},default_order=ORDER)

