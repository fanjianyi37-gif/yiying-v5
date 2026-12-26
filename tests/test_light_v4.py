"""Optical negative checks. All approvals and people in these tests are fictional."""
from pathlib import Path
from zipfile import ZipFile
import queue
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from studio import (accounts, api, core, drafting, evidence, jobs, light_check,
                    media, notebook, release, render)

HISTORIC = Path(__file__).resolve().parents[2] / '衣映第三版交付/SceneCut客户端实测/实测记录/同题输入/cuff.mp4'
HISTORIC_SHA = 'e01e3999018dd35d2b7db0fe52e2cfed46991fdc8fc409caa835b718dffc1baf'
A, B = '逆光时能看见内搭轮廓', '逆光时看不见内搭轮廓'


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'DB', tmp_path / 'light.sqlite3')
    monkeypatch.setattr(jobs, '_main', queue.Queue())
    for label, sub in [('MEDIA', 'media'), ('TEMP', 'tmp'), ('OUTPUT', 'out')]:
        dst = tmp_path / sub
        dst.mkdir()
        for mod in (core, media, accounts, jobs, release, render, api):
            if hasattr(mod, label):
                monkeypatch.setattr(mod, label, dst)
    light_check._compare.cache_clear()
    core.setup()
    p = core.save('project', notebook.profile(dict(name='隔离对照', industry='apparel'), demo=False))
    with core.conn(True) as db:
        g = notebook.new_product(p['id'], dict(name='衬衫', color='浅蓝', sku='A01'), db)
    yield p['id'], g['id'], tmp_path
    light_check._compare.cache_clear()


@pytest.fixture
def web(lab, monkeypatch):
    # Run the real middleware, error rendering and route handlers offline, without opening a port.
    monkeypatch.setattr(media, 'seed', lambda: None)
    monkeypatch.setattr(jobs, 'start', lambda: None)
    with TestClient(api.app, base_url='http://127.0.0.1:18627',
                    headers={'X-Yiying': 'studio'}) as client:
        yield client


def ingest(lab, name, seconds=4, effect='null'):
    pid, _, tmp = lab
    target = tmp / name
    media.ff('-f', 'lavfi', '-i', f'color=c=0x85afd3:s=192x320:d={seconds}:r=24',
             '-vf', 'drawbox=x=60:y=80:w=60:h=155:c=white:t=5,' + effect,
             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', target)
    return media.ingest(pid, target, name)[0]


def cuff(lab):
    if not HISTORIC.is_file():
        return ingest(lab, 'cuff.mp4')
    assert media.checksum(HISTORIC) == HISTORIC_SHA
    a = media.ingest(lab[0], HISTORIC, 'cuff.mp4')[0]
    assert a['sha'] == a['work_sha'] == HISTORIC_SHA
    return a


def create_entry(lab, ranges, third=B, change=None):
    pid, gid, _ = lab
    for i, ((a, start, end), fact) in enumerate(zip(ranges, ('这次内搭穿的是背心', '顺光时看不见内搭轮廓', third))):
        shot = next(j for j, s in enumerate(a['shots']) if s['start'] <= start < end <= s['end'])
        check = dict(kind='light', take='对照乙', size='M', inner='背心', fixed=True)
        if change and i == 2:
            check.update(change)
        evidence.add_proof(pid, dict(asset=a['id'], products=[gid], topic='light', role=i,
            shot=shot, source='visible', person='owner', consent=True, rights=True, verified=True,
            use='both', motion=False, view='袖口翻折，袖口有浅色纽扣', fact=fact,
            start=start, end=end, check=check))
    return notebook.save_entry(pid, dict(topic='light', question='窗前逆光时会不会看见里面的背心？',
                              no_pitch=True, products=[gid], time='10:00'))


def new_draft(lab, e):
    pid = lab[0]
    d = drafting.build(pid, e['id'], dict(method='rule', version=e['version']))
    assert not d['block']
    return drafting.edit(pid, d['id'], dict(version=d['version'],
            options=dict(voice='none', music='none', resolution='720', style='plain')))


def confirm(lab, d):
    return accounts.confirm(lab[0], d['id'], dict(version=d['version'], confirmed=True,
          copy_review=True, source_review=True, proofs=d['proofs'], confirm_id=core.uid()))


def render_signed(lab, d):
    pid = lab[0]
    job = confirm(lab, d)
    jobs.process(job['id'])
    j = core.one('job', job['id'])
    assert j['status'] == 'done', j['message']
    rid = j['result']['render']
    r = core.one('render', rid)
    raw = dict(seal=release.token(r), checks={k: True for k in release.CHECKS},
               reviewer='隔离模拟核对', marks=[s['start_sec'] + .35 for s in r['segments']])
    assert release.approve(pid, rid, raw)['allowed']
    package = api.output(rid, 'package', True, pid, raw['seal'])
    with ZipFile(package.path) as z:
        assert z.testzip() is None and z.read('成片.mp4') == (core.OUTPUT / rid / '成片.mp4').read_bytes()
    print('模拟核准并实际合成', rid, 'ZIP', Path(package.path).stat().st_size, '字节')
    return r, raw


@pytest.mark.parametrize('third', [A, B])
def test_contradictory_labels_fail_before_director(lab, monkeypatch, web, third):
    a = cuff(lab)
    e = create_entry(lab, [(a, i, i+1) for i in range(3)], third)
    pid = lab[0]
    monkeypatch.setattr(drafting, 'direct', lambda *args: pytest.fail('不应调用模型'))
    for method in ('rule', 'ai', 'own'):
        response = web.post(f"/api/accounts/{pid}/entries/{e['id']}/draft",
                            json=dict(method=method, version=e['version'],
                            lines=['这次内搭穿的是背心', '顺光时看不见内搭轮廓', third]))
        assert response.status_code == 409
        reason = response.json()['error']
        assert '顺光 1–2 秒与逆光 2–3 秒' in reason and str(lab[2]) not in reason
        print(a['work_sha'], method, third, response.status_code, reason)
    assert not core.many('candidate', pid) and not core.many('job', pid)
    assert light_check._compare.cache_info().hits == 2
    media.media_path(a).write_bytes(b'corrupted temporary copy')
    with pytest.raises(core.Problem, match='工作副本'):
        drafting.build(pid, e['id'], dict(method='rule', version=e['version']))


@pytest.mark.parametrize('effects', [
    'drawbox=x=0:y=ih*0.92:w=iw:h=ih*0.06:color=white:t=fill',
    'drawbox=x=0:y=ih*0.49:w=iw:h=ih*0.06:color=white:t=fill',
    'eq=brightness=.08', 'hflip', 'crop=iw-4:ih-4:2:2', 'scale=360:-2'])
def test_renamed_reencoded_unequal_duration_different_audio_and_caption(lab, effects):
    pid, _, tmp = lab
    a = cuff(lab)
    target = tmp / 'renamed.mp4'
    media.ff(*media.ff_input(media.media_path(a)), '-f', 'lavfi', '-i', 'sine=frequency=880:duration=2',
             '-map', '0:v:0', '-map', '1:a:0', '-t', '2',
             '-vf', effects,
             '-c:v', 'libx264', '-crf', '23', '-c:a', 'aac', target)
    b = media.ingest(pid, target, 'renamed.mp4')[0]
    assert a['work_sha'] != b['work_sha'] and b['audio']
    with pytest.raises(core.Problem, match='对照暂停'):
        light_check.check([(a, 1, 2), (b, 0, 2)])


def test_same_file_and_same_conclusion_allowed_when_pictures_differ(lab, monkeypatch):
    a = ingest(lab, 'changed.mp4', effect="drawbox=x=60:y=130:w=68:h=56:c=0x305478:t=fill:enable='gte(t,2)'")
    e = create_entry(lab, [(a, i, i+1) for i in range(3)], B)
    d = new_draft(lab, e)
    assert B in d['lines'][-1]
    r, raw = render_signed(lab, d)
    receipt = r['plan']['account']['light_review']
    assert receipt['algorithm'] == light_check.VERSION
    assert receipt['source_ranges'] == [[1, 2], [2, 3]]
    assert receipt['status'] == '未发现近似重复'
    light_check._compare.cache_clear()
    with monkeypatch.context() as fast:
        fast.setattr(media, 'ff', lambda *args, **kw: pytest.fail('新片列表不应调用 FFmpeg'))
        fast.setattr(media, 'verify_work', lambda *args, **kw: pytest.fail('新片列表不应读媒体内容'))
        with core.conn() as db:
            assert release.status(r, core.one('project', lab[0], db), db)['allowed']
    assert release.copy(lab[0], r['id'], raw)['copy']


def test_late_change_outside_actual_cut_cannot_be_used_as_evidence(lab):
    a = ingest(lab, 'original.mp4', 8)
    b = ingest(lab, 'late.mp4', 8, "drawbox=x=45:y=95:w=100:h=126:c=0x809fc4:t=fill:enable='gte(t,3.5)'")
    e = create_entry(lab, [(a, 0, 1), (a, 1, 8), (b, 0, 8)])
    d = new_draft(lab, e)
    with pytest.raises(core.Problem, match='对照暂停') as failure:
        confirm(lab, d)
    print('完整区间通过，实际剪辑被拒绝', str(failure.value))
    assert not core.many('approval', lab[0]) and not core.many('job', lab[0])
    assert core.one('entry', e['id'])['status'] == 'draft'


@pytest.mark.parametrize('problem', ['timeout', 'empty', 'short'])
def test_decode_problem_never_cached_or_silently_accepted(lab, monkeypatch, problem):
    a = ingest(lab, 'empty.mp4')
    def fail(*args, **kwargs):
        if problem == 'timeout':
            raise core.Problem('timeout')
        return b'' if problem == 'empty' else b'x'
    with monkeypatch.context() as bad:
        bad.setattr(media, 'ff', fail)
        with pytest.raises(core.Problem, match='光线对照') as failure:
            light_check.check([(a, 0, 1), (a, 1, 2)])
        assert failure.value.code == 409
        assert light_check._compare.cache_info().currsize == 0
    with pytest.raises(core.Problem, match='对照暂停'):
        light_check.check([(a, 0, 1), (a, 1, 2)])


def test_old_misapproval_cannot_reopen_export_or_be_copied(lab, monkeypatch, web):
    # Only disable the *new* detector in this isolated test to recreate a pre-v4 signature.
    pid = lab[0]
    a = cuff(lab)
    e = create_entry(lab, [(a, i, i+1) for i in range(3)], A)
    with monkeypatch.context() as old:
        old.setattr(light_check, 'check', lambda *args, **kwargs: None)
        d = new_draft(lab, e)
        r, raw = render_signed(lab, d)
    rid = r['id']
    with core.conn() as db:
        status = release.status(r, core.one('project', pid, db), db)
    assert status['signed'] and not status['allowed'] and '对照暂停' in status['stale']
    listing = web.get(f'/api/accounts/{pid}').json()
    assert listing['renders'][0]['stale'] and listing['entries'][0]['delivery_stale']
    assert '对照暂停' in listing['renders'][0]['handoff']['stale']
    with monkeypatch.context() as fast:
        fast.setattr(media, 'ff', lambda *args, **kw: pytest.fail('重复解码旧片'))
        fast.setattr(media, 'verify_work', lambda *args, **kw: pytest.fail('重复计算旧片摘要'))
        with core.conn() as db:
            assert not release.status(r, core.one('project', pid, db), db)['allowed']
    with pytest.raises(core.Problem, match='对照暂停'):
        accounts.validate(r['plan'])
    for operation in ('inspect', 'approve', 'copy'):
        response = web.post(f'/api/handoff/{pid}/{rid}/{operation}', json=raw)
        assert response.status_code == 409 and '对照暂停' in response.json()['error']
        print('恢复当前程序后', operation, response.status_code)
    for key in ('movie', 'cover', 'package', 'sub', 'copy', 'timeline', 'audio'):
        params = dict(download=True, project=pid, seal=raw['seal']) if key not in ('movie','cover') else {}
        response = web.get(f'/export/{rid}/{key}', params=params)
        assert response.status_code == 409 and '对照暂停' in response.json()['error']
        print('恢复当前程序后', key, response.status_code)
    revision = accounts.revise(pid, e['id'], dict(version=e['version']))
    assert revision['status'] == 'draft' and revision['version'] == e['version'] + 1
    with pytest.raises(core.Problem, match='对照暂停'):
        new_draft(lab, revision)
    # A corrected new shot can replace only the failed role without unlocking the old movie.
    b = ingest(lab, 'new-angle.mp4', effect='drawbox=x=60:y=80:w=72:h=80:c=0x40557a:t=fill')
    previous = core.one('proof', d['proofs'][2])
    replacement = evidence.add_proof(pid, dict(previous, asset=b['id'], shot=0, start=0., end=1.))
    revised = notebook.save_entry(pid, dict(version=revision['version'],
            selected={**revision['selected'], '2': replacement['id']}), revision['id'])
    corrected = new_draft(lab, revised)
    assert corrected['proofs'] == d['proofs'][:2] + [replacement['id']]
    confirm(lab, corrected)
    with pytest.raises(core.Problem, match='对照暂停'):
        api.output(rid, 'package', True, pid, raw['seal'])


def test_queued_old_and_retry_rechecked(lab, monkeypatch):
    pid = lab[0]
    a = cuff(lab)
    e = create_entry(lab, [(a, i, i+1) for i in range(3)])
    with monkeypatch.context() as old:
        old.setattr(light_check, 'check', lambda *args, **kwargs: None)
        d = new_draft(lab, e)
        job = confirm(lab, d)
    jobs.process(job['id'])
    j = core.one('job', job['id'])
    assert j['status'] == 'error' and '对照暂停' in j['message']
    assert not core.many('render', pid)
    with pytest.raises(core.Problem, match='对照暂停'):
        accounts.retry(job['id'], dict(confirmed=True))


def test_flash_and_tiny_patch_not_proof_of_changed_light():
    blank = np.full((24, 96, 96, 3), 80, dtype=np.uint8)
    changed = blank.copy()
    changed[:1] += 60
    assert light_check._metrics(blank, changed)[0] != 'distinct'
    changed = blank.copy()
    changed[:, 40:44, 40:44] += 80
    assert light_check._metrics(blank, changed)[0] == 'uncertain'
    assert light_check._metrics(blank, blank+20)[0] == 'uncertain'


def test_different_size_not_overruled_by_picture_difference(lab):
    a = ingest(lab, 'different.mp4', effect="drawbox=x=60:y=130:w=68:h=56:c=0x305478:t=fill:enable='gte(t,2)'")
    e = create_entry(lab, [(a, i, i+1) for i in range(3)], B, dict(size='L'))
    with pytest.raises(core.Problem, match='尺码|光线对照'):
        new_draft(lab, e)
    assert light_check._compare.cache_info().currsize == 0


def test_photo_and_video_are_both_read(lab):
    pid, _, temp = lab
    pic = temp / 'still.png'
    src = np.full((192, 192, 3), 170, dtype=np.uint8)
    src[50:120, 50:120] = (82, 93, 144)
    Image.fromarray(src).save(pic)
    photo = media.ingest(pid, pic, pic.name)[0]
    assert photo['sha'] != photo['work_sha']
    with pytest.raises(core.Problem, match='顺光 照片与逆光 照片'):
        light_check.check([(photo, 0., 0.), (photo, 0., 0.)])
    video = ingest(lab, 'other.mp4')
    report = light_check.check([(photo, 0., 0.), (video, .5, 1.5)])
    assert report['samples'] == [1, 24]


def test_plain_cuff_details_still_work_and_static_motion_is_rejected(lab, monkeypatch):
    pid, gid, _ = lab
    a = cuff(lab)
    def forbidden(*args, **kwargs):
        pytest.fail('普通细节图无需光线对照')
    monkeypatch.setattr(light_check, 'check', forbidden)
    raw = dict(asset=a['id'], products=[gid], topic='details', shot=0, source='visible',
               person='owner', consent=True, rights=True, verified=True, use='both', motion=False,
               view='袖口翻折，袖口有浅色纽扣')
    for i, fact in enumerate(('衬衫袖口翻折', '袖口有浅色纽扣', '袖口能看到缝线')):
        evidence.add_proof(pid, dict(raw, role=i, start=float(i), end=i+1., fact=fact))
    e = notebook.save_entry(pid, dict(topic='details', question='这件衬衫的袖口长什么样？',
                            no_pitch=True, products=[gid], time='10:00'))
    d = new_draft(lab, e)
    assert not d['block']
    with pytest.raises(core.Problem, match='不能把静态图当作动作证明'):
        evidence.add_proof(pid, dict(raw, topic='try', role=1, start=0., end=3.,
                           motion=True, fact='抬手时袖口在手腕上方'))
