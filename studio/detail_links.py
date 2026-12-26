"""Optional read-only reference from a detail project to its account and SKU.
No original account plan, approvals, post or statistics can be written through this layer.
"""
import re
from .core import Problem,conn,many,one,uid,txt
from .evidence import norm

def from_rows(p,item):
    if (not p or p.get('entity')!='account' or p.get('industry')!='apparel' or p.get('preparing')
        or not item or item['project']!=p['id']):raise Problem('找不到这个服饰账号下的款色，请换一件。',409)
    return dict(account=p['id'],product=item['id'],practice=p['demo'],account_version=p['version'],
                product_version=item['version'],account_name=p['name'],name=item['name'],number=item['sku'],
                color=item['color'],audience=p.get('audience',''))

def catalog():
    with conn() as db:
        db.execute('BEGIN')
        return [from_rows(p,it) for p in many('project',c=db)
                if p.get('entity')=='account' and p.get('industry')=='apparel' and not p.get('preparing')
                for it in many('product',p['id'],db)]

def current(ref,db=None):
    if not isinstance(ref,dict):raise Problem('请在账号中选择已有款色。')
    if db is None:
        with conn() as c:
            c.execute('BEGIN')
            return current(ref,c)
    acc=one('project',ref.get('account',''),db,False)
    it=one('product',ref.get('product',''),db,False)
    return from_rows(acc,it),acc

def bind(p,ref,db):
    canonical,acc=current(ref,db)
    if any(type(ref.get(key)) is not int or ref.get(key)!=canonical[key] for key in ('account_version','product_version')):
        raise Problem('关联账号或款色已更新，请刷新页面。',409)
    if 'link' in p:
        if any(p['link'].get(k)!=canonical[k] for k in ('account','product','practice','name','number','color')):
            raise Problem('款色身份已改变，请新建项目，原来的镜头不会自动沿用。',409)
    p.update(link=canonical,name=canonical['name'],sku=canonical['number']+' · '+canonical['color'],
            audience=canonical['audience'],purpose_id=uid())
    p.pop('suggestions',None)
    if p.get('illustration'):p['notice']='三维示意 · 非实物试穿'
    elif canonical['practice']:p['notice']='练习项目 · 非实物结论'

def problem(p):
    if 'link' not in p:return ''
    try:
        ref,_=current(p['link'])
        return '' if ref==p['link'] else '关联账号或款色已更新，先核对新版本。'
    except Problem as exc:return str(exc)

def check(p,words=()):
    if 'link' not in p:return
    linked,account=current(p['link'])
    if linked!=p['link']:raise Problem('关联账号或款色已更新，请重新核对。',409)
    forbidden=[norm(x) for x in re.split(r'[、，,；;\n]',account.get('avoid','')) if norm(x)]
    for item in words:
        if not item:continue
        for word in forbidden:
            if word in norm(item):raise Problem('出现账号禁用词「'+word+'」。请换开头或用途。若仍冲突，把这题留空。',409)

