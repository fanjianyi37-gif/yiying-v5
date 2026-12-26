"""Small local document store. The only long transactions are short atomic commits."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, date
from pathlib import Path
import json, os, re, sqlite3, uuid
from typing import Any
import threading

ROOT = Path(__file__).resolve().parents[1]
LEGACY_HOME=(Path.home()/"Library/Application Support/YiyingStudio").resolve()
ACCOUNT_HOME=(Path.home()/"Library/Application Support/YiyingAccountStudio").resolve()
V3_HOME=((Path(os.environ.get("LOCALAPPDATA") or (Path.home()/"AppData/Local")) if os.name=="nt" else Path.home()/"Library/Application Support")/"YiyingStudioV3").resolve()
V4_HOME=V3_HOME.with_name("YiyingStudioV4")
HOME=Path(os.environ.get("YIYING_HOME",str(V4_HOME))).expanduser().resolve()
import unicodedata
def _related(x,y):
    left,right=([unicodedata.normalize("NFD",p).casefold() for p in base.parts] for base in (x,y))
    if left[:min(len(left),len(right))]==right[:min(len(left),len(right))]:return True
    return (x.exists() and any(p.exists() and x.samefile(p) for p in (y,*y.parents))
            or y.exists() and any(p.exists() and y.samefile(p) for p in (x,*x.parents)))
if _related(HOME,LEGACY_HOME) or _related(HOME,ACCOUNT_HOME) or _related(HOME,V3_HOME):
    raise RuntimeError("账号版须使用独立的数据目录，不能写入原工作台。")
for _part in ("media","exports","tmp","speech","studio.sqlite3","studio.sqlite3-wal","studio.sqlite3-shm","studio.sqlite3-journal",
              "service.json","running.lock","startup.lock","model-owner.json","studio.log","vision.log","studio.last.log","vision.last.log"):
    _loc=HOME/_part
    if _loc.is_symlink() or (_loc.is_file() and _loc.stat().st_nlink!=1) or _loc.resolve().parent!=HOME:
        raise RuntimeError("资料内部路径不能重定向到其他目录。")
MEDIA, OUTPUT, TEMP = HOME/"media", HOME/"exports", HOME/"tmp"
DB = HOME/"studio.sqlite3"
for folder in (HOME, MEDIA, OUTPUT, TEMP):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
BUNDLED=ROOT.parent/"bin"
_search=[str(BUNDLED)] if (BUNDLED/("ffmpeg.exe" if os.name=="nt" else "ffmpeg")).is_file() else []
_search+=([str(Path.home()/".local/bin"), "/usr/local/bin", "/opt/homebrew/bin"] if os.name!="nt" else [str(Path(os.environ.get("LOCALAPPDATA","."))/"Programs/Ollama")])
os.environ["PATH"] = os.pathsep.join([*_search,os.environ.get("PATH","")])
def tool(name):
    file=BUNDLED/(name+(".exe" if os.name=="nt" else ""))
    return str(file) if file.is_file() else name
KINDS = {"front":"正面试穿","side":"侧面 / 后背","detail":"领口 / 细节","cuff":"袖口 / 动作","display":"门店 / 陈列","look":"搭配 / 全身","other":"待分类"}
MODES = {"store":"实体门店","shop":"服饰电商"}
MUSIC = {"linen":"午后漫步","soda":"晴天节拍","none":"无配乐"}
VOICE = {"qwen":"本地 AI · 自然女声","ting":"婷婷 · 普通话","mei":"美佳 · 台湾普通话","original":"保留现场原声","none":"仅字幕"}
if os.name=="nt":
    VOICE.pop("mei",None)
    VOICE["ting"]="系统中文语音 · 需安装普通话语音包"
ASPECTS = {"720":"720 × 1280", "1080":"1080 × 1920"}
STYLE = {"plain":"简洁白字","accent":"重点色块","none":"不加字幕"}
class Problem(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code

def instance_home():
    import hashlib
    return hashlib.sha256((str(HOME)+"\0"+str(ROOT)).encode()).hexdigest()[:24]
def uid():return uuid.uuid4().hex[:20]
def now():return datetime.now().isoformat(timespec="seconds")
def dumps(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(",",":"))
def txt(s, n=200):
    if s is None:return ""
    if not isinstance(s,str):raise Problem("请填写文本。")
    s="".join(x for x in s if x.isprintable() or x in "\n\t").strip()
    if len(s)>n:raise Problem(f"内容超过 {n} 字，请精简后重试。")
    return s
def pick(v,valid,desc):
    if not isinstance(v,str) or v not in valid:raise Problem(f"请检查{desc}。")
    return v
def number(v,low,high,desc,integer=False):
    try: x=float(v)
    except (TypeError,ValueError,OverflowError):raise Problem(f"请填写有效的{desc}。")
    if isinstance(v,bool) or not low<=x<=high or (integer and not x.is_integer()):
        raise Problem(f"{desc}须在 {low} 至 {high} 之间"+("，请填整数。" if integer else "。"))
    return int(x) if integer else round(x,3)
def day(s):
    try:return date.fromisoformat(s).isoformat()
    except (ValueError,TypeError):raise Problem("请选择有效日期。")
def clock(s):
    if not isinstance(s,str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",s):raise Problem("请选择有效时刻。")
    return s
def safeid(s):
    if not isinstance(s,str) or not re.fullmatch("[a-zA-Z0-9_-]{1,45}",s):raise Problem("编号无效。")
    return s

_write_lock=threading.RLock()
@contextmanager
def conn(write=False):
    db=sqlite3.connect(DB, timeout=15)
    try:
        if write: db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally: db.close()
def setup():
    with conn() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS records (
         seq INTEGER PRIMARY KEY AUTOINCREMENT,
         kind TEXT NOT NULL, id TEXT NOT NULL, project TEXT NOT NULL, value TEXT NOT NULL,
         UNIQUE(kind,id));
        CREATE INDEX IF NOT EXISTS idx_kind ON records(kind,project,seq);
        CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
def save(kind,obj,c=None):
    if c is None:
        with conn(True) as cx:return save(kind,obj,cx)
    obj["updated"]=now()
    obj.setdefault("created",obj["updated"])
    c.execute("""INSERT INTO records(kind,id,project,value) VALUES(?,?,?,?)
    ON CONFLICT(kind,id) DO UPDATE SET value=excluded.value, project=excluded.project""",
        (kind,obj["id"],obj.get("project",obj["id"]),dumps(obj)))
    return obj
def one(kind,id,c=None,required=True):
    if c is None:
        with conn() as cx:return one(kind,id,cx,required)
    q=c.execute("SELECT value FROM records WHERE kind=? AND id=?",(kind,safeid(id))).fetchone()
    if q:return json.loads(q[0])
    if required: raise Problem("没有找到这条记录，请刷新工作台。",404)
def many(kind,project=None,c=None,limit=None):
    if c is None:
        with conn() as cx:return many(kind,project,cx,limit)
    args=[kind]
    query="SELECT value FROM records WHERE kind=?"
    if project is not None:query+=" AND project=?";args.append(safeid(project))
    query+=" ORDER BY seq DESC"
    if limit:query+=" LIMIT ?";args.append(limit)
    return [json.loads(r[0]) for r in c.execute(query,args)]
def remove(kind,id,c=None):
    if c is None:
        with conn(True) as cx:return remove(kind,id,cx)
    c.execute("DELETE FROM records WHERE kind=? AND id=?",(kind,safeid(id)))
def cached(key,value=None):
    with conn(value is not None) as c:
        if value is not None:c.execute("INSERT OR REPLACE INTO cache VALUES (?,?)",(key,dumps(value)));return value
        row=c.execute("SELECT value FROM cache WHERE key=?",(key,)).fetchone()
        return json.loads(row[0]) if row else None
def project_info(raw,original=None):
    if original and original.get("sample"):raise Problem("示例资料只读，请新建自己的商品。")
    base=original or {"id":uid(),"sample":False,"version":1}
    fields={"name":32,"brand":32,"city":24,"audience":120,"facts":300,"sizes":150,
            "price":60,"style":80,"avoid":180,"instructions":600,"shop_cta":72,"store_cta":72}
    out={**base,**{k:txt(raw.get(k,base.get(k,"")),n) for k,n in fields.items()}}
    if not out["name"]:raise Problem("先给这件商品起个名称。")
    from .apparel import BOOKS
    out["category"]=pick(raw.get("category",base.get("category","auto")),["auto",*BOOKS],"服饰分类")
    out["time"]=clock(raw.get("time",base.get("time","19:30")))
    return out
def profile_summary(p,mode):
    name=p["name"]; city=p.get("city","")
    from .apparel import strategy
    fit=strategy(p)
    focus=p["audience"] or ("到店试穿前想确认版型的人" if mode=="store" else "网购前会核对尺码和细节的人")
    return {"target":focus,
     "objective":("引导"+city+"顾客咨询试穿，记录咨询与到店数") if mode=="store" else "帮助选款选码，记录商品点击和订单数",
     "questions":[fit["ask"],"换个角度看，和预期的样子一样吗？","去门店试穿要准备什么？"] if mode=="store" else
      [f"{name}的局部设计是什么样？",fit["ask"],"尺码表应该对照哪几个数据？"],
     "basis":"依据商品资料和场景规则生成的受众假设，尚未用真实顾客数据验证。"}

