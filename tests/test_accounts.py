"""Account contracts. No production database, model calls, platform posts or licence grants."""
import itertools
import json
import hashlib
import pytest
from studio import core,catalog,notebook,examples,evidence,fact_terms,drafting,render

@pytest.fixture
def workspace(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'account-tests.sqlite3')
    core.setup()
    def make(ind="apparel"):
        return core.save("project",notebook.profile(dict(name="隔离空间",industry=ind,audience="认识店主的人"),demo=True))
    return make

def test_reject_unknown_sector(workspace):
    with pytest.raises(core.Problem):workspace("education")

@pytest.mark.parametrize('ind',list(catalog.INDUSTRIES))
def test_every_goal_split(ind):
    """All integer ratios of seven, each legal focus, no silent substitution."""
    p=dict(industry=ind)
    for share in itertools.product(range(8),repeat=3):
        if sum(share)!=7:continue
        counts=dict(zip(catalog.GOALS,share))
        for key,t in catalog.templates(p).items():
            if counts[t['goal']]==0:
                with pytest.raises(core.Problem):catalog.week_topics(p,counts,key)
                continue
            seq=catalog.week_topics(p,counts,key)
            assert seq[0]==key and len(seq)==7
            assert {g:sum(catalog.template(p,u)['goal']==g for u in seq) for g in counts}==counts

@pytest.mark.parametrize('ind',list(catalog.INDUSTRIES))
def test_week_rollback_and_no_sales(workspace,ind):
    p=workspace(ind);pid=p['id']
    wk=notebook.week(pid,dict(start="2027-04-01",no_pitch=True))
    assert all(x['audience']==p['audience'] and x['no_pitch'] and not drafting.closing(p,x) for x in wk)
    assert not any(notebook.coverage(p,x,[],{})['ready'] for x in wk)
    with pytest.raises(core.Problem):notebook.week(pid,dict(start='2027-03-28'))
    assert len(core.many('entry',pid))==7
    updated=notebook.save_entry(pid,dict(version=1,topic=wk[1]['topic']),wk[0]['id'])
    assert updated['no_pitch'] and updated['version']==2
    with pytest.raises(core.Problem):notebook.save_entry(pid,dict(version=1,topic=wk[2]['topic']),wk[0]['id'])

def test_ambiguous_prohibition_rejected(workspace):
    pid=workspace()['id']
    with pytest.raises(core.Problem):notebook.week(pid,dict(start='2027-04-01',no_pitch='false'))
    assert not core.many('entry',pid)

def test_column_identity_and_time_slots(workspace):
    p=workspace();pid=p['id'];other=workspace()['id']
    e=notebook.save_entry(pid,dict(topic='routine',date='2027-04-07'))
    a=notebook.save_entry(pid,dict(column='晨间开门',version=1),e['id'])
    assert e['column_id']==a['column_id']
    b=notebook.save_entry(pid,dict(column='新栏目',new_column=True,version=2),a['id'])
    assert a['column_id']!=b['column_id']
    with pytest.raises(core.Problem):notebook.save_entry(pid,dict(topic='routine',date=e['date']))
    assert notebook.save_entry(pid,dict(topic='routine',date=e['date'],time="17:54"))
    assert notebook.save_entry(other,dict(topic='routine',date=e['date']))
    with pytest.raises(core.Problem):notebook.save_entry(other,dict(version=3),b['id'])

def test_multi_item_pair_confirmation_and_scope(workspace):
    pid=workspace()['id']
    with core.conn(True) as db:
        a,b=[notebook.new_product(pid,dict(name=n,color=c,sku=c),db)['id'] for n,c in [('衬衫','蓝'),('长裤','米')]]
    with pytest.raises(core.Problem):notebook.save_entry(pid,dict(topic='pair',products=[a,b]))
    entry=notebook.save_entry(pid,dict(topic='pair',products=[a,b],pair_ok=True))
    assert [catalog.required_items('pair',entry['products'],i) for i in range(3)]==[[a],[b],[a,b]]
    with pytest.raises(core.Problem):notebook.save_entry(pid,dict(topic='pair',products=[b,a],version=1),entry['id'])

@pytest.mark.parametrize('brief',["非销售内容","别加导购","不要任何营销","不要推荐购买，不带货","不做促销","不加 CTA"])
def test_neutral_overrides_conversion(brief):
    e=dict(topic='try',goal='convert',channel='store',brief=brief)
    assert evidence.no_pitch(e) and drafting.closing(dict(industry='apparel'),e)==""
    assert drafting.closing(dict(industry='apparel'),dict(e,brief="",ending_lock=True,ending="谢谢你听。"))=="谢谢你听。"

@pytest.mark.parametrize('ind,fact,allowed,denied',[
    ('food','番茄切片','西红柿切成片','马铃薯切成片'),
    ('food','番茄炒蛋','西红柿炒鸡蛋','没有鸡蛋'),
    ('food','柜台在左手边','左侧','在右边'),
    ('factory','在护栏外参观','站在围栏外','走到护栏里'),
    ('factory','木板圆角','木料圆弧角','木板直角'),
    ('factory','卡尺量木板宽度','用游标尺量板宽','卡尺量木板厚度'),
    ('apparel','我在柜台旁','站在柜台旁','我原来当过设计师')])
def test_single_fact_guard(ind,fact,allowed,denied):
    assert not fact_terms.unproven(ind,allowed,fact)
    assert fact_terms.unproven(ind,denied,fact)

@pytest.mark.parametrize("text",[
"最后，核价前还要确认图纸和数量。请带上规格和数量，再确认报价条件。",
"点好后在右边的窗口取餐。有口味或忌口要求，点餐前请先确认。",
"我把窗边的木架移开，画下它的位置，再把前后两个位置记在本子上。",
"点好后在这个窗口取餐。有忌口，点餐前请先确认。"])
def test_readable_subtitle_breaks(text):
    lines=render.capcut_caption(text).splitlines()
    assert ''.join(lines)==text
    assert all(len(x.rstrip(render._PUNCT))>1 and x[0] not in render._PUNCT and render.font(30).getlength(x)<=450 for x in lines)
    assert all(left[-1]+right[0] not in ('口味','条件','木架','板宽','数量') for left,right in zip(lines,lines[1:]))

def test_interrupted_demo_can_be_reopened_without_deleting_data(workspace,monkeypatch):
    old=workspace();old.update(preparing=True,demo_key='apparel');core.save('project',old)
    def seed(ind,key,raw):
        new=workspace(ind);new.update(demo_key=key);return core.save('project',new)
    monkeypatch.setattr(examples,'_seed',seed)
    p=examples.prepare('apparel',{})
    assert p['id']!=old['id'] and core.one('project',old['id'])['preparing']
    assert examples.prepare('apparel',{})['id']==p['id']

@pytest.mark.parametrize('ind',list(catalog.INDUSTRIES))
def test_all_examples_bound_to_own_role(ind):
    inventory=json.loads((examples.PACK/'manifest.json').read_text())[ind]
    seen=set()
    assert len(inventory)==3*len(catalog.PACKS[ind])
    for row in inventory:
        assert row['fact'] and row['view'] and row['topic'] in catalog.PACKS[ind] and row['role'] in (0,1,2)
        assert hashlib.sha256((examples.PACK/row['file']).read_bytes()).hexdigest()==row['sha256']
        seen.add((row['topic'],row['role']))
    assert len(seen)==len(inventory)

