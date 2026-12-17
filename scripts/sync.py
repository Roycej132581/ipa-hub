import json,re,urllib.error,urllib.request,urllib.parse,pathlib,datetime,concurrent.futures,os
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'site'/'catalog.json'
SOURCES=[('AltStore','https://cdn.altstore.io/file/altstore/apps.json',{'cdn.altstore.io'}),('UTM','https://alt.getutm.app/',{'github.com'})]
CATEGORIES={'games':'游戏娱乐','utilities':'实用工具','productivity':'效率办公','social':'社交通讯','entertainment':'影音娱乐','lifestyle':'生活服务','developer':'开发工具','other':'其他应用'}
def https(url):
    try:
        u=urllib.parse.urlsplit(url)
        return isinstance(url,str) and u.scheme=='https' and bool(u.hostname) and not u.username and not u.password
    except (ValueError,TypeError,AttributeError):return False
def download_ok(url,hosts):
    if not https(url):return False
    u=urllib.parse.urlsplit(url)
    return u.hostname in hosts and u.path.lower().endswith('.ipa') and (u.hostname!='github.com' or u.path.startswith('/utmapp/UTM/releases/download/'))
def restricted(a):
    return any(a.get(k) for k in ('beta','patreon','isHidden','hidden','isPaid','requiresPatreon'))
def parse(data,source,url,hosts):
    apps=[]
    for a in data.get('apps',[]):
        if not isinstance(a,dict) or restricted(a):continue
        bid=a.get('bundleIdentifier','');name=a.get('name','')
        if not isinstance(bid,str) or not isinstance(name,str) or not bid or not name or bid.lower().endswith('.beta'):continue
        versions=[]
        for v in a.get('versions') or [a]:
            if not isinstance(v,dict) or restricted(v):continue
            version=str(v.get('version',''));link=v.get('downloadURL')
            if not version or re.search(r'(beta|alpha|nightly|\brc\b|\d[bB]\d)',version,re.I) or not download_ok(link,hosts):continue
            size=v.get('size',0);size=size if type(size)==int and size>=0 else 0
            digest=v.get('sha256','');digest=digest if isinstance(digest,str) and re.fullmatch(r'[a-fA-F0-9]{64}',digest) else ''
            versions.append(dict(version=version,date=str(v.get('date',v.get('versionDate',''))),size=size,minOS=str(v.get('minOSVersion','')),url=link,sha256=digest))
        if not versions:continue
        versions.sort(key=lambda v:v['date'],reverse=True)
        icon=a.get('iconURL','')
        apps.append(dict(id=bid,name=name,developer=str(a.get('developerName','')),description=str(a.get('subtitle') or a.get('localizedDescription') or '')[:200],descriptionOriginal=str(a.get('localizedDescription') or a.get('subtitle') or '')[:1200],category='实用工具' if source=='UTM' else CATEGORIES.get(a.get('category'),'其他应用'),icon=icon if https(icon) else '',source=source,sourceURL=url,versions=versions[:20]))
    return apps
PROJECTS=json.loads("[{\"name\":\"SideStore\",\"repo\":\"SideStore/SideStore\",\"category\":\"签名与安装\",\"description\":\"应用侧载管理\",\"id\":\"com.SideStore.SideStore\",\"pattern\":\"^SideStore(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"LiveContainer\",\"repo\":\"LiveContainer/LiveContainer\",\"category\":\"签名与安装\",\"description\":\"iOS 应用容器\",\"id\":\"com.kdt.livecontainer\",\"pattern\":\"^LiveContainer(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"Feather\",\"repo\":\"CLARATION/Feather\",\"category\":\"签名与安装\",\"description\":\"设备端应用签名管理\",\"id\":\"thewonderofyou.Feather\",\"pattern\":\"^Feather(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"Provenance\",\"repo\":\"Provenance-Emu/Provenance\",\"category\":\"游戏模拟器\",\"description\":\"多平台游戏模拟器\",\"id\":\"org.provenance-emu.provenance\",\"pattern\":\"^Provenance(?:-iOS)?(?:-NoExtensions)?(?:[-_.][0-9][^/]*)?\\\\.ipa$\"},{\"name\":\"PPSSPP\",\"repo\":\"hrydgard/ppsspp\",\"category\":\"游戏模拟器\",\"description\":\"PSP 模拟器\",\"id\":\"org.ppsspp.ppsspp-free\",\"pattern\":\"^.*ppsspp.*\\\\.ipa$\"},{\"name\":\"iTorrent\",\"repo\":\"XITRIX/iTorrent\",\"category\":\"文件管理\",\"description\":\"文件传输客户端\",\"id\":\"com.xitrix.iTorrent2\",\"pattern\":\"^iTorrent(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"iSH\",\"repo\":\"ish-app/ish\",\"category\":\"开发工具\",\"description\":\"Linux Shell 环境\",\"id\":\"app.ish.iSH\",\"pattern\":\"^iSH(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"LBox\",\"repo\":\"Lolendor/LBox\",\"category\":\"实用工具\",\"description\":\"应用资源管理\",\"id\":\"Lolendor.LBox\",\"pattern\":\"^LBox(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"Flycast\",\"repo\":\"flyinghead/flycast\",\"category\":\"游戏模拟器\",\"description\":\"Dreamcast 模拟器\",\"id\":\"com.flyinghead.Flycast\",\"pattern\":\"^Flycast(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"DolphiniOS\",\"repo\":\"OatmealDome/dolphin-ios\",\"category\":\"游戏模拟器\",\"description\":\"GameCube 与 Wii 模拟器\",\"id\":\"github:oatmealdome/dolphin-ios\",\"pattern\":\"^DolphiniOS(?:[-_.][^/]*)?\\\\.ipa$\"},{\"name\":\"Pocket8\",\"repo\":\"jevonlipsey/pico-ios\",\"category\":\"游戏模拟器\",\"description\":\"PICO-8 游戏播放器\",\"id\":\"com.jevon.pocket8\",\"pattern\":\"^.*(?:Pocket8|pico).*\\\\.ipa$\"},{\"name\":\"Code App\",\"repo\":\"thebaselab/codeapp\",\"category\":\"开发工具\",\"description\":\"代码编辑器\",\"id\":\"thebaselab.VS-Code\",\"pattern\":\"^.*(?:codeapp|code[-_ ]app).*\\\\.ipa$\"},{\"name\":\"Yattee\",\"repo\":\"yattee/yattee\",\"category\":\"影音播放\",\"description\":\"视频播放器\",\"id\":\"stream.yattee.app\",\"pattern\":\"^.*yattee.*\\\\.ipa$\"},{\"name\":\"Oriel\",\"repo\":\"Ventspew/openoriel\",\"category\":\"浏览器\",\"description\":\"原生 WebKit 浏览器\",\"id\":\"net.inveil.oriel\",\"pattern\":\"^Oriel.*\\\\.ipa$\"},{\"name\":\"Ketch\",\"repo\":\"linroid/Ketch\",\"category\":\"文件管理\",\"description\":\"下载管理工具\",\"id\":\"github:linroid/ketch\",\"pattern\":\"^.*ketch.*\\\\.ipa$\"},{\"name\":\"NineFin\",\"repo\":\"LukeLeFox/NineFin\",\"category\":\"影音播放\",\"description\":\"旧版 iOS Jellyfin 客户端\",\"id\":\"github:lukelefox/ninefin\",\"pattern\":\"^.*ninefin.*\\\\.ipa$\"},{\"name\":\"PojavLauncher\",\"repo\":\"PojavLauncherTeam/PojavLauncher_iOS\",\"category\":\"游戏娱乐\",\"description\":\"Java 游戏启动器\",\"id\":\"net.kdt.pojavlauncher\",\"pattern\":\"^.*pojav.*\\\\.ipa$\"},{\"name\":\"Swiftfin\",\"repo\":\"jellyfin/Swiftfin\",\"category\":\"影音播放\",\"description\":\"Jellyfin 客户端\",\"id\":\"github:jellyfin/swiftfin\",\"pattern\":\"^.*swiftfin.*\\\\.ipa$\"},{\"name\":\"Moonlight\",\"repo\":\"moonlight-stream/moonlight-ios\",\"category\":\"游戏娱乐\",\"description\":\"游戏串流客户端\",\"id\":\"github:moonlight-stream/moonlight-ios\",\"pattern\":\"^.*moonlight.*\\\\.ipa$\"}]")
FEEDS={
    'Feather':('https://raw.githubusercontent.com/khcrysalis/Feather/refs/heads/main/app-repo.json','claration/feather'),
    'Flycast':('https://flyinghead.github.io/flycast-builds/altstore.json','flyinghead/flycast'),
    'iTorrent':('https://xitrix.github.io/iTorrent/AltStore.json','xitrix/itorrent'),
}
def get_json(url):
    req=urllib.request.Request(url,headers={'User-Agent':'IPA-Hub/1.1','Accept':'application/json'})
    if urllib.parse.urlsplit(url).hostname=='api.github.com' and os.environ.get('GITHUB_TOKEN'):
        req.add_unredirected_header('Authorization','Bearer '+os.environ['GITHUB_TOKEN'])
    with urllib.request.urlopen(req,timeout=15) as r:
        if not https(r.geturl()) or urllib.parse.urlsplit(r.geturl()).hostname!=urllib.parse.urlsplit(url).hostname:raise ValueError('unexpected redirect')
        raw=r.read(8000001)
        if len(raw)>8000000:raise ValueError('response too large')
        return json.loads(raw)
def upstream_ok(url,repo):
    if not https(url):return False
    u=urllib.parse.urlsplit(url)
    return u.hostname=='github.com' and u.path.lower().startswith('/'+repo.lower()+'/releases/download/') and u.path.lower().endswith('.ipa')
def release_project(p):
    repo=p['repo'];name=p['name'];url='https://github.com/'+repo+'/releases'
    releases=get_json('https://api.github.com/repos/'+repo+'/releases?per_page=20')
    # Stable releases can be buried beneath many nightly builds.
    if not any(not r.get('draft') and not r.get('prerelease') and
               any(upstream_ok(a.get('browser_download_url'),repo) for a in r.get('assets',[]))
               for r in releases):
        try:
            latest=get_json('https://api.github.com/repos/'+repo+'/releases/latest')
            if latest.get('tag_name') and not any(r.get('tag_name')==latest['tag_name'] for r in releases):
                releases.append(latest)
        except urllib.error.HTTPError as ex:
            if ex.code!=404:raise
    versions=[]
    for r in releases:
        tag=str(r.get('tag_name',''))
        if r.get('draft') or r.get('prerelease') or not tag or re.search(r'(beta|alpha|nightly|preview|(?:^|[-_.])rc[0-9]*)',tag,re.I):continue
        assets=[a for a in r.get('assets',[]) if a.get('state')=='uploaded' and upstream_ok(a.get('browser_download_url'),repo) and re.fullmatch(p['pattern'],a.get('name',''),re.I) and not re.search(r'(tvos|watchos|macos|visionos|debug|nightly|beta|alpha|simulator|trollstore|\\+sidestore)',a.get('name',''),re.I)]
        if not assets:continue
        assets.sort(key=lambda a:(a['name'].count('-'),len(a['name'])))
        if repo.lower()=='minh-ton/reynard-browser':
            for asset in assets:
                if asset['name'] not in ('Reynard.ipa','Reynard-Jailbroken.ipa'):continue
                versions.append(dict(version=tag.lstrip('vV'),date=r.get('published_at') or '',size=asset.get('size',0),minOS='',url=asset['browser_download_url'],versionKind='release',beta='beta' in (r.get('name') or '').lower(),variant='越狱版' if 'Jailbroken' in asset['name'] else '普通版'))
            continue
        a=assets[0];digest=a.get('digest') or ''
        versions.append(dict(version=tag.lstrip('vV'),date=r.get('published_at') or '',size=a.get('size',0),minOS='',url=a['browser_download_url'],sha256=digest[7:] if re.fullmatch(r'sha256:[a-fA-F0-9]{64}',digest) else '',versionKind='release'))
    if not versions:return None
    versions.sort(key=lambda v:v['date'],reverse=True)
    icon='https://github.com/'+repo.split('/')[0]+'.png?size=128';iconKind='developer'
    if name in FEEDS:
        try:
            feed,expected=FEEDS[name]
            for a in get_json(feed).get('apps',[]):
                if a.get('name')!=name:continue
                if https(a.get('iconURL')):icon=a['iconURL'];iconKind='app'
                for v in a.get('versions') or [a]:
                    if not restricted(a) and not restricted(v) and upstream_ok(v.get('downloadURL'),expected):
                        for x in versions:
                            if x['url']==v['downloadURL']:
                                x['minOS']=str(v.get('minOSVersion',''));x['version']=str(v.get('version',x['version']));x['versionKind']='app'
                break
        except Exception as ex:print(name,'icon metadata',str(ex))
    original=p['description']
    try:
        meta=get_json('https://api.github.com/repos/'+repo)
        original=str(meta.get('description') or original)[:1200]
    except Exception as ex:print(name,'description metadata',str(ex))
    return dict(summaryZh=p['description'] if p.get('description') and p['id'].startswith('github:') else '',id=p['id'],name=name,developer=repo.split('/')[0],description=p['description'],descriptionOriginal=original,category=p['category'],icon=icon,iconKind=iconKind,source='GitHub: '+repo,sourceURL=url,versions=versions[:10])
def sync():
    import hub
    rules=hub.configure(PROJECTS,SOURCES)
    old=json.loads(OUT.read_text()) if OUT.exists() else {'apps':[]};results=[];status=[]
    for name,url,hosts in SOURCES:
        try:
            feed=hub.custom_feed(url) if name.startswith('Feed: ') else get_json(url)
            parsed=parse(feed,name,url,hosts)
            if name.startswith('Feed: '):
                parsed=[a for a in parsed if all(urllib.parse.urlsplit(v['url']).netloc in hosts and not any(c in v['url'] for c in ('\\','\n','\r')) for v in a['versions'])]
                for a in parsed:
                    if urllib.parse.urlsplit(a['icon']).hostname not in hosts:a['icon']=''
            if not parsed:raise ValueError('empty validated catalog')
            results.extend(parsed);status.append({'name':name,'state':'ok'})
        except Exception as ex:
            print(name,str(ex));cached=[a for a in old['apps'] if a['source']==name];results.extend(cached);status.append({'name':name,'state':'cached' if cached else 'failed'})
    def refresh(p):
        source='GitHub: '+p['repo']
        try:
            item=release_project(p)
            return ([item] if item else []),{'name':p['name'],'state':'ok' if item else 'empty'}
        except Exception as ex:
            print(p['name'],str(ex))
            cached=[a for a in old['apps'] if a['source']==source]
            return cached,{'name':p['name'],'state':'cached' if cached else 'failed'}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for items,st in pool.map(refresh,PROJECTS):
            results.extend(items);status.append(st)
    for a in results:
        if a['name'] in ('Delta','Provenance','PPSSPP','Flycast','DolphiniOS','Pocket8'):a['category']='游戏模拟器'
        if a['name'] in ('AltStore','SideStore','Feather','LiveContainer'):a['category']='签名与安装'
    seen={}
    for a in results:seen.setdefault(a['id'].lower(),a)
    updated=datetime.datetime.now(datetime.timezone.utc).isoformat() if any(s['state']=='ok' for s in status) else old.get('updated')
    data=hub.enrich({'updated':updated,'status':status,'apps':list(seen.values())},rules,get_json,old)
    temp=OUT.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    temp.replace(OUT)
    (OUT.parent/"sources.json").write_bytes(hub.CONFIG.read_bytes())
if __name__=='__main__':sync()

