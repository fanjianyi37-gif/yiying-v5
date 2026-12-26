"""Small independent detail-study workflow. Human verified, offline, no publisher."""
from __future__ import annotations
from pathlib import Path
import hashlib, json, math, os, shutil, tempfile, threading, time
from functools import lru_cache
import numpy as np
import cv2
from fastapi import APIRouter,Body,File,UploadFile,Form
from fastapi.responses import FileResponse,Response
from .core import ROOT,HOME,TEMP,OUTPUT,Problem,now,uid,one,many,conn,save,txt,pick,number,safeid
from .media import ff,ff_input,metadata,checksum,HDR_TO_SDR
from . import intelligence,detail_links,detail_coach
from .sound import generate_voice,score_music,SR
from .detail_film import FPS,SAMPLES,FILES,run_film,frames,spans,pack

router=APIRouter()
DEMO=ROOT/'detail_demo'
STORE=HOME/'details'
K='detailcase'
P='detailfilm'
GUARD=threading.Lock()
BUSY={}
FIXES={'opening':'第一句不合适','wait':'留给观众的时间不够','source':'部位或镜头需要更换','format':'配音或字幕需要调整','claim':'答案或授权需要重查'}
# Product metadata and note fields are never interpolated into a public claim.
MODES={'look':'细节观察','store':'门店试穿','shop':'商品答疑'}
ROLES={
 'whole':('整件正面','同一件衣服完整入画，保留头尾。',5),
 'collar':('领尖和首扣','正对领口，拍到两边领尖和第一颗扣子。',6),
 'hem':('门襟和下摆','沿门襟拍到底，两边下摆同时入画。',6),
 'cuff':('袖口纽扣','同一颗袖扣和袖缘缝线清楚可见。让扣面宽度占画面宽度至少 5%。',6),
 'move':('沿袖移动','从门襟移向同侧袖口。没有这段就不写移动引导。',2)}
TOPICS={
 'collar':dict(name='领口位置',question='首扣和两边领尖，哪里更高？',labels=['首扣更高','首扣更低','三点大致齐平'],answers=['首扣比两边领尖高','首扣比两边领尖低','首扣和两边领尖大致齐平'],hooks=['看领口，哪一点更高？','两边领尖，能连成一条线吗？','这颗扣子，比领尖高吗？'],guide='再找正中间的第一颗扣子',prompt='横着比一比',tip='位置对比',invite='下次想看下摆，还是袖口？'),
 'hem':dict(name='下摆轮廓',question='从门襟往下看，底边是什么形状？',labels=['有弧度','接近平直','有明显的折角'],answers=['这一段下摆带着弧度','下摆这一段接近平直','这一段底边有明显折角'],hooks=['这件衬衫的底边是什么形状？','下摆是直线还是弧线？','看衣服，我会先看这条边'],guide='找到最下方的边缘了吗？',prompt='向两边看',tip='下摆线条',invite='下一条看领口，还是袖扣？'),
 'cuff':dict(name='袖扣数孔',question='一颗袖口纽扣上，有几个孔？',labels=['两孔','三孔','四孔','五孔','六孔'],answers=['这颗袖口扣子有'+x+'个孔' for x in ['两','三','四','五','六']],hooks=['袖口的扣子，有几个孔？','给一颗小扣子来个特写','正中间的扣子先不看'],guide='把目光放在袖边那颗扣子上',prompt='数一数小孔',tip='袖口放大',invite='下一次，想数数门襟上的扣子吗？')}
DEFAULTS={'whole':('01',-1,[.11,.21,.78,.50]),'collar':('02',0,[.18,.346,.64,.315]),
          'hem':('03',0,[.09,.57,.82,.155]),'cuff':('04',2,[.430,.56,.062,.045]),
          'move':('05',-1,[.27,.33,.60,.34])}
OPENINGS={
    'store':{
        'collar':['试衣前，领口该怎么看？','对着镜子看看两边领尖','扣好首扣，再看领尖的位置'],
        'hem':['试衣时，先别把下摆扎进去','站到镜子前，看看衬衫底边','下摆放下来，是直的还是弯的？'],
        'cuff':['试衣前，这颗扣子你看过吗？','挽起袖子之前，先看袖口','试衣时，袖口这颗扣子有几个孔？']},
    'shop':{
        'collar':['商品图里，第一颗扣子在哪儿？','领口图放大后，找这三个点','看领口图，首扣比领尖高吗？'],
        'hem':['看商品图，别漏掉衬衫底边','看下摆图，先找门襟的尽头','下摆近照里，哪条线值得看？'],
        'cuff':['看详情页，袖口近照能看清几个孔？','小图里不显眼的扣子，放大看看','想看袖口细节？先找一颗纽扣']}}
def topic_table(p):
    hooks=OPENINGS.get(p['mode'],{})
    return {k:{**t,'hooks':hooks.get(k,t['hooks'])} for k,t in TOPICS.items()}
def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def decide_subpath(dirname):
    if dirname.is_symlink() or not dirname.resolve().is_relative_to(HOME):
        raise Problem('资料位置已变化，停止读取。',409)
    return dirname
def userdir(pid):
    return decide_subpath(STORE/safeid(pid))
def film_dir(fid):
    return decide_subpath(OUTPUT/('detail-'+safeid(fid)))
def source(p,a):
    if a.get('builtin'):
        if not p['demo'] or a['builtin'] not in {'01','02','03','04','05','06'}:
            raise Problem('源片类型与当前项目不符。')
        return DEMO/(a['builtin']+'.mp4')
    return decide_subpath(userdir(p['id'])/(safeid(a['id'])+'.mp4'))
def validate_source(p,a):
    f=source(p,a)
    try:ok=f.is_file() and not f.is_symlink() and checksum(f)==a['hash']
    except OSError:ok=False
    if not ok:raise Problem('原片缺失或内容已变，请重新提供并确认。',409)
    return f
def builtin(key,alt=False):
    name,answer,rect=DEFAULTS[key]
    if alt:
        if key!='cuff':raise Problem('只有袖扣提供延长版。')
        name='06';rect=[.398,.476,.19,.17]
    f=DEMO/(name+'.mp4')
    m=metadata(f,True)
    return dict(id=uid(),role=key,builtin=name,hash=checksum(f),filename=name+'.mp4',start=0,end=m['frames'],
                frames=m['frames'],answer=answer,checked=True,rect=rect,by='三维示例 · 已人工核过',time=now())
def new_case(demo,req):
    name='雾蓝长袖衬衫' if demo else txt(req.get('name'),32)
    sku='A01 · 雾蓝' if demo else txt(req.get('sku'),36)
    if req.get('link') is not None:
        if demo:raise Problem('演示与账号款色不能混用。',409)
        name=sku='待关联'
    if not name or not sku:raise Problem('请填写款名和款号色号。')
    p=dict(id=uid(),name=name,sku=sku,demo=demo,rev=1,mode=pick(req.get('mode','look'),MODES,'使用场景'),
                audience='喜欢观察衬衫细节的观众' if demo else txt(req.get('audience'),80),
                notice='三维示意 · 非实物试穿' if demo else '外观记录 · 以实物为准',
                slots={k:builtin(k) for k in ('whole','collar','hem')} if demo else {},
                prefs={k:dict(hook=0,skin='ink',voice='none',music='none',wait=2,width=720) for k in TOPICS},batch=False,log=[],seen={})
    if not demo and req.get('illustration') is True:
        p.update(illustration=True,notice='三维示意 · 非实物试穿')
    return p
def record(p,action,actor='人工操作'):
    p['rev']+=1
    p['log']=([dict(when=now(),what=action,by=actor,rev=p['rev'])]+p['log'])[:100]
def checkrev(p,version):
    if type(version) is not int or p['rev']!=version:raise Problem('项目在另一页改过，请刷新后重新核对。',409)
def available(p,k):
    a=p['slots'].get(k)
    return bool(a and a['checked'] and a['end']-a['start']>=ROLES[k][2]*FPS)
def roles(p,k):
    base=['whole',k]
    if k=='cuff' and available(p,'move'):base+=['move']
    return base
def story(p,k):
    t=topic_table(p)[k]; pref=p['prefs'][k]; m=p['mode']
    a=p['slots'].get(k,{})
    hook=t['hooks'][pref['hook']]
    missing=[r for r in roles(p,k) if not available(p,r)]
    fact=t['answers'][a['answer']] if available(p,k) else None
    direction={
        'look':{'collar':'先把两边的领尖连起来','hem':'从中间这一排扣子往下找','cuff':'要找的那颗藏在袖口'},
        'store':{'collar':'把衣领理平，找到两边的尖角','hem':'让布料自然垂下来','cuff':'先看整件，再找袖边'},
        'shop':{'collar':'先找到左右两个领尖','hem':'正面这张图就能用来找位置','cuff':'先对照一下整件的样子'}
    }[m][k]
    prompt=t['prompt']
    invite={'look':t['invite'],'store':'试衣时，你还会检查哪里？','shop':'你还想看哪个细节的近照？'}[m]
    guide=t['guide'] if 'move' not in roles(p,k) else '顺着衣袖，找到这颗扣子'
    lines=[hook,direction,guide,prompt+'，给你'+('两' if pref['wait']==2 else '三')+'秒',fact,invite]
    ask='等待补镜' if not a else ('等待核实' if not a.get('checked') else '已有依据')
    if missing:ask='等待核实' if all(s in p['slots'] for s in missing) else '等待补镜'
    return dict(key=k,question=t['question'],answer=fact,lines=lines,missing=missing,dependencies=roles(p,k),status=ask)
def signature(p,k):
    s=story(p,k)
    return fingerprint(dict(schema=3,sku=p['sku'],mode=p['mode'],notice=p['notice'],topic=k,
            purpose_id=p.get('purpose_id'),cut_id=p.get('cut_ids',{}).get(k),link=p.get('link'),
            text=s['lines'],settings=p['prefs'][k],sources={r:{q:v for q,v in p['slots'].get(r,{}).items() if q not in ('time','by','filename')} for r in s['dependencies']}))
def creative_fields(p,k):
    # Re-signing is sufficient only for an authorization or fact recheck.
    s=story(p,k)
    return dict(opening=s['lines'][0],wait=p['prefs'][k]['wait'],
        format=[p['prefs'][k][f] for f in ('skin','voice','music','width')],
        source=fingerprint({r:[p['slots'][r][q] for q in ('hash','start','end')] for r in s['dependencies']}))
def fix_options(p,f):
    # Do not retire a film for an edit the current project cannot perform.
    choices=dict(FIXES)
    if p['demo']:
        choices.pop('claim')
        if f['topic']!='cuff':choices.pop('source')
    if f['wait']>=3:choices.pop('wait')
    return choices
def check_return(p,k,fields,db=None):
    back=p.get('returns',{}).get(k)
    if not back:return
    original=one(P,back['id'],db)
    reason=back['kind']
    if reason=='wait' and fields['wait']<=original['wait']:
        raise Problem('请把作答时间从 2 秒延长到 3 秒，必要时补入更长的近景。',409)
    if reason=='claim':
        if original['signature']==signature(p,k):raise Problem('请先重新核准事实、补入替换镜头或调整答案。',409)
    elif original.get('creative',{}).get(reason)==fields[reason] or original['signature']==signature(p,k):
        label={'wait':'选择另一个留时时长','opening':'换一句开头','source':'换镜头或调整原片区间','format':'调整字幕、配音、配乐或尺寸'}[reason]
        raise Problem('退回的问题还没有改变，请'+label+'。',409)
def ready(p,k):
    s=story(p,k)
    if not p['batch'] or s['missing'] or not s['answer']:raise Problem('先分题写稿，再补齐本题用到的已核画面。',409)
    check_copy(p,s)
    for r in s['dependencies']:validate_source(p,p['slots'][r])
    return s
def caption(p,s):
    key=s['key']
    suffix=' · 合成配音' if p['prefs'][key]['voice']!='none' else ''
    caution='不作购买依据。' if p['demo'] or p.get('illustration') or p.get('link',{}).get('practice') else '仅展示外观。'
    return s['question']+'\n\n'+s['lines'][-1]+'\n\n'+p['notice']+suffix+'。'+caution+'\n#衬衫细节 #'+TOPICS[key]['tip']
def check_copy(p,s):
    detail_links.check(p,[*s['lines'],caption(p,s),TOPICS[s['key']]['name'],MODES[p['mode']],'先找位置','看这里','看答案','下一条','现在数一数' if s['key']=='cuff' else '再看一眼'])
def public_film(p,r):
    reason=''
    try:auditable(p,r)
    except Problem as e:reason=str(e)
    return {**{k:r[k] for k in ('id','title','topic','created','duration','wait','interval','proof','voice','receipt','rank','segments')},
            'valid':not reason,'reason':reason,'reviewed':bool(r['reviewed'] and not reason),
            'caption':r.get('caption','') if not reason else '', 'rework':r.get('rework'),'parent':r.get('parent'),
            'fixes':fix_options(p,r)}
def topics_for(p):
    candidates=[story(p,k) for k in TOPICS]
    for s in candidates:
        try:check_copy(p,s)
        except Problem as ex:s['issue']=str(ex)
    return candidates
def view(p):
    fs=many(P,p['id'])
    # An unavailable take must not continue to supply a factual answer, even in a draft.
    bad={}
    for k,a in p['slots'].items():
        try:validate_source(p,a)
        except Problem as e:bad[k]=str(e)
    shown={**p,'slots':{k:a for k,a in p['slots'].items() if k not in bad}} if bad else p
    return dict(case=shown,unavailable=bad,scripts=topics_for(shown),movies=[public_film(p,f) for f in fs],
        account_items=detail_links.catalog(),link_issue=detail_links.problem(p),fixes=FIXES,
        catalog={k:{n:v for n,v in a.items() if n!='answers'} for k,a in topic_table(p).items()},
        roles=ROLES,modes=MODES,projects=[{k:i[k] for k in ('name','sku','demo','id')} for i in many(K)],
        model=intelligence.ready(),task=BUSY.get(p['id']))
@router.get('/details')
def desk():return FileResponse(ROOT/'static/detail.html')
@router.get('/api/detail')
def state(pid:str=''):
    if pid:return view(one(K,pid))
    with conn(True) as db:
        existing=many(K,c=db,limit=1)
        p=existing[0] if existing else save(K,new_case(True,{}),db)
    return view(p)
@router.post('/api/detail/new')
def make_project(body:dict=Body(...)):
    p=new_case(body.get('demo') is True,body)
    with conn(True) as db:
        if body.get('link') is not None:detail_links.bind(p,body['link'],db)
        save(K,p,db)
    return view(p)
@router.get('/api/detail/{pid}/job')
def progress(pid:str):return BUSY.get(safeid(pid),{'busy':False})
@router.get('/api/detail/{pid}/source/{role}/{aid}')
def show(pid:str,role:str,aid:str):
    p=one(K,pid)
    a=p['slots'].get(pick(role,ROLES,'部位'))
    if not a or a['id']!=aid:raise Problem('此处的素材已更换。',404)
    return FileResponse(validate_source(p,a),media_type='video/mp4')
def rect_for(values,k):
    if not isinstance(values,list) or len(values)!=4:raise Problem('请在画面中标记要看的位置。')
    x,y,w,h=[number(v,0,1,'选区') for v in values]
    if w<.012 or h<.01 or x+w>1.001 or y+h>1.001:raise Problem('请在画面内框选主体。')
    if y<.105 or y+h>.716:raise Problem('选区与说明或字幕可能重合，请重选完整可见的部位或换一段素材。')
    if k=='cuff' and (w<.05 or w>.55 or not .52<=w/(h*16/9)<=1.9):raise Problem('请只框一颗完整的圆扣。扣面至少占画面宽度的 5%，并保留周围袖缘。')
    return [x,y,w,h]
def confirm_asset(p,role,body):
    a=p['slots'].get(role)
    if not a or a['id']!=body.get('id') or a.get('builtin'):raise Problem('请先选择自己的对应原片。',409)
    if any(body.get(k) is not True for k in ('rights','same','clear')):raise Problem('请逐项核对授权、同款同色和所选区间。')
    def boundary(key,description,edge):
        number(body.get(key),0,a['frames']/FPS+.0005,description)
        frame=float(body[key])*FPS
        # The editor displays seconds to 3 places. Restore the exact displayed frame.
        if abs(frame-round(frame))<=FPS*.0005+1e-9:return round(frame)
        return edge(frame)
    first=boundary('start','入点',math.ceil)
    last=boundary('end','出点',math.floor)
    last=min(last,a['frames'])
    if last-first<ROLES[role][2]*FPS:raise Problem(f'保留至少 {ROLES[role][2]} 秒的连续原片。')
    answer=int(number(body.get('answer'),0,len(TOPICS[role]['labels'])-1,'观察答案',True)) if role in TOPICS else -1
    rect=rect_for(body.get('rect'),role) if role in TOPICS else []
    validate_source(p,a)
    a.update(start=first,end=last,answer=answer,rect=rect,by='本人核准 · 同款同色',time=now(),checked=True,approval_id=uid())
def choose(p,role,body):
    action=body.get('action')
    if action=='mode':
        mode=pick(body.get('mode'),MODES,'目标')
        if p['mode']!=mode:
            p['purpose_id']=uid()
            p.pop('suggestions',None)
        p['mode']=mode
        return '切换用途为'+MODES[p['mode']]+'，沿用不促销的要求'
    if action=='batch':
        p['batch']=True
        return '按三个独立问题整理候选，缺镜处留空'
    if action=='use_suggestion':
        k=pick(role,TOPICS,'题目')
        if not p.get('suggestions') or p['suggestions']['id']!=body.get('id'):raise Problem('建议已变化，请再核对。',409)
        choice=p['suggestions']['choices'][k]
        if p['prefs'][k]['hook']!=choice['hook']:p.setdefault('cut_ids',{})[k]=uid()
        p['prefs'][k]['hook']=choice['hook']
        check_copy(p,story(p,k))
        p['batch']=True
        return '人工采用'+TOPICS[k]['name']+'开头 · '+topic_table(p)[k]['hooks'][choice['hook']]
    if action=='style':
        k=pick(role,TOPICS,'题目');a=body.get('options')
        if not isinstance(a,dict):raise Problem('缺少本题的制作要求。')
        prior=p['prefs'][k]
        p['prefs'][k]=dict(hook=int(number(a.get('hook'),0,2,'开头',True)),
            wait=int(number(a.get('wait'),2,3,'留时',True)),width=int(pick(str(a.get('width')),('720','1080'),'尺寸')),
            skin=pick(a.get('skin'),('ink','sage'),'字幕'),voice=pick(a.get('voice'),('none','ting'),'配音'),
            music=pick(a.get('music'),('none','linen'),'音乐'))
        if prior!=p['prefs'][k]:p.setdefault('cut_ids',{})[k]=uid()
        return '更新'+TOPICS[k]['name']+'的开头或制作要求'
    role=pick(role,ROLES,'部位')
    p.pop('suggestions',None)
    if action=='omit':
        if role not in p['slots']:raise Problem('该镜头已经移出，请刷新。')
        p['slots'].pop(role)
        return '本次不用'+ROLES[role][0]+'，重查相关成片'
    if action=='supplement' and p['demo']:
        p['slots'][role]=builtin(role,body.get('long') is True)
        return '补入已核准示例 · '+p['slots'][role]['filename']
    if action=='approve':
        confirm_asset(p,role,body)
        return '人工确认'+ROLES[role][0]+'的区间与用途'
    if action=='uncheck' and not p['demo'] and role in p['slots']:
        p['slots'][role]['checked']=False
        return '撤销'+ROLES[role][0]+'的核准，相关成片停止交接'
    raise Problem('操作与项目类型不符。')
@router.post('/api/detail/{pid}/change')
def change(pid:str,body:dict=Body(...)):
    with conn(True) as db:
        p=one(K,pid,db);checkrev(p,body.get('rev'))
        if body.get('action')=='refresh_link':
            if not p.get('link') or not detail_links.problem(p):raise Problem('没有需更新的账号款色。',409)
            ref=body.get('link')
            detail_links.bind(p,ref,db)
            note='核对了更新的账号和款色，相关成片需重新制作'
        else:note=choose(p,body.get('role'),body)
        record(p,note,'本机规则' if body.get('action')=='batch' else '人工操作')
        save(K,p,db)
    return view(p)

@router.post('/api/detail/{pid}/coach')
def coach(pid:str,body:dict=Body(...)):
    p=one(K,pid);checkrev(p,body.get('rev'));detail_links.check(p)
    for a in p['slots'].values():validate_source(p,a)
    advice=detail_coach.suggest(p,[story(p,k) for k in TOPICS],topic_table(p))
    with conn(True) as db:
        latest=one(K,pid,db);checkrev(latest,p['rev']);detail_links.check(latest)
        latest['suggestions']=dict(**advice,when=now(),id=uid())
        record(latest,'本机编导给出三条开头建议，等待选择',advice['model'])
        save(K,latest,db)
    return view(latest)


@router.post('/api/detail/{pid}/clip')
def upload(pid:str,role:str=Form(...),rev:int=Form(...),file:UploadFile=File(...)):
    p=one(K,pid);checkrev(p,rev)
    if p['demo']:raise Problem('演示项目不能混用实物原片，请选“我的衬衫”。')
    k=pick(role,ROLES,'镜头')
    suffix=Path(file.filename or '').suffix.lower()
    if suffix not in ('.mov','.mp4','.m4v'):raise Problem('上传一段 MOV、M4V 或 MP4 视频。')
    with tempfile.TemporaryDirectory(dir=TEMP) as tmp:
        src=Path(tmp)/('in'+suffix);dest=Path(tmp)/'clip.mp4'
        with src.open('wb') as f:
            size=0
            for chunk in iter(lambda:file.file.read(1024**2),b''):
                size+=len(chunk)
                if size>300*1024**2:raise Problem('每段请控制在 300 MB 以内。',413)
                f.write(chunk)
        if size<40:raise Problem('没有收到完整视频。')
        m=metadata(src,True)
        if not ROLES[k][2]<=m['duration']<=60 or not (1<=m['fps']<=240) or m['width']*m['height']>36000000:
            raise Problem(f'请选 {ROLES[k][2]}～60 秒可解码视频。')
        if not m['width'] or m['width']>=m['height']:raise Problem('请用竖屏原片，保留完整的衣物和细节。')
        if m['fps']<12:raise Problem('请使用每秒至少 12 帧的连续视频。')
        h=checksum(src)
        if any(h==a.get('source_hash') for r,a in p['slots'].items() if r!=k):raise Problem('这条原片已用于其他部位，请提供对应的独立取景。')
        filtergraph=(HDR_TO_SDR if m['hdr'] else '')+'fps=24,scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=0xf1eee5,setsar=1,format=yuv420p'
        ff('-xerror','-threads','3','-format_whitelist','mov,mp4,m4a,3gp,3g2,mj2',*ff_input(src),'-map','0:V:0','-map_metadata','-1','-an','-sn','-dn','-vf',filtergraph,'-c:v','libx264','-preset','veryfast','-crf','16','-threads','3','-g','24','-movflags','+faststart',dest)
        mm=metadata(dest,True)
        if (mm['frames'] or 0)<ROLES[k][2]*FPS:raise Problem('实际解码帧数不足，请延长原片。')
        a=dict(id=uid(),role=k,hash=checksum(dest),source_hash=h,filename=txt(Path(file.filename).name,200),start=0,end=mm['frames'],frames=mm['frames'],answer=-1,checked=False,rect=[],by='本机转码 · 待核',time=now())
        if any(a['hash']==it['hash'] for r,it in p['slots'].items() if r!=k):
            raise Problem('转码后与另一处镜头相同，请换用独立画面。')
        userdir(pid).mkdir(exist_ok=True,parents=True)
        with conn(True) as db:
            p=one(K,pid,db);checkrev(p,rev)
            dest.replace(source(p,a))
            p['slots'][k]=a
            p.pop('suggestions',None)
            if any(path.stat().st_size==size and checksum(path)==h for path in DEMO.glob('*.mp4')):
                p.update(illustration=True,notice='三维示意 · 非实物试穿')
            record(p,'导入'+ROLES[k][0]+'，尚未核准','本机转码')
            save(K,p,db)
    return view(p)

def prompt_vision(p,k):
    # Independent, local only. No returned model text may sign off a shot.
    a=p['slots'].get(k)
    if not a:raise Problem('缺少这个角度。')
    f=validate_source(p,a); imgs=[]
    for part in (.16,.5,.84):
        sec=(a['start']+part*(a['end']-a['start']))/FPS
        jpg=ff('-ss',f'{sec:.4f}',*ff_input(f),'-frames:v','1','-vf','scale=324:576','-q:v','3','-c:v','mjpeg','-f','image2pipe','pipe:1')
        import base64
        imgs.append(base64.b64encode(jpg).decode())
    schema=intelligence.obj({'view':{'type':'string','enum':['whole','collar','hem','cuff','move','other']},'observation':intelligence.STR})
    desc='你看到按时间排列的三帧。仅依据可见内容，在 whole 整件、collar 领尖、hem 下摆、cuff 袖口近景、move 跨部位、other 不清楚中选一项。用不超过四十个汉字写你能看到的部位和看不清的地方。不根据静帧假设人物动作，不推断面料或工艺，不依据门襟扣推断袖扣。'
    data=intelligence.chat(desc,schema,imgs,n=255,temp=0)
    guess=pick(data.get('view'),[*ROLES,'other'],'本机模型返回的部位')
    obs=txt(data.get('observation'),160)
    if not obs:raise Problem('模型未给出观察依据，请人工回看。')
    return dict(id=a['id'],view=guess,observation=obs,model=intelligence.MODEL,when=now(),points=[round((a['start']+x*(a['end']-a['start']))/FPS,2) for x in (.16,.5,.84)])
@router.post('/api/detail/{pid}/inspect')
def inspect(pid:str,body:dict=Body(...)):
    p=one(K,pid);checkrev(p,body.get('rev'));k=pick(body.get('role'),ROLES,'部位')
    if not intelligence.ready():raise Problem('本机视觉未就绪。可以人工核镜，没有自动判读结果。',409)
    try:
        candidate=prompt_vision(p,k)
        msg=ROLES[k][0]+'已给观察候选，仍需人工核准'
    except Problem as e:
        candidate=None;msg=ROLES[k][0]+'判读未成功，保留原核准和原记录。'+str(e)
    with conn(True) as db:
        saved=one(K,pid,db);checkrev(saved,p['rev'])
        if candidate:saved['seen'][candidate['id']]=candidate
        record(saved,msg,intelligence.MODEL);save(K,saved,db)
    return view(saved)

def min_shot(shots,a,role,n,pad=None,zoom=None,focus=None):
    if n<=0:return
    size=a['end']-a['start']
    if n>size:raise Problem(f'{ROLES[role][0]}需要 {n/FPS:.2f} 秒，当前可用 {size/FPS:.2f} 秒。请延长核准区间或换片。',409)
    start=shots[-1]['b'] if shots else 0
    shift=(size-n)//2 if pad is None else min(max(int(pad),0),size-n)
    row=dict(a=start,b=start+n,role=role,src=a['start']+shift,hash=a['hash'],checked=bool(a['checked']),label=ROLES[role][0])
    if zoom:row.update(zoom=zoom,focus=focus or [.5,.5])
    shots.append(row)

def arrange(folder,p,k,s,progress):
    opts=p['prefs'][k];assets=p['slots'];lines=s['lines']
    mode=opts['voice'];n_wait=opts['wait']*FPS
    voices=generate_voice(folder,dict(project='detail_'+p['id'],clips=[dict(text=t) for t in lines],options=dict(voice=mode,speed=1.05)),progress)
    def clip_time(i):
        if voices[i] is None:return math.ceil(max(1.35,len(lines[i].rstrip('？。'))/5.3)*FPS)
        return math.ceil(len(voices[i])/SAMPLES)
    mins=[2.32,2.35,2.12,1.85,1.96,2.43]
    lens=[max(frames(d),clip_time(i)+3) for i,d in enumerate(mins)]
    if sum(lens)+n_wait<FPS*15:lens[-1]+=FPS*15-sum(lens)-n_wait
    # Give the actual observation the whole prompt and the quiet response window.
    # If the answer is long, the tail may cut to the whole garment after the proof.
    target=assets[k];avail=target['end']-target['start']
    prove=lens[3]+n_wait
    if prove>avail:raise Problem(f'提问加留时要 {prove/FPS:.2f} 秒，核准片段只有 {avail/FPS:.2f} 秒，请补长镜头。',409)
    answer=max(0,min(lens[4],avail-prove))
    if answer<frames(.62):raise Problem(f'请让{ROLES[k][0]}多留一秒解释时间，或缩短留时。',409)
    held=lens[4]-answer
    if 0<held<frames(.52) and answer>=frames(1.26):held=frames(.52);answer=lens[4]-held
    shots=[];a=assets['whole']
    def shot(role,n,**kwargs):min_shot(shots,assets[role],role,n,**kwargs)
    shot('whole',lens[0],pad=0,zoom=[1,1.04] if p['demo'] else None)
    focus={'collar':[.5,.32],'hem':[.5,.655],'cuff':[.81,.6]}[k]
    shot('whole',lens[1],pad=lens[0],zoom=[1.16,1.33] if p['demo'] else None,focus=focus)
    if 'move' in s['dependencies']:
        move=assets['move'];mn=min(lens[2],move['end']-move['start'])
        if lens[2]>mn:
            if lens[2]-mn<frames(.45):mn=lens[2]-frames(.45)
            shot('whole',lens[2]-mn)
        shot('move',mn)
    else:
        # Show the area in context. No close-up or numbers are inferred from the wide shot.
        shot('whole',lens[2],pad=max(0,a['end']-a['start']-lens[2]),zoom=[1.16,1.47] if p['demo'] else None,focus=focus)
    shot(k,prove+answer)
    shot('whole',held+lens[5],pad=0,zoom=[1.035,1] if p['demo'] else None)
    length=shots[-1]['b']
    if length>FPS*20:raise Problem('解说超过 20 秒，换用另一个开头、缩短留时或使用仅字幕后再试。',409)
    pcm=np.zeros(length*SAMPLES,dtype=np.float32)
    stages=['先找位置',MODES[p['mode']],'看这里',TOPICS[k]['name'],'看答案','下一条']
    cues=[];pos=0;wait=None
    for i,(t,n) in enumerate(zip(lines,lens)):
        if i==4:wait=[pos,pos+n_wait];pos+=n_wait
        v=voices[i];at=pos*SAMPLES
        if v is not None:pcm[at:at+len(v)]=v
        cues.append(dict(t=round(pos/FPS,4),end=round((pos+n-1)/FPS,4),text=t,stage=stages[i]))
        pos+=n
    assert pos==length
    visible=spans(shots,k,wait[0],wait[1])
    if visible<n_wait:raise Problem('回答之前的连续画面不足，暂停生成。',409)
    if opts['music']=='linen':
        music=score_music('linen',length/FPS)[:len(pcm)]
        # Music also rests while the viewer is invited to count.
        i,j=[s*SAMPLES for s in wait];pad=SR//5
        music[i-pad:i]*=np.linspace(1,0,pad);music[i:j]=0;music[j:j+pad]*=np.linspace(0,1,pad)
        pcm+=music*(.38 if mode=='none' else .21)
    title=TOPICS[k]['question']
    copy=caption(p,s)
    edl=dict(timer='现在数一数' if k=='cuff' else '再看一眼',fps=FPS,length=length,width=opts['width'],shots=shots,cues=cues,wait=wait,skin=opts['skin'],
             title=title,topic=TOPICS[k]['name'],copy=copy,notice=p['notice'],cover_at=(wait[0]+wait[1])//2,poster_at=frames(1),voice=mode,music=opts['music'],
             rules='从第 0 帧起，终点不包含在内。框选属于人工核准。画面比对不替代人判断部位和答案。',
             evidence={role:{field:a[field] for field in ('hash','start','end','by','time','rect','approval_id') if field in a} for role,a in assets.items() if role in s['dependencies']},
             method='本机规则分题与编排，核准片段直接取材',sku=p['sku'],rev=p['rev'],project=p['id'])
    return edl,pcm


def verify_wait(folder,paths,edl,key):
    """Check the actual encoded video against every approved frame during the wait."""
    lo,hi=edl['wait'];item=next(s for s in edl['shots'] if s['a']<=lo and s['b']>=hi and s['role']==key)
    if hi-lo<2*FPS:raise Problem('等待时间不足两秒，不能交接。',409)
    cap=cv2.VideoCapture(str(folder/FILES['film']));src=cv2.VideoCapture(str(paths[key]))
    w=edl['width'];h=w*16//9
    bad=0;diffs=[];energy=[];local_diffs=[];before=None
    x,y,rw,rh=edl['evidence'][key]['rect']
    roi=np.s_[round(y*h):round((y+rh)*h),round(x*w):round((x+rw)*w)]
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES,lo)
        src.set(cv2.CAP_PROP_POS_FRAMES,item['src']+lo-item['a'])
        for i in range(lo,hi):
            ok,a=cap.read();ok2,b=src.read()
            if not ok or not ok2:raise Problem('取不到完整对照画面。',409)
            b=area_for_check(b,w,h)
            # Only look between the disclosure and lower text. Count evidence is signed by a person.
            def crop(y):
                return cv2.cvtColor(cv2.resize(y[int(h*.125):int(h*.71)],(216,232),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            u=crop(a);v=crop(b)
            if before is not None:energy.append(float(cv2.absdiff(before,v).mean()))
            before=v
            delta=float(cv2.absdiff(u,v).mean());diffs.append(delta)
            local=float(cv2.absdiff(a[roi],b[roi]).mean())
            local_diffs.append(local)
            if delta>9 or v.std()<1.2 or not math.isfinite(local) or local>12:bad+=1
    finally:cap.release();src.release()
    if bad:raise Problem('成片与核准原片的关键画面无法逐帧对上，请复核来源。',409)
    changes=sum(d>.012 for d in energy)
    if changes<math.ceil(len(energy)/4):raise Problem('留时段的变化很少，可能是定格或过于静止。请复查并补一段缓慢、清楚的活动画面。',409)
    dur=hi-lo
    from .sound import samples
    signal=samples(folder/FILES['film'])
    central=signal[lo*SAMPLES+960:hi*SAMPLES-960]
    if len(central)<dur*SAMPLES-2000 or float(np.max(np.abs(central)))>.018:
        raise Problem('倒计时与声音有重叠，先复听后再交接。',409)
    return dict(frames=dur,mae=round(max(diffs),3),quiet=round(len(central)/SR,3),changed_pairs=changes,
            start=round(lo/FPS,4),end=round(hi/FPS,4),threshold=9,source=key,region_mae=round(max(local_diffs),3),region_limit=12,
            origin='逐帧比对中部灰度、人工选框内的彩色画面和音轨中段。没有自动证明物体、颜色、数量或授权。')
def area_for_check(frame,w,h):
    from .detail_film import area
    return area(frame,w,h)
def auditable(p,f):
    if f.get('rework'):raise Problem('本版已退回。'+f['rework']['reason']+'，请改好后重新制作。',409)
    if signature(p,f['topic'])!=f['signature']:raise Problem('镜头、核准或稿件有变化，请重剪这道题。',409)
    ready(p,f['topic'])
    directory=film_dir(f['id'])
    for k,h in f['files'].items():
        path=directory/FILES[k]
        try:ok=path.is_file() and not path.is_symlink() and checksum(path)==h
        except OSError:ok=False
        if not ok:raise Problem('本版文件已改变，需重做。',409)
    return directory

@router.post('/api/detail/{pid}/return')
def send_back(pid:str,body:dict=Body(...)):
    with conn(True) as db:
        p=one(K,pid,db);checkrev(p,body.get('rev'))
        f=one(P,body.get('film',''),db)
        if f['project']!=pid or f['receipt']!=body.get('receipt'):raise Problem('没有匹配的成片版本。',409)
        if f.get('rework'):raise Problem('这版已经退回。',409)
        k=f['topic'];reason=pick(body.get('reason'),FIXES,'返修原因')
        if reason not in fix_options(p,f):
            raise Problem('已是最长的 3 秒。请检查镜头清晰度或调整开头。' if reason=='wait' else
                          '示例的事实与这个镜头固定。请用“我的衬衫”核准自己的镜头。',409)
        if signature(p,k)!=f['signature'] or k in p.get('returns',{}):
            raise Problem('这版已不是当前方案，请刷新后核对正在修改的片子。',409)
        point=number(body.get('point'),0,f['duration'],'返修秒数')
        note=txt(body.get('note'),180)
        info=dict(id=f['id'],rank=f['rank'],when=now(),reason=FIXES[reason],kind=reason,point=point,note=note)
        f.update(rework=info,reviewed=False)
        save(P,f,db)
        p.setdefault('returns',{})[k]=info
        # A second export of the exact same draft must not keep its old approval.
        p.setdefault('cut_ids',{})[k]=uid()
        if reason=='claim' and k in p['slots']:
            p['slots'][k]['checked']=False
            p.pop('suggestions',None)
        record(p,f"{TOPICS[k]['name']} · 退回第 {f['rank']} 版 · {point:.2f} 秒 · {FIXES[reason]} "+note)
        save(K,p,db)
    return view(p)
@router.post('/api/detail/{pid}/make')
def produce(pid:str,body:dict=Body(...)):
    p=one(K,pid);checkrev(p,body.get('rev'));k=pick(body.get('topic'),TOPICS,'题目')
    if body.get('checked') is not True:raise Problem('请先核对将要制作的口播与镜头。')
    if not GUARD.acquire(False):raise Problem('另一个细节短片正在制作，请稍后重试。',409)
    def update(n,text):BUSY[pid]={'busy':True,'progress':max(n,BUSY.get(pid,{}).get('progress',0)),'step':text}
    try:
        update(3,'重新核对原片与用词')
        s=ready(p,k);sig=signature(p,k);fields=creative_fields(p,k)
        check_return(p,k,fields)
        paths={role:validate_source(p,p['slots'][role]) for role in s['dependencies']}
        fid=uid();dst=film_dir(fid)
        if shutil.disk_usage(OUTPUT).free<330*1024**2:raise Problem('请至少预留 330 MB 空间。')
        with tempfile.TemporaryDirectory(dir=OUTPUT,prefix='detail-work-') as tmp:
            folder=Path(tmp); edl,pcm=arrange(folder,p,k,s,update)
            back=p.get('returns',{}).get(k)
            if back and back['kind']=='source':
                def used(rows):return [(row['role'],row['hash'],row['src'],row['b']-row['a']) for row in rows]
                if used(one(P,back['id'])['segments'])==used(edl['shots']):
                    raise Problem('调整的区间没有改变实际入剪的片段。请移动选区或更换这条原片。',409)
            run_film(folder,paths,edl,pcm,update)
            update(95,'逐帧比对回答前的画面')
            rec=verify_wait(folder,paths,edl,k)
            edl['check']=rec; (folder/FILES['plan']).write_text(json.dumps(edl,ensure_ascii=False,indent=2),encoding='utf-8')
            pack(folder)
            hashes={k:checksum(folder/v) for k,v in FILES.items()}
            r=dict(id=fid,project=pid,topic=k,title=edl['title'],caption=edl['copy'],creative=fields,signature=sig,duration=edl['export']['duration'],wait=rec['frames']/FPS,
                   interval=edl['wait'],proof=rec,reviewed=False,voice=edl['voice'],files=hashes,segments=edl['shots'],receipt=edl['export']['sha256'])
            with conn(True) as db:
                current=one(K,pid,db)
                if signature(current,k)!=sig or current.get('returns',{}).get(k)!=p.get('returns',{}).get(k):
                    raise Problem('制作期间这一题的资料或稿件改变了，未写回旧结果。',409)
                ready(current,k)
                check_return(current,k,fields,db)
                if k in current.get('returns',{}):
                    returned=current['returns'].pop(k)
                    if returned['kind']!='claim' and r['receipt']==one(P,returned['id'],db)['receipt']:
                        raise Problem('新旧成片完全相同，请实际修改后再制片。',409)
                    r['parent']={k:returned[k] for k in ('id','rank','kind','point','reason')}
                r['rank']=1+sum(x['topic']==k for x in many(P,pid,db))
                # Windows cannot move an open TemporaryDirectory out of a context if any encoder is live.
                dst.mkdir(mode=0o700)
                try:
                    for file in FILES.values():(folder/file).replace(dst/file)
                    save(P,r,db)
                    record(current,f"{TOPICS[k]['name']} · 第 {r['rank']} 版，已编码并逐帧比对，等待人工验片",'本机合成')
                    save(K,current,db)
                except Exception:
                    shutil.rmtree(dst,ignore_errors=True)
                    raise
    finally:
        BUSY.pop(pid,None);GUARD.release()
    return {**view(current),'made':fid}
@router.post('/api/detail/{pid}/review')
def sign(pid:str,body:dict=Body(...)):
    with conn(True) as db:
        p=one(K,pid,db);checkrev(p,body.get('rev'))
        f=one(P,body.get('film',''),db)
        if f['project']!=pid or f['receipt']!=body.get('receipt'):raise Problem('没有匹配的成片版本。',409)
        auditable(p,f)
        if any(body.get(q) is not True for q in ('subject','timing','copy')):raise Problem('请逐项核对部位、留时和文案。')
        number(body.get('time'),0,f['duration'],'复看位置')
        point=float(body['time'])
        if not f['interval'][0]/FPS<=point<f['interval'][1]/FPS:raise Problem('请定位到留时区间内，确认当时展示的部位。',409)
        f.update(reviewed=True,review_time=point,reviewed_at=now())
        save(P,f,db);record(p,'本地验片通过 · '+f['title']+' · '+f['receipt'][:8]);save(K,p,db)
    return view(p)
@router.get('/api/detail/{pid}/files/{fid}/{kind}')
def download(pid:str,fid:str,kind:str):
    k=pick(kind,FILES,'文件');p=one(K,pid);f=one(P,fid)
    if f['project']!=pid:raise Problem('成片不属于当前项目。',404)
    if not f['reviewed'] and k not in ('film','cover'):raise Problem('需先回看片中依据，再做本地交接。',409)
    folder=auditable(p,f)
    latest=one(K,pid)
    if signature(latest,f['topic'])!=f['signature'] or one(P,fid).get('rework'):raise Problem('核对期间项目已改动，请重新验片。',409)
    check_copy(latest,story(latest,f['topic']))
    return FileResponse(folder/FILES[k],filename=None if k in ('film','cover') else FILES[k],
                        headers={'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-store'})

