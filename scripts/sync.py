import json,re,urllib.request,urllib.parse,pathlib,datetime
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
        apps.append(dict(id=bid,name=name,developer=str(a.get('developerName','')),description=str(a.get('subtitle') or a.get('localizedDescription') or '')[:200],category='实用工具' if source=='UTM' else CATEGORIES.get(a.get('category'),'其他应用'),icon=icon if https(icon) else '',source=source,sourceURL=url,versions=versions[:20]))
    return apps
def sync():
    old=json.loads(OUT.read_text()) if OUT.exists() else {'apps':[]};results=[];status=[]
    for name,url,hosts in SOURCES:
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'IPA-Hub/1.0','Accept':'application/json'})
            with urllib.request.urlopen(req,timeout=25) as r:
                raw=r.read(8000001)
                if len(raw)>8000000:raise ValueError('feed too large')
                if not https(r.geturl()) or urllib.parse.urlsplit(r.geturl()).hostname!=urllib.parse.urlsplit(url).hostname:raise ValueError('unexpected redirect')
            parsed=parse(json.loads(raw),name,url,hosts)
            if not parsed:raise ValueError('empty validated catalog')
            results.extend(parsed);status.append({'name':name,'state':'ok'})
        except Exception as ex:
            print(name,str(ex));cached=[a for a in old['apps'] if a['source']==name];results.extend(cached);status.append({'name':name,'state':'cached' if cached else 'failed'})
    seen={}
    for a in results:seen.setdefault(a['id'],a)
    updated=datetime.datetime.now(datetime.timezone.utc).isoformat() if any(s['state']=='ok' for s in status) else old.get('updated')
    OUT.write_text(json.dumps({'updated':updated,'status':status,'apps':list(seen.values())},ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':sync()
