"""Additional tests for the shareable edition. Only the test database and synthetic diagrams."""
import pytest
from datetime import date,timedelta
from studio import core,examples,drafting,notebook,release,account_routes,media

@pytest.fixture
def lab(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'demo-lesson.sqlite3')
    for mod in (core,media,examples):
        for label,sub in [('MEDIA','media'),('TEMP','tmp')]:
            dst=tmp_path/sub
            dst.mkdir(exist_ok=True)
            if hasattr(mod,label):monkeypatch.setattr(mod,label,dst)
    core.setup()
    p=examples.prepare('apparel',{'key':'try-lesson'})
    yield p

def test_newbie_demo_is_reopenable_and_three_yes_one_no(lab):
    assert lab['demo'] and examples.prepare('apparel',{'key':'try-lesson'})['id']==lab['id']
    a=account_routes.state(lab['id'])
    assert len(a['proofs'])==6
    assert [v['coverage']['ready'] for v in a['entries']]==[True,True,True,False]
    got=[]
    for i,e in enumerate(a['entries']):
        args=dict(method='rule',version=e['version'])
        if i==3:
            with pytest.raises(core.Problem,match='光线对照'):
                drafting.build(lab['id'],e['id'],args)
        else:
            d=drafting.build(lab['id'],e['id'],args)
            assert not d['block'],d['block']
            assert '练习室' not in d['fields']['tags']
            got.append(d['lines'][1])
    assert '勒手' not in got[0] and '上方' in got[0] and '勒手' in got[1] and '顺光' in got[2]

def test_new_question_preserves_original_while_allowing_corrected_schedules(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'origin.sqlite3');core.setup()
    p=core.save('project',notebook.profile(dict(name='试验',industry='apparel'),demo=True))
    pid=p['id']
    source=notebook.save_entry(pid,dict(question='抬手时袖口在哪儿？',topic='try',no_pitch=True))
    body=dict(topic='details',time='08:00',origin_id=source['id'],origin_version=source['version'])
    with pytest.raises(core.Problem):notebook.save_entry(pid,body)
    x=notebook.save_entry(pid,{**body,'change_ok':True,'origin_summary':{'question':'篡改'}})
    assert x['no_pitch'] and x['origin_summary']['question']==source['question']
    notebook.save_entry(pid,dict(question='现在改成普通展示',version=1),source['id'])
    edited=notebook.save_entry(pid,dict(time='10:00',version=1),x['id'])
    assert edited['origin_summary']['question']==source['question'] and edited['origin_version']==1
    with pytest.raises(core.Problem,match='变动'):
        notebook.save_entry(pid,{**body,'change_ok':True,'time':'11:00'})
    account_routes.archive(pid,source['id'],dict(version=2,confirmed=True))
    assert core.one('entry',x['id'])['origin_summary']['question']==source['question']

def test_overlap_is_measured_in_used_footage_and_each_other_version_counts_once():
    seg={'kind':'video','source_in':0,'source_out':8,'frames':90,'sha256':'A'}
    def other(*segments):return {'segments':list(segments)}
    img={**seg,'kind':'image','sha256':'B'}
    held={**seg,'source_out':2,'sha256':'C'}
    counted=release.usage_summary([seg,img,held],[other(seg,seg,img),other({**seg,'source_in':3}),other({**seg,'source_in':2.98}),other(img)])
    assert counted==[{'reuse':2,'hold':0},{'reuse':2,'hold':0},{'reuse':0,'hold':1}]
