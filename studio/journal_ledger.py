"""Optional manual ledgers, not platform sales. Unknown detail never becomes a zero."""
from __future__ import annotations
from collections import defaultdict
from datetime import timedelta
import re

from . import journal as j
from .core import Problem, conn, many, one, number, pick, save, uid

STEPS={"ask":"咨询","booking":"预约","visit":"到店试穿"}
CONDITIONS={"price":"售价","stock":"库存","promotion":"活动","traffic":"投放"}
ADJUSTMENTS={"entry":"原记录有误","platform":"平台事后修正","settlement":"结算或售后调整"}
OTHER="other"


def _post(pid,post_id,raw,db):
    p=one("journal_post",post_id,db)
    if p["project"]!=pid or p["demo"]!=j._scope(pid,db):
        raise Problem("投稿记录不属于当前项目。",409)
    if not p["active"] or type(raw.get("post_version"))!=int or raw.get("post_version")!=p["version"]:
        raise Problem("投稿已变化或撤销，刷新后再登记。",409)
    if raw.get("confirmed") is not True:
        raise Problem("请先核实本次记录。")
    return p


def set_terms(pid,post_id,raw):
    j._keys(raw,{"days","refund_days","post_version","confirmed",*CONDITIONS})
    with conn(True) as db:
        p=_post(pid,post_id,raw,db)
        if one("journal_terms",post_id,db,False):
            raise Problem("已约定归属期，同一作品不可改用另一套口径。",409)
        days=number(raw.get("days"),1,365,"归属天数",True)
        start=j._time(p["published_at"],"发布时间")
        refund=number(raw.get("refund_days"),1,365,"退款观察天数",True) if p["channel"]=="shop" else None
        if p["channel"]=="shop" and not p.get("main_product"):
            raise Problem("只有作品总单，未指定主推商品，不能核算主推净单。")
        note={k:j._text(raw.get(k),v,60,True) for k,v in CONDITIONS.items()}
        return save("journal_terms",dict(id=post_id,project=pid,days=days,
                    from_at=start.isoformat(),until=(start+timedelta(days=days)).isoformat(),
                    refund_days=refund,conditions=note),db)


def _alias(value,label):
    if (not isinstance(value,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,29}",value)
            or re.search(r"\d{10,}",value)):
        raise Problem("请为"+label+"另取代号，例如 A03。用英文字母开头，勿填写姓名、手机号或原始单号。")
    return value.upper()


def _amount(raw,label):
    if raw in (None,""):return None
    if not re.fullmatch(r"\d{1,9}(?:\.\d{1,2})?",str(raw)):
        raise Problem(f"{label}请填非负金额，最多两位小数。")
    part,_,tail=str(raw).partition(".")
    return int(part)*100+int(tail.ljust(2,"0"))


def _items(raw,p,complete):
    if not isinstance(raw,list) or len(raw)>40 or complete and not raw:
        raise Problem("请填写整单商品行，最多 40 行。明细不齐可先标记待查。")
    choices=[x["id"] for x in p["products"]]+[OTHER]
    out={}
    for row in raw:
        j._keys(row,{"line","product","quantity","returns","cancelled","paid","refunded"})
        line=_alias(row.get("line"),"商品行")
        if line in out:raise Problem("同一订单的行号重复。")
        item=pick(row.get("product"),choices,"商品款色")
        qty=number(row.get("quantity"),1,100000,"下单件数",True)
        returned=number(row.get("returns"),0,qty,"退款件数",True)
        cancelled=number(row.get("cancelled"),0,qty-returned,"取消件数",True)
        paid=_amount(row.get("paid"),"实付")
        refund=_amount(row.get("refunded"),"退款")
        if (paid is None)!=(refund is None) or (paid is not None and refund>paid):
            raise Problem("实付和退款金额应同时填或同时留空，退款不超过实付。")
        kept=qty-returned-cancelled
        if paid is not None and ((not kept and paid>refund) or (kept and paid==refund)):
            raise Problem("净金额与净售件数不符。全额仅退款按退款件数登记，不确定时先标记明细待查。")
        out[line]=dict(line=line,product=item,quantity=qty,returns=returned,cancelled=cancelled,
                       kept=kept,paid_fen=paid,refunded_fen=refund)
    return [out[k] for k in sorted(out)]


def _values(raw,p,terms):
    when=j._time(raw.get("event_at"),"发生时刻")
    if when>j._now():
        raise Problem("请登记已经发生的业务。")
    hit=j._time(terms["from_at"],"开始")<=when<j._time(terms["until"],"归属截止")
    channel=p["channel"]
    flags=("source_known","consent") if channel=="store" else ("source_known","complete")
    for flag in flags:
        if type(raw.get(flag)) is not bool:raise Problem("请明确勾选或取消资料核准状态。")
    known=raw["source_known"]
    allowed=known and (channel=="shop" or raw["consent"])
    alias=_alias(raw.get("alias"),"咨询者" if channel=="store" else "订单") if allowed else ""
    values=dict(alias=alias,event_at=when.isoformat(),in_period=hit,source_known=known)
    if channel=="store":
        values.update(step=pick(raw.get("step"),STEPS,"门店环节"),consent=raw["consent"])
    else:
        through=j._time(raw.get("through"),"退款统计截止")
        if through<when or through>j._now():
            raise Problem("退款统计截止须在下单后、当前时刻之前。")
        due=when+timedelta(days=terms["refund_days"])
        items=_items(raw.get("lines",[]),p,raw["complete"]) if allowed else []
        values.update(through=through.isoformat(),refund_due=due.isoformat(),complete=raw["complete"] and allowed,
                      lines=items)
    return values


def _revision(previous, fields):
    """Compare against the last known value, even across an incomplete update."""
    baseline=previous[0]["fields"]
    differences=[]
    if baseline["event_at"]!=fields["event_at"]:
        differences.append("下单时间 "+baseline["event_at"]+" → "+fields["event_at"])
    if baseline["through"]>fields["through"]:
        differences.append("退款统计截止提前 "+baseline["through"]+" → "+fields["through"])
    lines={}
    for rev in previous:  # newest first
        for old in rev["fields"]["lines"]:
            known=lines.setdefault(old["line"],{})
            for name,value in old.items():
                if value is not None:known.setdefault(name,value)
    current={x["line"]:x for x in fields["lines"]}
    if fields["complete"] and not lines.keys()<=current.keys():
        raise Problem("原订单有商品行缺失。请沿用原行填退货与取消。若款色或行号有误，请先撤销再重记。",409)
    for key,now in current.items():
        old=lines.get(key)
        if not old:continue
        if old["product"]!=now["product"]:
            raise Problem("已知订单行不能换款。若款色或行号有误，请先撤销再重记。",409)
        for name,label in (("quantity","下单数"),("returns","累计退款件数"),("cancelled","累计取消件数"),
                           ("paid_fen","实付元"),("refunded_fen","累计退款元")):
            last=old.get(name)
            value=now[name]
            if last is None or value==last:continue
            if value is None:
                if not fields["complete"]:continue
                raise Problem("原订单已有金额。请补齐实付和累计退款，或将明细标为待查。",409)
            if name in ("returns","cancelled","refunded_fen") and value>last:continue
            if name=="paid_fen" and value<last and now["cancelled"]>old["cancelled"]:continue
            if name.endswith("_fen"):last,value=f"{last/100:.2f}",f"{value/100:.2f}"
            differences.append(f"{key} {label} {last} → {value}")
    return differences


def record(pid,post_id,raw):
    general={"op","post_version","confirmed","record_id","version"}
    action=pick(raw.get("op"),("add","update","void","preview_correction","correct"),"登记动作")
    correcting=action in ("preview_correction","correct")
    with conn(True) as db:
        p=_post(pid,post_id,raw,db)
        adjustment=None
        if correcting:
            if p["channel"]!="shop":
                raise Problem("仅订单明细支持这项累计更正。")
            general=general|{"reason","token"}
        allowed=({"step","consent"} if p["channel"]=="store" else {"lines","complete","through"})
        j._keys(raw,general if action=="void" else general|{"event_at","alias","source_known"}|allowed)
        terms=one("journal_terms",post_id,db,False)
        if not terms or terms["project"]!=pid:
            raise Problem("请先约定这条作品的统计范围。")
        old=None
        if action!="add":
            old=one("journal_bill",raw.get("record_id",""),db)
            if (old["project"]!=pid or old["post_id"]!=post_id or not old["active"]
                    or type(raw.get("version"))!=int or old["version"]!=raw["version"]):
                raise Problem("请刷新后核对这条业务的最新版本。",409)
        elif "version" in raw or "record_id" in raw:
            raise Problem("新记录不应带旧编号。")
        if action=="void":
            fields=old["fields"]
        else:
            fields=_values(raw,p,terms)
            if old and old["fields"]["alias"] and old["fields"]["alias"]!=fields["alias"]:
                raise Problem("不能将原记录改归他人或另一笔订单。请撤销后再登记。",409)
            if old and old["fields"]==fields and old["post_version"]==p["version"] and not correcting:
                return dict(record=old,duplicate=True)
            if old and p["channel"]=="shop":
                prior=[old]+[x["previous"] for x in many("journal_bill_history",pid,db)
                            if x["previous"]["id"]==old["id"]]
                differences=_revision(prior,fields)
                if differences and not correcting:
                    raise Problem("累计记录可能倒退或原订单变动。"+differences[0]+"。请核实后选择更正原因，再确认差异。",409)
                if correcting:
                    if not fields["complete"] or not differences:
                        raise Problem("请用完整整单明细更正。若是正常补录，不必选择更正原因。")
                    kind=pick(raw.get("reason"),ADJUSTMENTS,"更正原因")
                    adjustment=dict(reason=ADJUSTMENTS[kind],differences=differences)
                    token=j._digest([pid,p["id"],p["version"],old["id"],old["version"],fields,adjustment])
                    if action=="preview_correction":
                        return dict(preview=adjustment,token=token)
                    if raw.get("token")!=token:
                        raise Problem("明细或更正内容有变化。请重新比较。",409)
            for row in many("journal_bill",pid,db):
                if row["post_id"]!=post_id or not row["active"]:continue
                if old and old["id"]==row["id"]:continue
                if row["fields"]==fields:
                    if old:raise Problem("该记录会与已有明细重复。",409)
                    return dict(record=row,duplicate=True)
                if p["channel"]=="shop" and fields["alias"] and row["fields"]["alias"]==fields["alias"]:
                    raise Problem("这笔订单已登记。请从原记录更新退款或补齐明细。",409)
        if old:save("journal_bill_history",dict(id=uid(),project=pid,previous=old),db)
        row=save("journal_bill",dict(id=old["id"] if old else uid(),project=pid,post_id=post_id,
                 fields=fields,version=old["version"]+1 if old else 1,active=action!="void",
                 post_version=p["version"],channel=p["channel"],demo=p["demo"],
                 adjustment=adjustment),db)
        return dict(record=row,duplicate=False)


def _result(post,entries):
    status=[x for x in entries if x["active"]]
    pending=sum(bool(x["reason"]) for x in status)
    verified=[x["fields"] for x in status if not x["reason"]]
    base=dict(post_id=post["id"],channel=post["channel"],pending=pending,recorded=len(status))
    if post["channel"]=="store":
        totals={k:len({x["alias"] for x in verified if x["step"]==k}) for k in STEPS}
        return dict(**base,counts=totals if verified else None)
    def net(rows):
        if not rows:return None
        orders,units,fen=0,0,0
        for values in rows:
            owned=[x for x in values["lines"] if x["product"]==post["main_product"]]
            quantity=sum(x["kept"] for x in owned)
            orders+=int(quantity>0)
            units+=quantity
            for x in owned:
                if x["paid_fen"] is None:fen=None
                if fen is not None:fen+=x["paid_fen"]-x["refunded_fen"]
        return dict(checked=len(rows),orders=orders,units=units,fen=fen)
    final=[x for x in verified if x["through"]>=x["refund_due"]]
    tentative=[x for x in verified if x["through"]<x["refund_due"]]
    return dict(**base,final=net(final),tentative=net(tentative))


def read(pid):
    with conn() as db:
        db.execute("BEGIN")
        demo=j._scope(pid,db)
        posts={p["id"]:p for p in many("journal_post",pid,db) if p["demo"]==demo}
        terms={v["id"]:v for v in many("journal_terms",pid,db)}
        events=[row for row in many("journal_bill",pid,db) if row["demo"]==demo and row["post_id"] in posts]
        claims=defaultdict(set)
        assigned=defaultdict(list)
        for row in events:
            p=posts[row["post_id"]]
            f=row["fields"]
            # Aliases belong to this project, not a single platform. The same
            # order cannot be credited twice just because the channels differ.
            if row["active"] and p["active"] and f["alias"] and f["in_period"]:
                claims[p["channel"],f["alias"]].add(p["id"])
        def disputed(p,alias):
            period=terms[p["id"]]
            for other in claims[p["channel"],alias]:
                if other==p["id"]:continue
                # The same person can validly return in a later, non-overlapping
                # measurement period. Orders, by contrast, are always unique.
                if (p["channel"]=="shop" or period["from_at"]<terms[other]["until"]
                       and terms[other]["from_at"]<period["until"]):return True
            return False
        for row in events:
            p=posts[row["post_id"]]
            f=row["fields"]
            note=""
            if not row["active"] or not p["active"]:note="已撤销"
            elif not f["in_period"]:note="不在约定归属期"
            elif not f["alias"]:note="许可或来源未核，归属未知"
            elif not p["external_id"] and not demo:note="待补作品号并重新核对归属"
            elif p["version"]!=row["post_version"]:note="投稿已变化，待重新核对"
            elif disputed(p,f["alias"]):note="多条作品认领，待核归属"
            elif p["channel"]=="shop" and not f["complete"]:note="整单明细不全"
            row["reason"]=note
            assigned[p["id"]].append(row)
        accounts=[_result(posts[key],assigned[key]) for key in terms if key in posts]
        return dict(terms=terms,rows=events,totals=accounts,demo=demo,stages=STEPS,
                    conditions=CONDITIONS,correction_reasons=ADJUSTMENTS)

