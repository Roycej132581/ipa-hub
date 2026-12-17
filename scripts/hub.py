"""Approved extensions, release discovery and bounded link checks."""
import concurrent.futures as futures
import ipaddress, json, pathlib, re, socket, urllib.request as req, urllib.error
from urllib.parse import urlsplit, quote

CONFIG=pathlib.Path(__file__).with_name('sources.json')
REPO=r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+'
def validate(row):
    if not isinstance(row,dict) or not re.fullmatch(r'[^\x00-\x1f]{1,60}',row.get('name','')):
        raise ValueError('请填写名称')
    if row.get('repo'):
        if not re.fullmatch(REPO,row['repo']) or row['repo'].split('/')[1] in ('.','..'):
            raise ValueError('请填写 owner/repo')
    else:
        u=urlsplit(row.get('url',''))
        if u.scheme!='https' or not u.hostname or u.netloc!=u.hostname or u.query or u.fragment or not re.fullmatch(r'[a-z0-9.-]+\.[a-z]+',u.hostname):
            raise ValueError('请输入不含密钥的 HTTPS 订阅地址')
        if u.hostname in ('github.com','api.github.com'):
            raise ValueError('请使用 GitHub 项目类型')
    return row

class NoRedirect(req.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def custom_feed(url):
    host=urlsplit(url).hostname
    if any(not ipaddress.ip_address(r[4][0]).is_global for r in socket.getaddrinfo(host,443)):
        raise ValueError('non-public host')
    with req.build_opener(NoRedirect).open(url,timeout=12) as r:
        raw=r.read(4000001)
        if len(raw)>4000000:raise ValueError('size')
        return json.loads(raw)

def configure(projects, sources, path=CONFIG):
    rules={}
    seen={p['repo'].lower() for p in projects}
    for row in json.loads(path.read_text()):
        validate(row)
        if row.get('repo'):
            repo=row['repo']
            if repo.lower() in seen:continue
            seen.add(repo.lower())
            projects.append(dict(repo=repo,id='github:'+repo.lower(),name=row['name'],
                category=row.get('category') or '其他应用',description=row.get('description') or '',
                pattern=r'[^/]+\.ipa'))
        else:
            url=row['url']
            name='Feed: '+row['name']
            if name in rules:raise ValueError('duplicate feed')
            rules[name]=urlsplit(url).hostname
            sources.append((name,url,{rules[name]}))
    return dict(repos=sorted(seen),feeds=rules)

def check(url):
    # Only probe built-in hosts. Never follow a redirect to a signed or private URL.
    if urlsplit(url).hostname not in ('github.com','cdn.altstore.io'):
        return 'unknown'
    try:
        with req.build_opener(NoRedirect).open(req.Request(url,method='HEAD'),timeout=7) as r:
            return 'ok' if r.status==200 else 'unknown'
    except urllib.error.HTTPError as exc:
        if exc.code in (404,410):return 'missing'
        if exc.code in (301,302,303,307,308):
            target=urlsplit(exc.headers.get('Location',''))
            if target.scheme=='https' and target.hostname in ('release-assets.githubusercontent.com','objects.githubusercontent.com','github.com'):
                return 'redirect'
    except (OSError,ValueError):pass
    return 'unknown'

def discover(get_json,rules):
    try:
        result=get_json('https://api.github.com/search/repositories?q='+quote('topic:ipa language:Swift archived:false stars:>20')+'&sort=updated&per_page=15')
    except Exception:return None
    found=[]
    for item in result.get('items',[]):
        repo=item.get('full_name','')
        if not re.fullmatch(REPO,repo) or repo.lower() in rules['repos'] or item.get('fork'):continue
        try:
            rel=get_json('https://api.github.com/repos/'+repo+'/releases/latest')
            if not rel.get('prerelease') and not rel.get('draft') and any(a.get('name','').lower().endswith('.ipa') for a in rel.get('assets',[])):
                found.append(repo)
        except Exception:continue
        if len(found)>=5:break
    return found

def enrich(data,rules,get_json,old):
    data['rules']=rules
    data['format']=2
    versions=[a['versions'][0] for a in data['apps']]
    with futures.ThreadPoolExecutor(5) as pool:
        for v,state in zip(versions,pool.map(check,[v['url'] for v in versions])):
            v['linkState']=state
    items=discover(get_json,rules)
    data['discovery']=items if items is not None else old.get('discovery',[])
    data['discoveryCached']=items is None
    return data
