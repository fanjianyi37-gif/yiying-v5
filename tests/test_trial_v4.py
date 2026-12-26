"""Regression checks for the irreversible steps a new trial user might take."""
import pytest
from test_detail_desk_v4 import client,configure,request,file,state,sign_movie,log
from studio import detail_desk as d

def send(f,kind):
    return dict(film=f['id'],receipt=f['receipt'],point=.45,reason=kind)

@pytest.mark.parametrize('topic',('hem','collar'))
def test_fixed_example_cannot_be_retired_for_an_impossible_change(tmp_path,monkeypatch,topic):
    configure(monkeypatch,tmp_path)
    with client() as web:
        p=web.get('/api/detail').json()['case']
        pid=p['id']
        initial=request(web,pid,'change',p['rev'],action='batch')['case']
        x=request(web,pid,'make',initial['rev'],topic=topic,checked=True);f=x['movies'][0]
        q=request(web,pid,'review',x['case']['rev'],**sign_movie(f))['case']
        for kind in ('claim','source'):
            assert kind not in f['fixes']
            request(web,pid,'return',q['rev'],409,**send(f,kind))
        assert state(web,pid)['case']['rev']==q['rev'] and file(web,pid,f).status_code==200
        log('固定演示不会误退',题目=topic,原包仍可取=True,可退回=list(f['fixes']))
        r=request(web,pid,'return',q['rev'],**send(f,'wait'))['case']
        request(web,pid,'make',r['rev'],409,topic=topic,checked=True)
        r=request(web,pid,'change',r['rev'],action='style',role=topic,options={**r['prefs'][topic],'wait':3})['case']
        y=request(web,pid,'make',r['rev'],topic=topic,checked=True)
        child=y['movies'][0]
        assert child['proof']['frames']==72 and child['parent']['id']==f['id'] and not child['reviewed']
        assert 'wait' not in child['fixes']
        request(web,pid,'return',y['case']['rev'],409,**send(child,'wait'))
        request(web,pid,'review',y['case']['rev'],**sign_movie(child))
        assert file(web,pid,child).status_code==200 and file(web,pid,f).status_code==409
        log('延长到三秒再验片',题目=topic,原帧=f['proof']['frames'],新帧=child['proof']['frames'],不接受变短=True)

def test_same_draft_multiple_exports_invalidate_together(tmp_path,monkeypatch):
    configure(monkeypatch,tmp_path)
    with client() as web:
        p=web.get('/api/detail').json()['case']
        pid=p['id']
        q=request(web,pid,'change',p['rev'],action='batch')['case']
        q=request(web,pid,'change',q['rev'],action='supplement',role='cuff')['case']
        items=[]
        for i in (1,2):
            result=request(web,pid,'make',q['rev'],topic='cuff',checked=True)
            f=next(k for k in result['movies'] if k['id']==result['made'])
            assert 'source' in f['fixes'] and 'claim' not in f['fixes']
            q=request(web,pid,'review',result['case']['rev'],**sign_movie(f))['case']
            items.append(f)
        assert all(file(web,pid,m).status_code==200 for m in items)
        r=request(web,pid,'return',q['rev'],**send(items[1],'source'))['case']
        assert all(file(web,pid,m).status_code==409 for m in items)
        request(web,pid,'return',r['rev'],409,**send(items[0],'format'))
        r=request(web,pid,'change',r['rev'],action='supplement',role='cuff',long=True)['case']
        x=request(web,pid,'make',r['rev'],topic='cuff',checked=True)
        new=x['movies'][0]
        assert new['parent']['id']==items[1]['id']
        request(web,pid,'review',x['case']['rev'],**sign_movie(new))
        assert file(web,pid,new).status_code==200 and all(file(web,pid,m).status_code==409 for m in items)
        log('同稿重出后退回',同稿两个旧包='409',新包=200)

@pytest.mark.parametrize('account,hour,expect', [
    ({'demo':True},'19:30','演示排期'),({'sample':True},'23:30','演示排期'),
    ({},'19:30','已到或已过'),({},'20:00','已到或已过'),({},'20:01','使用前请再核对日期')])
def test_publication_does_not_claim_scheduling_or_recommend_past_times(monkeypatch,account,hour,expect):
    from studio import render
    monkeypatch.setattr(render,'now',lambda:'2026-12-21T20:00:40')
    plan=dict(date='2026-12-21',time=hour,title='领口',caption='观察',keywords='衬衫',tags='#衬衫')
    text=render.publication(plan,account)
    assert expect in text and '未预约发布' in text and plan['date']+' '+hour in text
    assert '建议发布时刻' not in text
