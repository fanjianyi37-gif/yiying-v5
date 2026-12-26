"""Offline adversarial acceptance tests for the own-source detail desk.

01 and 04 are *diagrams* uploaded through the own-source route, never customer material.
Every test starts at an independent copy of the same unreviewed, locally encoded artifact.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import contextmanager
import hashlib
import io
import json
import shutil
import threading
import zipfile

import cv2
from fastapi.testclient import TestClient
import numpy as np
import pytest

from studio import api, core, detail_desk as d, detail_film as film, media, sound

SAMPLE = {'whole': '01.mp4', 'cuff': '04.mp4'}
BOX = [.430, .56, .062, .045]
FPS = film.FPS


def log(name, **fields):
    print('验收 ' + json.dumps({'项目': name, **fields}, ensure_ascii=False), flush=True)


def configure(monkeypatch, tmp):
    for name, path in [('HOME', tmp), ('TEMP', tmp/'tmp'), ('OUTPUT', tmp/'out'),
                       ('STORE', tmp/'details'), ('DB', tmp/'lab.sqlite3')]:
        if name != 'DB':
            path.mkdir(parents=True, exist_ok=True)
        for mod in (api, core, d, sound, media):
            if hasattr(mod, name):
                monkeypatch.setattr(mod, name, path)
    monkeypatch.setattr(d, 'BUSY', {})
    monkeypatch.setattr(d, 'GUARD', threading.Lock())
    monkeypatch.setattr(d.intelligence, 'ready', lambda: False)
    monkeypatch.setattr(d.intelligence, 'chat', lambda *args, **kw: pytest.fail('不应调用模型'))
    core.setup()


@contextmanager
def client():
    # No lifespan means no example seeding, model, background jobs or network listeners.
    c = TestClient(api.app, base_url='http://127.0.0.1:18630', headers={'X-Yiying': 'studio'})
    try:
        yield c
    finally:
        c.close()


def request(web, pid, route, rev, code=200, **params):
    response = web.post(f'/api/detail/{pid}/{route}', json={'rev': rev, **params})
    assert response.status_code == code, (route, response.status_code, response.text[:300])
    return response.json()


def state(web, pid):
    r = web.get('/api/detail', params={'pid': pid})
    assert r.status_code == 200
    return r.json()


def file(web, pid, f, kind='bundle'):
    return web.get(f"/api/detail/{pid}/files/{f['id']}/{kind}")


def upload(web, pid, rev, role, sample, code=200):
    x = web.post(f'/api/detail/{pid}/clip', data={'rev': rev, 'role': role},
            files={'file': ('模拟上传-' + sample, (d.DEMO/sample).read_bytes(), 'video/mp4')})
    assert x.status_code == code, x.text[:200]
    return x.json()


def sign_source(a):
    return dict(action='approve', role=a['role'], id=a['id'], rights=True,
                same=True, clear=True, start=0, end=6, answer=2, rect=BOX)


def sign_movie(f):
    return dict(film=f['id'], receipt=f['receipt'], subject=True, timing=True,
                copy=True, time=sum(f['interval'])/(2*FPS))


def revoke_then_sign_again(web, pid, role):
    p = state(web, pid)['case']
    revoked = request(web, pid, 'change', p['rev'], action='uncheck', role=role)
    assert not revoked['case']['slots'][role]['checked']
    assert not any(f['valid'] for f in revoked['movies'])
    for f in revoked['movies']:
        assert file(web, pid, f).status_code == 409
    return request(web, pid, 'change', revoked['case']['rev'], **sign_source(p['slots'][role]))


@pytest.fixture(scope='module')
def baseline(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('own-detail')
    with pytest.MonkeyPatch.context() as isolated, client() as web:
        configure(isolated, tmp)
        res = web.post('/api/detail/new', json={'name': '仅测试的三维衬衫', 'sku': '测试-01-雾蓝',
                       'mode': 'shop', 'audience': '内部回归测试'})
        assert res.status_code == 200
        p = res.json()['case']
        assert not p['demo'] and not p['slots']
        pid = p['id']
        p = request(web, pid, 'change', p['rev'], action='batch')['case']
        for key, sample in SAMPLE.items():
            uploaded = upload(web, pid, p['rev'], key, sample)
            p = uploaded['case']
            a = p['slots'][key]
            assert a['role'] == key and not a['checked'] and not a.get('builtin')
            assert a['source_hash'] == media.checksum(d.DEMO / sample)
            assert a['hash'] == media.checksum(d.source(p,a))
            assert a['frames'] == 144 and p['demo'] is False
            log('模拟上传', 部位=key, 文件=sample, 原摘要=a['source_hash'], 工作摘要=a['hash'], 帧数=a['frames'])
            p = request(web, pid, 'change', p['rev'], **sign_source(a))['case']
        prod = request(web, pid, 'make', p['rev'], topic='cuff', checked=True)
        f = prod['movies'][0]
        assert f['topic'] == 'cuff' and f['valid'] and not f['reviewed']
        assert f['proof']['frames'] == 48 and f['proof']['source'] == 'cuff'
        log('本机转码后实际出片', 片号=f['id'], 版本=prod['case']['rev'], 时长=f['duration'],
            成片摘要=f['receipt'], 留时区间=f['interval'], 成片检查=f['proof'])
    return tmp, pid


@pytest.fixture
def lab(tmp_path, monkeypatch, baseline):
    source, pid = baseline
    shutil.copytree(source, tmp_path, dirs_exist_ok=True)
    configure(monkeypatch, tmp_path)
    with client() as web:
        x = state(web, pid)
        yield web, pid, x['case'], x['movies'][0]


def test_own_source_signoff_and_identity(lab):
    web, pid, p, f = lab
    s = p['slots']['cuff']
    q = request(web, pid, 'change', p['rev'], action='uncheck', role='cuff')['case']
    for changed, code in (({'rights':False},400),({'same':False},400),({'clear':False},400),
                          ({'id':p['slots']['whole']['id']},409),({'rect':[.1,.025,.12,.06]},400),
                          ({'answer':-1},400),({'end':5.95},400)):
        request(web, pid, 'change', q['rev'], code, **{**sign_source(s), **changed})
    request(web, pid, 'make', q['rev'], 409, topic='cuff', checked=True)
    upload(web, pid, q['rev'], 'cuff', SAMPLE['whole'], 400)
    upload(web, pid, p['rev'], 'cuff', SAMPLE['cuff'], 409)
    assert state(web, pid)['case']['rev'] == q['rev']
    assert file(web,pid,f).status_code == 409
    log('原片确认', 未授权及非同款等拒绝数=7, 缺核准出片=409, 同一原片跨角色=400, 过时上传=409)


def test_exact_window_file_and_caller(lab):
    web, pid, p, f = lab
    for kind in ('bundle', 'sub', 'copy', 'plan'):
        assert file(web, pid, f, kind).status_code == 409
    assert f['caption'] and all(file(web,pid,f,kind).status_code == 200 for kind in ('film','cover'))
    log('核准前', 预览和封面=200, 列表可读文案=True, 字幕与文案文件及整包和剪辑记录=409)
    for changed, code in (({'receipt':'wrong'},409),({'film':core.uid()},404),
            ({'time':0},409),({'time':f['interval'][0]/FPS-.01},409),
            ({'time':f['interval'][1]/FPS+.01},409),({'copy':False},400),
            ({'timing':False},400),({'subject':False},400)):
        request(web, pid, 'review', p['rev'], code, **{**sign_movie(f),**changed})
    assert not state(web, pid)['movies'][0]['reviewed']
    other = web.post('/api/detail/new', json=dict(name='另一测试', sku='另一色')).json()['case']
    request(web, other['id'], 'review', other['rev'], 409, **sign_movie(f))
    assert file(web, other['id'], f).status_code == 404
    signed = request(web, pid, 'review', p['rev'], **sign_movie(f))
    assert signed['movies'][0]['reviewed']
    request(web, pid, 'review', p['rev'], 409, **sign_movie(f))
    package = file(web, pid, f)
    assert package.status_code == 200
    with zipfile.ZipFile(io.BytesIO(package.content)) as z:
        assert z.testzip() is None
        movie = z.read(film.FILES['film'])
        assert hashlib.sha256(movie).hexdigest() == f['receipt']
        edl = json.loads(z.read(film.FILES['plan']))
        lo, hi = edl['wait']
        assert [lo, hi] == f['interval'] and hi - lo == 2 * FPS
        c = next(row for row in edl['shots'] if row['role']=='cuff')
        assert c['a'] <= lo < hi <= c['b']
        assert c['hash'] == p['slots']['cuff']['hash'] == edl['evidence']['cuff']['hash']
        assert edl['evidence']['cuff']['rect'] == BOX
        assert not any(cue['t']*FPS < hi-.01 and cue['end']*FPS > lo+.01 for cue in edl['cues'])
        assert edl['cues'][4]['t']*FPS >= hi-.01
    log('签收', 错误片或时间及勾选等拒绝数=8, 其他项目拒收=409, 正确签收=200, 文件数=len(z.namelist()),
        包字节=len(package.content), 包内外影片一致=True)


@pytest.mark.parametrize('role', ['whole','cuff'])
def test_revocation_then_same_reapproval_never_reactivates_old_signature(lab, role):
    web, pid, p, f = lab
    request(web, pid, 'review', p['rev'], **sign_movie(f))
    after = revoke_then_sign_again(web, pid, role)
    movie = after['movies'][0]
    package = file(web, pid, f)
    again = web.post(f'/api/detail/{pid}/review', json={'rev':after['case']['rev'], **sign_movie(f)})
    log('撤核再原样核准', 部位=role, 旧片仍有效=movie['valid'], 旧签收状态=movie['reviewed'],
        下载=package.status_code, 再签=again.status_code)
    assert (movie['valid'], package.status_code, again.status_code) == (False, 409, 409)
    assert not movie['reviewed'] and movie['reason'] and not movie['caption']


@pytest.mark.parametrize('kind', tuple(film.FILES))
def test_changed_file_invalidates_library_and_server(lab, kind):
    web, pid, p, f = lab
    request(web, pid, 'review', p['rev'], **sign_movie(f))
    path = d.film_dir(f['id'])/film.FILES[kind]
    path.write_bytes(b'damaged temporary output')
    movie = state(web,pid)['movies'][0]
    package = file(web, pid, f)
    log('损坏成片文件', 文件=kind, 清单仍有效=movie['valid'], 下载=package.status_code)
    assert (movie['valid'], package.status_code) == (False,409)
    assert not movie['reviewed'] and movie['reason'] and not movie['caption']


def test_missing_working_source_cannot_remain_an_answer(lab):
    web, pid, p, f = lab
    path = d.source(p,p['slots']['cuff'])
    path.unlink()
    x = state(web,pid)
    answer = next(q for q in x['scripts'] if q['key']=='cuff')
    request(web,pid,'make',p['rev'],409,topic='cuff',checked=True)
    log('工作原片缺失', 启用=x['movies'][0]['valid'], 答案=answer['answer'], 状态=answer['status'])
    assert not x['movies'][0]['valid'] and not answer['answer'] and 'cuff' in answer['missing']


def test_inflight_revocation_then_same_approval_drops_stale_render(lab, monkeypatch):
    web, pid, p, f = lab
    start, resume = threading.Event(), threading.Event()
    original = d.run_film
    def gated(*args, **kwargs):
        result = original(*args, **kwargs)
        start.set()
        assert resume.wait(30)
        return result
    monkeypatch.setattr(d, 'run_film', gated)
    def worker():
        with client() as parallel:
            return parallel.post(f'/api/detail/{pid}/make', json=dict(rev=p['rev'], topic='cuff',checked=True))
    with ThreadPoolExecutor(1) as pool:
        running = pool.submit(worker)
        try:
            assert start.wait(60)
            request(web, pid, 'make', p['rev'], 409, topic='cuff', checked=True)
            revoke_then_sign_again(web, pid, 'cuff')
        finally:
            resume.set()
        res = running.result(timeout=40)
    x = state(web, pid)
    log('合成中撤核并重核', 返回=res.status_code, 结束后片数=len(x['movies']), 忙碌标记=bool(x['task']))
    assert res.status_code == 409 and len(x['movies']) == 1 and not x['task']
    assert len(list(d.OUTPUT.glob('detail-*'))) == 1


def test_signed_rectangle_must_survive_encoded_wait(lab, tmp_path):
    web, pid, p, f = lab
    folder = d.film_dir(f['id'])
    edl = json.loads((folder/film.FILES['plan']).read_text())
    files = {k:d.validate_source(p,v) for k,v in p['slots'].items()}
    control = d.verify_wait(folder,files,edl,'cuff')
    assert control['frames'] == 48
    changed = tmp_path/'modified'
    changed.mkdir()
    x,y,w,h=BOX
    media.ff(*media.ff_input(folder/film.FILES['film']),
         '-vf',f'drawbox=x=iw*{x}:y=ih*{y}:w=iw*{w}:h=ih*{h}:color=black:t=fill',
         '-map','0:v','-map','0:a','-c:a','copy','-c:v','libx264','-threads','2',
         '-preset','veryfast','-crf','16',changed/film.FILES['film'])
    cap = cv2.VideoCapture(str(changed/film.FILES['film']))
    src = cv2.VideoCapture(str(files['cuff']))
    lo,hi = f['interval']
    shot = next(s for s in f['segments'] if s['role']=='cuff')
    cap.set(cv2.CAP_PROP_POS_FRAMES,lo)
    src.set(cv2.CAP_PROP_POS_FRAMES,shot['src']+lo-shot['a'])
    differences = []
    try:
        for _ in range(hi-lo):
            ok, actual=cap.read()
            ok2, origin=src.read()
            assert ok and ok2
            b = np.s_[int(y*1280)+3:int((y+h)*1280)-3, int(x*720)+3:int((x+w)*720)-3]
            differences.append(float(cv2.absdiff(actual[b],origin[b]).mean()))
    finally:
        cap.release()
        src.release()
    assert min(differences)>30
    try:
        result=d.verify_wait(changed,files,edl,'cuff')
    except core.Problem as exc:
        log('仅遮挡核准小框', 关键帧数=len(differences), 小框最小均差=min(differences), 拒绝=str(exc))
    else:
        log('仅遮挡核准小框', 关键帧数=len(differences), 小框最小均差=min(differences), 仍通过=result)
        pytest.fail('签字小框已被遮挡，关键留时仍通过')


@pytest.mark.parametrize('which,expected', [(0,200),(1,409)])
def test_review_interval_uses_exact_inclusive_start_exclusive_end(lab, which, expected):
    web, pid, p, f = lab
    point = f['interval'][which] / FPS
    raw = dict(sign_movie(f), time=point, rev=p['rev'])
    r=web.post(f'/api/detail/{pid}/review', json=raw)
    log('留时精确边界', 边界='终点' if which else '起点', 秒=point, 预期=expected, 返回=r.status_code)
    assert r.status_code == expected


def test_missing_working_source_recovers_only_after_new_approval_and_render(lab):
    web, pid, p, f = lab
    signed=request(web,pid,'review',p['rev'],**sign_movie(f))
    d.source(p,p['slots']['cuff']).unlink()
    assert file(web,pid,f).status_code==409
    x = upload(web,pid,signed['case']['rev'],'cuff',SAMPLE['cuff'])['case']
    new = x['slots']['cuff']
    assert new['id']!=p['slots']['cuff']['id'] and not new['checked']
    request(web,pid,'make',x['rev'],409,topic='cuff',checked=True)
    y = request(web,pid,'change',x['rev'],**sign_source(new))
    assert not y['movies'][0]['valid']
    result = request(web,pid,'make',y['case']['rev'],topic='cuff',checked=True)
    movie = result['movies'][0]
    assert movie['valid'] and not movie['reviewed'] and movie['id'] != f['id']
    assert file(web,pid,movie).status_code == 409
    request(web,pid,'review',result['case']['rev'],**sign_movie(movie))
    assert file(web,pid,movie).status_code == 200 and file(web,pid,f).status_code == 409
    log('丢片后补传同一原件', 新片需重新签收=True, 新包=200, 旧包=409, 原片摘要相同=new['hash']==p['slots']['cuff']['hash'])


def test_revoke_while_download_audit_is_inflight(lab, monkeypatch):
    web, pid, p, f = lab
    signed = request(web,pid,'review',p['rev'],**sign_movie(f))
    start, resume = threading.Event(), threading.Event()
    checksum = d.checksum
    def gated(path):
        if not start.is_set() and Path(path).name == film.FILES['film']:
            start.set()
            assert resume.wait(20)
        return checksum(path)
    monkeypatch.setattr(d,'checksum',gated)
    def download():
        with client() as parallel:
            return file(parallel,pid,f)
    def revoke():
        with client() as parallel:
            return request(parallel,pid,'change',signed['case']['rev'],action='uncheck',role='cuff')
    with ThreadPoolExecutor(2) as pool:
        running = pool.submit(download)
        try:
            assert start.wait(10)
            operation = pool.submit(revoke)
            try:
                operation.result(timeout=2)
                already_committed=True
            except TimeoutError:
                # A serialized read may legitimately complete before revocation acquires the lock.
                already_committed=False
        finally:
            resume.set()
        response=running.result(timeout=10)
        operation.result(timeout=10)
    after=file(web,pid,f)
    log('校验下载期间撤销', 校验结束前撤销已提交=already_committed,
        在途请求=response.status_code, 新请求=after.status_code)
    assert after.status_code==409
    if already_committed:
        assert response.status_code == 409


def test_conflicting_uploads_cannot_overwrite_newer_clip(lab,monkeypatch):
    web,pid,p,f=lab
    barrier=threading.Barrier(2,timeout=30)
    actual=d.ff
    def together(*args,**kwargs):
        result=actual(*args,**kwargs)
        if str(args[-1]).endswith('clip.mp4'):
            barrier.wait()
        return result
    monkeypatch.setattr(d,'ff',together)
    before=set(d.userdir(pid).glob('*.mp4'))
    def upload_copy(tag):
        with client() as c:
            return c.post(f'/api/detail/{pid}/clip',data={'role':'cuff','rev':p['rev']},
                          files={'file':(tag+'.mp4',(d.DEMO/SAMPLE['cuff']).read_bytes(),'video/mp4')})
    with ThreadPoolExecutor(2) as pool:
        responses=list(pool.map(upload_copy,['甲','乙']))
    statuses=sorted(r.status_code for r in responses)
    assert statuses==[200,409]
    x=state(web,pid)
    assert x['case']['rev']==p['rev']+1 and not x['case']['slots']['cuff']['checked']
    assert not x['movies'][0]['valid']
    winner=next(r for r in responses if r.status_code==200).json()['case']['slots']['cuff']
    assert winner['id']==x['case']['slots']['cuff']['id']
    created=set(d.userdir(pid).glob('*.mp4'))-before
    assert created=={d.source(x['case'],winner)}
    log('两个上传同时完成转码', 返回=statuses, 新增工作文件=len(created))


@pytest.mark.parametrize('change_kind', ('reapprove','purpose','style'))
def test_reverse_change_does_not_restore_prior_rights(lab,change_kind):
    web,pid,p,f=lab
    x=request(web,pid,'review',p['rev'],**sign_movie(f))
    x=request(web,pid,'change',x['case']['rev'],action='style',role='hem',
              options={**p['prefs']['hem'],'hook':1})
    assert x['movies'][0]['valid'] and file(web,pid,f).status_code == 200
    if change_kind=='reapprove':
        x=request(web,pid,'change',x['case']['rev'],**sign_source(p['slots']['cuff']))
    elif change_kind=='purpose':
        for mode in ('store','shop'):
            x=request(web,pid,'change',x['case']['rev'],action='mode',mode=mode)
    else:
        for hook in (1,0):
            x=request(web,pid,'change',x['case']['rev'],action='style',role='cuff',
                      options={**p['prefs']['cuff'],'hook':hook})
    assert not x['movies'][0]['valid'] and file(web,pid,f).status_code == 409
    log('改回原值', 动作=change_kind, 旧包=409, 改其他题目不影响本题=True)


@pytest.mark.parametrize('first_frame', [0, 1, 2, 3])
@pytest.mark.parametrize('roundtrip', [False, True])
def test_exact_five_second_whole_selection_round_trips(lab,first_frame,roundtrip):
    web,pid,p,f=lab
    end_frame=first_frame+5*FPS
    a=p['slots']['whole']
    def ui(frame):
        return f'{frame/FPS:.3f}' if roundtrip else frame/FPS
    spec=dict(sign_source(a),start=ui(first_frame),end=ui(end_frame))
    accepted=request(web,pid,'change',p['rev'],**spec)
    got=accepted['case']['slots']['whole']
    assert (got['start'],got['end'])==(first_frame, end_frame)
    log('整件恰好五秒', 界面三位小数=roundtrip, 选中帧=[got['start'],got['end']])
    # A genuinely short selection must still fail.
    request(web,pid,'change',accepted['case']['rev'],400,**dict(spec,end=ui(end_frame-1)))


@pytest.mark.parametrize('flash', [False,True])
def test_repeated_cuff_with_codec_noise_or_one_flash_is_not_continuous(lab,tmp_path,flash):
    web,pid,p,f=lab
    target=tmp_path/'freeze.mp4'
    effect="drawbox=x=132:y=440:w=102:h=77:color=white:t=fill:enable='eq(n,72)'" if flash else 'null'
    media.ff(*media.ff_input(d.DEMO/SAMPLE['cuff']),'-vf',
         "select='eq(n,72)',setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop=143,"+effect,
         '-frames:v','144','-pix_fmt','yuv420p','-c:v','libx264','-threads','3','-crf','14',target)
    uploaded=web.post(f'/api/detail/{pid}/clip',data={'role':'cuff','rev':p['rev']},
                      files={'file':('freeze.mp4',target.read_bytes(),'video/mp4')})
    assert uploaded.status_code==200
    q=uploaded.json()['case']
    v=request(web,pid,'change',q['rev'],**sign_source(q['slots']['cuff']))['case']
    res=web.post(f'/api/detail/{pid}/make',json=dict(rev=v['rev'],topic='cuff',checked=True))
    log('同一静帧重复六秒', 局部仅闪一帧=flash, 出片=res.status_code, 理由=res.json().get('error'))
    assert res.status_code==409 and len(state(web,pid)['movies'])==1
    assert not d.BUSY.get(pid) and not d.GUARD.locked()
