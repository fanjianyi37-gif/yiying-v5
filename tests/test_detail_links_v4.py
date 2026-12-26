"""Offline contract tests for account-linked detail work and version-bound returns.

Use the synthetic 01/04/06 files through the ordinary upload route. No platform, GPU
or live model. SQLite triggers record every write outside the two detail record kinds.
"""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import shutil
import threading
import zipfile

import pytest

from studio import core, detail_desk as d, detail_links as links, notebook
from test_detail_desk_v4 import (client, configure, request, state, file,
                                upload, sign_source, sign_movie, log)


def guarded_snapshot():
    with core.conn() as db:
        return db.execute("SELECT kind,id,project,value FROM records "
                          "WHERE kind NOT IN ('detailcase','detailfilm') ORDER BY kind,id").fetchall()


def writes():
    with core.conn() as db:
        return db.execute('SELECT action,kind,id FROM observed').fetchall()


def watch():
    with core.conn(True) as db:
        db.execute('CREATE TABLE observed(action TEXT,kind TEXT,id TEXT)')
        for op in ['INSERT', 'UPDATE','DELETE']:
            row = 'OLD' if op == 'DELETE' else 'NEW'
            db.execute(f"""CREATE TRIGGER track_{op} AFTER {op} ON records
                WHEN {row}.kind NOT IN ('detailcase','detailfilm')
                BEGIN INSERT INTO observed VALUES ('{op}',{row}.kind,{row}.id); END""")
            for table in ('meta', 'cache'):
                db.execute(f"""CREATE TRIGGER track_{table}_{op} AFTER {op} ON {table}
                    BEGIN INSERT INTO observed VALUES ('{op}','{table}',{row}.key); END""")


def seed():
    ids=[]
    for name,demo in [('甲店',False),('乙店',False),('练习门店',True)]:
        p=core.save('project',notebook.profile(dict(industry='apparel', name=name, ban_sales=True,
                audience='通勤顾客测试标签',avoid='下单、保价'),demo=demo))
        with core.conn(True) as db:
            it=notebook.new_product(p['id'],dict(name='衬衫',sku='A01',color='雾蓝',price='290元'),db)
            other=notebook.new_product(p['id'],dict(name='衬衫',sku='A01',color='米白'),db)
        ids.append((p['id'],it['id'],other['id']))
    food=core.save('project',notebook.profile(dict(industry='food',name='餐食示例')))
    for k in ('plan','proof','entry','candidate','approval','render','handoff','job',
              'journal_post','journal_obs','journal_blob','journal_change','metric'):
        core.save(k,dict(id=core.uid(),project=ids[0][0],purpose='隔离库占位，不能改写'))
    return ids,food['id']


def current_ref(acc,it):
    return next(item for item in links.catalog() if item['account']==acc and item['product']==it)


def new(web, ref, **other):
    return web.post('/api/detail/new',json=dict(mode='shop',link=ref,**other))


def change_fixture(web, kind, acc, it, **patch):
    # Only direct, deliberate fixture edits are excluded. Any ambient detail write is a failure.
    assert writes()==[]
    ref=current_ref(acc,it)
    if kind=='project':
        response=web.put(f'/api/accounts/{acc}',json=dict(version=ref['account_version'],**patch))
        key=acc
    else:
        response=web.put(f'/api/accounts/{acc}/products/{it}',json=dict(version=ref['product_version'],**patch))
        key=it
    assert response.status_code==200,response.text
    assert writes()==[('UPDATE',kind,key)]
    with core.conn(True) as db:db.execute('DELETE FROM observed')
    return current_ref(acc,it)


@pytest.fixture(scope='module')
def linked_baseline(tmp_path_factory):
    tmp=tmp_path_factory.mktemp('detail-link')
    with pytest.MonkeyPatch.context() as isolated, client() as web:
        configure(isolated,tmp)
        ids,food=seed()
        watch()
        before=guarded_snapshot()
        ref=current_ref(*ids[0][:2])
        response=new(web,ref,name='伪造款名',sku='错款',audience='伪造受众')
        assert response.status_code==200,response.text
        p=response.json()['case']
        assert p['sku']=='A01 · 雾蓝' and p['name']=='衬衫' and p['audience']=='通勤顾客测试标签'
        assert p['link']==ref
        pid=p['id']
        p=request(web,pid,'change',p['rev'],action='batch')['case']
        for role,sample in [('whole','01.mp4'),('cuff','04.mp4')]:
            x=upload(web,pid,p['rev'],role,sample)
            p=x['case']
            assert p['illustration'] and '三维' in p['notice']
            p=request(web,pid,'change',p['rev'],**sign_source(p['slots'][role]))['case']
        result=request(web,pid,'make',p['rev'],topic='cuff',checked=True)
        f=result['movies'][0]
        assert '三维' in f['caption'] and '不作购买依据' in f['caption']
        request(web,pid,'review',result['case']['rev'],**sign_movie(f))
        package=file(web,pid,f)
        assert package.status_code==200
        with zipfile.ZipFile(io.BytesIO(package.content)) as z:
            assert z.testzip() is None
            assert '三维' in z.read(d.FILES['copy']).decode()
            assert '三维' in json.loads(z.read(d.FILES['plan']))['notice']
        assert guarded_snapshot()==before and writes()==[]
        log('关联基准', 原账号等非细节记录数=len(before), 非细节写入=len(writes()), 来源='01、04三维示意',
            结果='真实转码、合成、模拟签收和ZIP校验通过',声明=p['notice'],片号=f['id'],摘要=f['receipt'])
    checked=[]
    yield tmp,ids,food,pid,checked
    log('隔离库逐例核查', 检查次数=len(checked), 非细节意外写入总次数=sum(checked),
        范围='除detailcase和detailfilm以外的records记录以及meta和cache表')


@pytest.fixture
def linked(tmp_path,monkeypatch,linked_baseline):
    tmp,ids,food,pid,checked=linked_baseline
    shutil.copytree(tmp,tmp_path,dirs_exist_ok=True)
    configure(monkeypatch,tmp_path)
    with client() as web:
        x=state(web,pid)
        yield web,ids,food,pid,x['case'],x['movies'][0]
        checked.append(len(writes()))
        assert writes()==[], '细节工作台不应写入原账号、计划、发布、复盘或任务记录'


def back(f,reason='opening'):
    return dict(film=f['id'],receipt=f['receipt'],point=.45,reason=reason,note='隔离用例，只核本题')


def test_cross_identity_and_forgeries(linked):
    web,ids,food,pid,p,f=linked
    ref=p['link']
    attempts=[dict(ref,account=ids[1][0]),dict(ref,product=ids[1][1]),dict(ref,account=food),
              dict(ref,account=core.uid()),dict(ref,product=core.uid()),
              dict(ref,account_version=99),dict(ref,product_version=7)]
    for forged in attempts:
        response=new(web,forged)
        assert response.status_code==409,(forged,response.text)
    assert new(web,ref,demo=True).status_code==409
    x=new(web,dict(ref,practice=True,account_name='伪造账户',name='外套',number='B02',color='橘红'))
    assert x.status_code in (200,409)
    if x.status_code==200:assert x.json()['case']['link']==ref
    assert len(links.catalog())==6
    log('冒用与错账户', 拒绝组合数=len(attempts)+1, 伪造款色会被拒绝或还原=True)


@pytest.mark.parametrize('field',['account_version','product_version'])
def test_link_booleans_are_not_versions(linked,field):
    web,ids,food,pid,p,f=linked
    response=new(web,dict(p['link'],**{field:True}))
    log('布尔值冒用版本', 字段=field, 状态=response.status_code)
    assert response.status_code in (400,409)


@pytest.mark.parametrize('kind', ['project','product'])
def test_same_identity_refresh_preserves_shots_but_requires_a_new_movie(linked,kind):
    web,ids,food,pid,p,f=linked
    acc,it,other=ids[0]
    ref=change_fixture(web,kind,acc,it,**({'audience':'初次挑选的顾客'} if kind=='project' else {'facts':'已补核纽扣信息'}))
    x=state(web,pid)
    assert x['link_issue'] and not x['movies'][0]['valid']
    assert file(web,pid,f).status_code==409
    request(web,pid,'make',p['rev'],409,topic='cuff',checked=True)
    for invalid in (p['link'],current_ref(acc,other),current_ref(*ids[1][:2])):
        request(web,pid,'change',p['rev'],409,action='refresh_link',link=invalid)
    result=request(web,pid,'change',p['rev'],action='refresh_link',link=ref)
    q=result['case']
    flags={k:v['checked'] for k,v in q['slots'].items()}
    assert not result['movies'][0]['valid'] and file(web,pid,f).status_code==409
    res=web.post(f'/api/detail/{pid}/make',json=dict(rev=q['rev'],topic='cuff',checked=True))
    log('确认同款新资料', 改动=kind, 原镜头核准状态=flags, 重新制作=res.status_code)
    assert res.status_code==200 and all(flags.values())
    y=res.json()
    assert y['movies'][0]['valid'] and not y['movies'][0]['reviewed']
    assert file(web,pid,y['movies'][0]).status_code==409
    assert file(web,pid,f).status_code==409


@pytest.mark.parametrize('change',[{'color':'橘红'},{'sku':'B99'},{'name':'大衣'}])
def test_mutated_sku_needs_a_new_case(linked,change):
    web,ids,food,pid,p,f=linked
    ref=change_fixture(web,'product',*ids[0][:2],**change)
    request(web,pid,'change',p['rev'],409,action='refresh_link',link=ref)
    request(web,pid,'review',p['rev'],409,**sign_movie(f))
    assert file(web,pid,f).status_code==409
    x=new(web,ref)
    assert x.status_code==200 and not x.json()['case']['slots']
    log('款色身份变动', 字段=list(change), 沿用旧片=409, 新项目空镜头=True)


def test_practice_refresh_keeps_illustration_notice(linked):
    web,ids,food,pid,p,f=linked
    ref=current_ref(*ids[2][:2])
    y=new(web,ref).json()['case']
    x=upload(web,y['id'],y['rev'],'cuff','06.mp4')['case']
    assert x['illustration'] and '三维' in x['notice']
    ref=change_fixture(web,'project',*ids[2][:2],audience='初次来店')
    result=request(web,x['id'],'change',x['rev'],action='refresh_link',link=ref)
    notice=result['case']['notice']
    log('练习账号刷新三维06', 声明=notice)
    assert '三维' in notice


@pytest.mark.parametrize('reason',list(d.FIXES))
def test_returned_film_neither_downloadable_nor_repeatable_unchanged(linked,reason):
    web,ids,food,pid,p,f=linked
    returned=request(web,pid,'return',p['rev'],**back(f,reason))
    q=returned['case']
    movie=returned['movies'][0]
    assert movie['rework']['kind']==reason and not movie['valid'] and not movie['reviewed']
    assert all(file(web,pid,f,key).status_code==409 for key in d.FILES)
    request(web,pid,'review',q['rev'],409,**sign_movie(f))
    request(web,pid,'return',q['rev'],409,**back(f))
    request(web,pid,'make',q['rev'],409,topic='cuff',checked=True)
    assert len(state(web,pid)['movies'])==1
    log('直接退修', 原因=reason, 原六类文件均拒绝=True, 原样重出=409)


@pytest.mark.parametrize('strategy',['toggle','reapprove','irrelevant'])
def test_returned_opening_requires_actual_change(linked,strategy):
    web,ids,food,pid,p,f=linked
    q=request(web,pid,'return',p['rev'],**back(f))['case']
    if strategy=='toggle':
        for hook in (1,0):
            q=request(web,pid,'change',q['rev'],action='style',role='cuff',
                      options={**p['prefs']['cuff'],'hook':hook})['case']
    elif strategy=='reapprove':
        q=request(web,pid,'change',q['rev'],**sign_source(p['slots']['cuff']))['case']
    else:
        q=request(web,pid,'change',q['rev'],action='style',role='cuff',
                 options={**p['prefs']['cuff'],'skin':'sage'})['case']
    res=web.post(f'/api/detail/{pid}/make',json=dict(rev=q['rev'],topic='cuff',checked=True))
    identical=res.status_code==200 and res.json()['movies'][0]['receipt']==f['receipt']
    log('开头退修后未改开头', 操作=strategy, 重出=res.status_code, 与旧成片完全相同=identical)
    assert res.status_code==409


@pytest.mark.parametrize('kind',['project','product'])
def test_removed_reference_blocks_old_movie_and_new_production(linked,kind):
    web,ids,food,pid,p,f=linked
    key=ids[0][0 if kind=='project' else 1]
    core.remove(kind,key)
    assert writes()==[('DELETE',kind,key)]
    with core.conn(True) as db:db.execute('DELETE FROM observed')
    x=state(web,pid)
    assert x['link_issue'] and not x['movies'][0]['valid']
    request(web,pid,'review',p['rev'],409,**sign_movie(f))
    request(web,pid,'make',p['rev'],409,topic='cuff',checked=True)
    request(web,pid,'coach',p['rev'],409)
    assert file(web,pid,f).status_code==409
    log('隔离删除关联', 类别=kind, 旧片和新制作及编导均拒绝=True)


@pytest.mark.parametrize('word',['四 个 孔','现在数一数','袖口放大','不作购买依据','商品答疑'])
def test_account_avoid_reaches_answer_timer_caption_notice_and_stage(linked,word):
    web,ids,food,pid,p,f=linked
    ref=change_fixture(web,'project',*ids[0][:2],avoid='无关词，'+word+'；未使用')
    q=request(web,pid,'change',p['rev'],action='refresh_link',link=ref)
    s=next(k for k in q['scripts'] if k['key']=='cuff')
    assert '禁用词' in s['issue']
    failure=request(web,pid,'make',q['case']['rev'],409,topic='cuff',checked=True)
    assert '禁用词' in failure['error']
    assert file(web,pid,f).status_code==409
    log('禁词从账号传到成片', 禁词=word, 状态=409)


def test_return_checks_project_movie_receipt_reason_and_time(linked):
    web,ids,food,pid,p,f=linked
    for patch,code in [({'film':core.uid()},404),({'receipt':'错片'},409),({'point':-1},400),
                        ({'point':f['duration']+1},400),({'reason':'other'},400),({'point':True},400)]:
        request(web,pid,'return',p['rev'],code,**dict(back(f),**patch))
    other=new(web,current_ref(*ids[1][:2])).json()['case']
    request(web,other['id'],'return',other['rev'],409,**back(f))
    assert state(web,pid)['case']['rev']==p['rev'] and file(web,pid,f).status_code==200
    log('退修参数校验', 错片等拒绝数=7, 误操作不改变旧片=True)


@pytest.mark.parametrize('reason',['wait','format','source'])
def test_reapproving_same_clip_is_not_a_remedy(linked,reason):
    web,ids,food,pid,p,f=linked
    x=request(web,pid,'return',p['rev'],**back(f,reason))['case']
    y=request(web,pid,'change',x['rev'],**sign_source(x['slots']['cuff']))['case']
    res=web.post(f'/api/detail/{pid}/make',json=dict(rev=y['rev'],topic='cuff',checked=True))
    log('退修后原样重签', 类别=reason, 重出=res.status_code,
        与原片逐字节相同=res.status_code==200 and res.json()['movies'][0]['receipt']==f['receipt'])
    assert res.status_code==409


@pytest.mark.parametrize('reason', list(d.FIXES))
def test_corrected_return_creates_unsigned_child_without_releasing_parent(linked,reason):
    web,ids,food,pid,p,f=linked
    q=request(web,pid,'return',p['rev'],**back(f,reason))['case']
    if reason=='claim':
        assert not q['slots']['cuff']['checked']
        q=request(web,pid,'change',q['rev'],**sign_source(q['slots']['cuff']))['case']
    elif reason=='source':
        q=upload(web,pid,q['rev'],'cuff','06.mp4')['case']
        a=q['slots']['cuff']
        q=request(web,pid,'change',q['rev'],**dict(sign_source(a),end=a['frames']/d.FPS,
                  rect=[.418,.488,.116,.077]))['case']
    else:
        options={'opening':dict(hook=1),'format':dict(skin='sage'),'wait':dict(wait=3)}[reason]
        q=request(web,pid,'change',q['rev'],action='style',role='cuff',
                  options={**q['prefs']['cuff'],**options})['case']
    result=request(web,pid,'make',q['rev'],topic='cuff',checked=True)
    movie=result['movies'][0]
    assert movie['parent']['id']==f['id'] and movie['parent']['kind']==reason
    assert movie['rank']==f['rank']+1 and movie['valid'] and not movie['reviewed']
    assert file(web,pid,movie).status_code==409
    assert '三维' in movie['caption']
    if reason!='claim':assert movie['receipt']!=f['receipt']
    if reason=='wait':assert movie['wait']==3 and movie['proof']['frames']==72
    request(web,pid,'review',result['case']['rev'],**sign_movie(movie))
    assert file(web,pid,movie).status_code==200 and file(web,pid,f).status_code==409
    log('实改后重剪', 原因=reason, 版本=movie['rank'], 留时=movie['wait'],
        交接前新包=409, 重新签收后新包=200, 旧包=409, 影片摘要相同=movie['receipt']==f['receipt'])


def test_inflight_unchanged_render_cannot_cancel_a_new_return(linked,monkeypatch):
    web,ids,food,pid,p,f=linked
    entered,resume=threading.Event(),threading.Event()
    original=d.run_film
    def gated(*args,**kwargs):
        value=original(*args,**kwargs)
        entered.set()
        assert resume.wait(30)
        return value
    monkeypatch.setattr(d,'run_film',gated)
    def background():
        with client() as other:
            return other.post(f'/api/detail/{pid}/make',json=dict(rev=p['rev'],topic='cuff',checked=True))
    with ThreadPoolExecutor(1) as pool:
        pending=pool.submit(background)
        try:
            assert entered.wait(60)
            request(web,pid,'return',p['rev'],**back(f))
        finally:resume.set()
        res=pending.result(timeout=40)
    x=state(web,pid)
    log('制作中退回同题', 在途制作=res.status_code, 余片=len(x['movies']), 退修保留='cuff' in x['case'].get('returns',{}))
    assert res.status_code==409 and len(x['movies'])==1 and 'cuff' in x['case']['returns']


def fake_coach(monkeypatch,run=None):
    monkeypatch.setattr(d.intelligence,'ready',lambda:True)
    def invoke(prompt,*args,**kwargs):
        assert all(x not in prompt for x in ('甲店','A01','通勤顾客测试标签','290元','雾蓝'))
        if run:run()
        return {k:dict(hook=1,why='用问题引导观众看清衣服细节') for k in d.TOPICS}
    monkeypatch.setattr(d.intelligence,'chat',invoke)


def test_local_coach_remains_optional_bound_to_project_and_manual(linked,monkeypatch):
    web,ids,food,pid,p,f=linked
    request(web,pid,'coach',p['rev'],409)
    fake_coach(monkeypatch)
    x=request(web,pid,'coach',p['rev'])
    q=x['case']
    assert q['prefs']==p['prefs'] and q['slots']==p['slots'] and x['movies'][0]['valid']
    assert file(web,pid,f).status_code==200
    request(web,pid,'change',q['rev'],409,action='use_suggestion',role='cuff',id=core.uid())
    y=request(web,pid,'change',q['rev'],action='use_suggestion',role='cuff',id=q['suggestions']['id'])
    assert y['case']['prefs']['cuff']['hook']==1 and y['case']['prefs']['hem']==p['prefs']['hem']
    assert not y['movies'][0]['valid'] and file(web,pid,f).status_code==409
    log('编导模拟候选', 无模型=409, 候选不改原稿=True, 伪造建议拒绝=True, 手动仅改袖口开头=True)


def test_coach_cannot_commit_after_account_change(linked,monkeypatch):
    web,ids,food,pid,p,f=linked
    def race():
        with client() as other:
            change_fixture(other,'project',*ids[0][:2],audience='已更改的受众')
    fake_coach(monkeypatch,race)
    request(web,pid,'coach',p['rev'],409)
    latest=state(web,pid)
    assert latest['link_issue'] and 'suggestions' not in latest['case']
    log('模拟编导过程中更新账号', 旧建议提交=409)


def test_coach_forbidden_opening_cannot_be_adopted(linked,monkeypatch):
    web,ids,food,pid,p,f=linked
    ref=change_fixture(web,'project',*ids[0][:2],avoid=d.topic_table(p)['cuff']['hooks'][1])
    q=request(web,pid,'change',p['rev'],action='refresh_link',link=ref)['case']
    fake_coach(monkeypatch)
    x=request(web,pid,'coach',q['rev'])['case']
    request(web,pid,'change',x['rev'],409,action='use_suggestion',role='cuff',id=x['suggestions']['id'])
    assert state(web,pid)['case']['prefs']==q['prefs']
    log('编导推荐禁用开头', 手动采用=409, 保留原稿=True)


@pytest.mark.parametrize('also_change_look', [False, True])
def test_adjusting_unused_handles_is_not_an_actual_source_change(linked,also_change_look):
    web,ids,food,pid,p,f=linked
    q=upload(web,pid,p['rev'],'cuff','06.mp4')['case']
    a=q['slots']['cuff']
    spec=dict(sign_source(a),end=a['frames']/d.FPS,rect=[.418,.488,.116,.077])
    q=request(web,pid,'change',q['rev'],**spec)['case']
    result=request(web,pid,'make',q['rev'],topic='cuff',checked=True)
    movie=result['movies'][0]
    q=request(web,pid,'return',result['case']['rev'],**back(movie,'source'))['case']
    # Trim one frame from each end of a longer source. The centered use remains identical.
    q=request(web,pid,'change',q['rev'],**dict(spec,start=1/d.FPS,end=(a['frames']-1)/d.FPS))['case']
    if also_change_look:
        q=request(web,pid,'change',q['rev'],action='style',role='cuff',
                  options={**q['prefs']['cuff'],'skin':'sage'})['case']
    resp=web.post(f'/api/detail/{pid}/make',json=dict(rev=q['rev'],topic='cuff',checked=True))
    identical=resp.status_code==200 and movie['receipt']==resp.json()['movies'][0]['receipt']
    log('只缩短未实际用到的原片首尾', 另换字幕风格=also_change_look, 状态=resp.status_code, 与退回影片相同=identical)
    assert resp.status_code==409


def test_withdrawn_shot_never_uses_a_linked_account_receipt(linked):
    web,ids,food,pid,p,f=linked
    x=request(web,pid,'change',p['rev'],action='uncheck',role='cuff')
    assert not x['movies'][0]['valid'] and not x['movies'][0]['reviewed']
    assert file(web,pid,f).status_code==409
    request(web,pid,'make',x['case']['rev'],409,topic='cuff',checked=True)
    y=request(web,pid,'change',x['case']['rev'],**sign_source(p['slots']['cuff']))
    assert not y['movies'][0]['valid'] and file(web,pid,f).status_code==409
    log('关联项目撤销镜头核准', 再确认同一原件后旧片仍拒绝=True)
