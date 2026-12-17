import asyncio, contextlib, hashlib, hmac, io, json, os, pathlib, plistlib
import re, secrets, shutil, sqlite3, subprocess, sys, tempfile, threading, time, zipfile
from fastapi import FastAPI, Depends, Header, HTTPException, UploadFile, Form
from fastapi.responses import FileResponse
from PIL import Image
from starlette.concurrency import run_in_threadpool

BASE=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'scripts'))
import hub, sync
os.umask(0o077)
HOME=pathlib.Path(os.getenv('IPA_HOME',pathlib.Path.home()/'.local/share/ipa-server'))
HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
KEY=HOME/'admin.key'
if not KEY.exists():KEY.write_text(secrets.token_urlsafe(32))
TOKEN=KEY.read_text().strip()
if len(TOKEN)<32:raise RuntimeError('Invalid admin key')
CONFIG=HOME/'sources.json'
CAT=HOME/'catalog.json'
for src,dest in [(hub.CONFIG,CONFIG),(BASE/'site/catalog.json',CAT),(BASE/'site/translations.json',HOME/'translations.json')]:
    if not dest.exists() and src.exists():shutil.copyfile(src,dest)
lock=threading.RLock()
job=threading.Lock()
status={'state':'等待同步'}
MAX=int(os.getenv('IPA_MAX_MB','1024'))*1048576
LIMIT=int(os.getenv('IPA_QUOTA_MB','4096'))*1048576

def connect():
    return sqlite3.connect(HOME/'packages.db')
with contextlib.closing(connect()) as db:
    db.execute('create table if not exists packages(sha text primary key, bid text, version text, metadata text, unique(bid,version))')
    db.commit()

with contextlib.closing(connect()) as db:
    db.executescript("""
    create table if not exists tg_cursor(peer integer primary key,last integer);
    create table if not exists tg_status(id integer primary key,label text,stamp integer,until_ts integer);
    create table if not exists tg_items(
        id integer primary key, peer integer, msg integer, channel text, doc text,
        name text, bytes integer, category text, stamp integer,
        state text default 'pending',unique(peer,msg));
    create index if not exists tg_state on tg_items(state,stamp);
    """)

def guard(authorization:str=Header(default='')):
    if not hmac.compare_digest(authorization.encode(),('Bearer '+TOKEN).encode()):
        raise HTTPException(401,'管理密钥无效')

def refresh():
    if not job.acquire(False):return
    status.update(state='同步中')
    try:
        with tempfile.TemporaryDirectory(dir=HOME) as s:
            root=pathlib.Path(s)
            shutil.copytree(BASE/'scripts',root/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
            (root/'site').mkdir()
            with lock:
                cfg=CONFIG.read_bytes()
                (root/'scripts/sources.json').write_bytes(cfg)
            for path in (CAT,HOME/'translations.json'):
                if path.exists():shutil.copyfile(path,root/'site'/path.name)
            for script in ('sync','telegram_scan','translate'):
                subprocess.run([sys.executable,str(root/'scripts'/(script+'.py'))],check=True,timeout=900)
            data=json.loads((root/'site/catalog.json').read_text())
            if not data['apps'] or not any(x['state']=='ok' for x in data['status']):raise ValueError('empty')
            with lock:
                if CONFIG.read_bytes()!=cfg:raise ValueError('changed')
                for path in (HOME/'translations.json',CAT):
                    (root/'site'/path.name).replace(path)
        status.update(state='同步完成',last=int(time.time()))
    except Exception as exc:
        status.update(state='同步失败，保留旧目录 · '+type(exc).__name__)
    finally:job.release()

@contextlib.asynccontextmanager
async def lifespan(app):
    async def loop():
        while True:
            await asyncio.to_thread(refresh)
            await asyncio.sleep(3600)
    t=asyncio.create_task(loop()) if os.getenv('IPA_TIMER','1')=='1' else None
    yield
    if t:t.cancel()

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
auth=[Depends(guard)]
@app.middleware("http")
async def preflight(request,call_next):
    from fastapi.responses import JSONResponse
    if request.url.path.startswith('/api/'):
        try:guard(request.headers.get('authorization',''))
        except HTTPException:return JSONResponse({'detail':'管理密钥无效'},401)
        if request.method in ('PUT','POST'):
            limit=MAX+1048576 if request.url.path=='/api/packages' else 65536
            length=request.headers.get('content-length','')
            if not length.isdecimal() or int(length)>limit:
                return JSONResponse({'detail':'请检查请求长度或文件大小'},413)
    response=await call_next(request)
    if request.url.path.startswith('/api/'):response.headers['Cache-Control']='no-store'
    return response
@app.get('/')
def index():return FileResponse(BASE/'site/index.html')
@app.get('/admin')
@app.get("/admin.html")
def admin():return FileResponse(BASE/'server/admin.html',headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"})

@app.get('/catalog.json')
def catalog():
    data=json.loads(CAT.read_text())
    with contextlib.closing(connect()) as db:
        grouped={}
        for row, in db.execute('select metadata from packages order by rowid desc'):
            item=json.loads(row)
            key=item['id'].lower()
            if key in grouped:grouped[key]['versions'].extend(item['versions'])
            else:grouped[key]=item
    # Keep developer releases available alongside local versions.
    for original in list(data['apps']):
        if original['id'].lower() in grouped:
            copy=dict(original)
            copy['id']='upstream:'+original['id']
            data['apps'].append(copy)
    data['apps']=list(grouped.values())+[a for a in data['apps'] if a['id'].lower() not in grouped]
    return data

@app.get('/api/state',dependencies=auth)
def state():
    data=json.loads(CAT.read_text())
    with contextlib.closing(connect()) as db:
        files=[dict(sha=k,name=json.loads(v)['name'],version=ver) for k,v,ver in db.execute('select sha,metadata,version from packages')]
    return dict(status=status,sources=json.loads(CONFIG.read_text()),files=files,discovery=data.get('discovery',[]))

@app.put('/api/sources',dependencies=auth)
def save(rows:list[dict]):
    with lock:
        tmp=CONFIG.with_suffix('.tmp')
        try:
            if len(rows)>40 or len(json.dumps(rows))>50000:raise ValueError()
            tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
            projects=sync.PROJECTS.copy()
            sources=sync.SOURCES.copy()
            hub.configure(projects,sources,tmp)
            if len(projects)+len(sources)!=len(sync.PROJECTS)+len(sync.SOURCES)+len(rows):raise ValueError()
            tmp.replace(CONFIG)
        except (ValueError,TypeError,AttributeError):raise HTTPException(400,'请检查来源格式、数量或重复项目')
    return state()

@app.post('/api/sync',dependencies=auth)
def trigger():
    if job.locked():raise HTTPException(409,'同步正在进行')
    threading.Thread(target=refresh,daemon=True).start()
    return {'state':'已启动'}

def inspect_ipa(path):
    with zipfile.ZipFile(path) as z:
        files=z.infolist()
        main=[f for f in files if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist',f.filename)]
        if len(main)!=1 or main[0].file_size>1048576 or len(files)>50000:raise ValueError()
        info=plistlib.loads(z.read(main[0]))
        prefix=main[0].filename[:-10]
        bid=info['CFBundleIdentifier']
        if not re.fullmatch('[a-zA-Z0-9.-]{2,200}',bid):raise ValueError()
        name=info.get('CFBundleDisplayName') or info.get('CFBundleName') or bid
        ver=str(info.get('CFBundleShortVersionString') or info['CFBundleVersion'])
        if not ver or len(ver)>80 or not isinstance(name,str):raise ValueError()
        exe=info['CFBundleExecutable']
        if '/' in exe or z.getinfo(prefix+exe).file_size<4:raise ValueError()
        icon=None
        for f in sorted(files,key=lambda f:f.file_size,reverse=True):
            if f.filename.startswith(prefix) and re.fullmatch(r'(?:app)?icon[^/]*\.png',f.filename[len(prefix):],re.I) and f.file_size<2000000:
                try:
                    with Image.open(io.BytesIO(z.read(f)),formats=['PNG']) as image:
                        if max(image.size)>2048:continue
                        image.thumbnail((256,256))
                        buf=io.BytesIO()
                        image.convert('RGBA').save(buf,'PNG')
                        icon=buf.getvalue()
                        break
                except (ValueError,OSError,Image.DecompressionBombError):pass
        return bid,name[:100],ver,str(info.get('MinimumOSVersion','')),icon

def store(stream,category,origin=None):
    h=hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=HOME,delete=False) as temp:
        path=pathlib.Path(temp.name)
    try:
        with path.open('wb') as out:
            while chunk:=stream.read(1024*1024):
                if out.tell()+len(chunk)>MAX:raise HTTPException(413,'文件超出上限')
                h.update(chunk)
                out.write(chunk)
        try:bid,name,ver,ios,icon=inspect_ipa(path)
        except Exception:raise HTTPException(400,'无法识别 IPA 主程序或版本信息')
        key=h.hexdigest()
        url='/packages/'+key
        version=dict(version=ver,url=url+'.ipa',sha256=key,size=path.stat().st_size,minOS=ios,date=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),linkState='ok')
        item=dict(name=name,id=bid,category=category[:30] or '其他应用',source='本地存储',sourceURL='',developer=bid,icon=url+'.png' if icon else '',versions=[version],description='站点管理员上传的安装包。')
        if origin:
            version['telegram']=origin
            item['description']='频道原包 · 管理员已确认分发许可。'
            item['telegramSources']=[origin['post'].split('/')[0]]
        with lock,contextlib.closing(connect()) as db,db:
            db.execute('begin immediate')
            if db.execute('select 1 from packages where sha=? or (bid=? and version=?)',(key,bid,ver)).fetchone():raise HTTPException(409,'此版本已存在')
            if sum(p.stat().st_size for p in HOME.glob('*.ipa'))+path.stat().st_size>LIMIT:raise HTTPException(413,'本地存储额度不足')
            if icon:(HOME/(key+'.png')).write_bytes(icon)
            path.replace(HOME/(key+'.ipa'))
            db.execute('insert into packages values(?,?,?,?)',(key,bid,ver,json.dumps(item)))
        return item
    finally:path.unlink(missing_ok=True)

@app.post('/api/packages',dependencies=auth)
def upload(file:UploadFile,authorized:bool=Form(False),category:str=Form('其他应用')):
    if not authorized:raise HTTPException(400,'需确认有分发许可')
    return store(file.file,category)

@app.delete('/api/packages/{key}',dependencies=auth)
def remove(key:str):
    if not re.fullmatch('[a-f0-9]{64}',key):raise HTTPException(404)
    with lock,contextlib.closing(connect()) as db,db:
        db.execute('begin immediate')
        row=db.execute('select metadata from packages where sha=?',(key,)).fetchone()
        if row:
            origin=json.loads(row[0])['versions'][0].get('telegram')
            if origin:
                channel,msg=origin['post'].split('/')
                db.execute("update tg_items set state='removed' where channel=? and msg=? and state='published'",(channel,int(msg)))
        db.execute('delete from packages where sha=?',(key,))
        for ext in ('.ipa','.png'):(HOME/(key+ext)).unlink(missing_ok=True)
    return {'ok':True}

@app.get('/packages/{name}')
def download(name:str):
    if not re.fullmatch(r'[a-f0-9]{64}\.(ipa|png)',name) or not (HOME/name).is_file():raise HTTPException(404)
    return FileResponse(HOME/name,filename=name if name.endswith('.ipa') else None,headers={'X-Content-Type-Options':'nosniff'})


@app.get('/api/telegram',dependencies=auth)
def telegram(q:str='',page:int=0):
    with contextlib.closing(connect()) as db:
        db.row_factory=sqlite3.Row
        state=db.execute('select * from tg_status where id=1').fetchone()
        term=q[:100].strip().lstrip('@')
        args=(term,term)
        where=" where instr(lower(name),lower(?)) or instr(lower(channel),lower(?))"
        count=db.execute('select count(*) from tg_items'+where,args).fetchone()[0]
        rows=db.execute('select id,channel,msg,name,bytes,category,state from tg_items'+where+
            ' order by stamp desc,id desc limit 30 offset ?',(*args,max(0,min(page,100000))*30))
        return {'status':dict(state) if state else None,'count':count,'rows':[dict(x) for x in rows]}

@app.post('/api/telegram/{key}',dependencies=auth)
def approve(key:int,authorized:bool=Form(False)):
    if not authorized:raise HTTPException(400,'未确认分发许可')
    with contextlib.closing(connect()) as db,db:
        changed=db.execute("update tg_items set state='queued' where id=? and state in ('pending','space','retry','removed')",(key,))
        if not changed.rowcount:raise HTTPException(409,'记录已变化，请刷新')
    return {'queued':True}
