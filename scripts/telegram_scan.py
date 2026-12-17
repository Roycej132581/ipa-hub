"""Read public Telegram previews; corroborate only pre-approved official sources.
Never download Telegram attachments, repost message text, or bypass restrictions.
"""
import json,pathlib,datetime,urllib.request,urllib.parse,re,sys
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'site'/'catalog.json'
CHANNELS=['ae86_ok','ae86_ios','iosrxwy','iOS_TrollStore']
ADS=re.compile(r'广告合作|广告投放|广告位招租|商务合作|商务推广|有偿推广|付费推广|赞助广告|代理招商|招代理|推广返佣|开户链接|注册返利|充值返利|博彩|赌场|体育投注|接广告|广告联系|推广链接|赞助商[:：]|(?:^|\s)[#＃]广告(?:\s|$)|\b(?:paid promotion|sponsored post|advertise with us|affiliate link|casino|sports betting)\b',re.I)
UNAUTHORIZED=re.compile(r'内购破解|破解付费|付费破解|解锁会员|解锁付费|付费解锁|盗版|盗版激活码|premium unlocked|pirated|cracked paid',re.I)
def rejection(post):
    text=' '.join(post['text'])
    if ADS.search(text):return 'ad'
    if UNAUTHORIZED.search(text):return 'rights'
    return ''
class Preview(HTMLParser):
    def __init__(self,channel):
        super().__init__(convert_charrefs=True)
        self.channel=channel;self.posts=[];self.post=None;self.depth=0;self.text_depth=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);classes=a.get('class','').split()
        if tag=='div':
            if self.post is None and 'tgme_widget_message' in classes:
                p=a.get('data-post','')
                if re.fullmatch(re.escape(self.channel)+r'/[0-9]+',p,re.I):
                    self.post={'id':p,'text':[],'links':[]};self.depth=1;self.text_depth=0
                return
            if self.post is not None:
                self.depth+=1
                if 'tgme_widget_message_text' in classes:self.text_depth=self.depth
        if self.post is not None and self.text_depth and tag=='a' and a.get('href'):
            self.post['links'].append(a['href'])
    def handle_endtag(self,tag):
        if self.post is None or tag!='div':return
        if self.depth==self.text_depth:self.text_depth=0
        self.depth-=1
        if self.depth==0:self.posts.append(self.post);self.post=None
    def handle_data(self,s):
        if self.post is not None and self.text_depth:self.post['text'].append(s)
def canonical(s):
    try:
        u=urllib.parse.urlsplit(s)
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443):return ''
        return 'https://'+u.hostname.lower()+u.path.rstrip('/')
    except (TypeError,ValueError,AttributeError):return ''
def official_match(app,href):
    u=canonical(href)
    if not u:return False
    if any(u==canonical(v.get('url','')) for v in app.get('versions',[])):return True
    src=app.get('source','')
    if src.startswith('GitHub: '):
        repo=src[8:]
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):return False
        base='https://github.com/'+repo.lower()
        l=u.lower()
        return l==base or l in (base+'/releases',base+'/releases/latest') or l.startswith(base+'/releases/tag/')
    if src=='UTM':
        return u in ('https://github.com/utmapp/UTM','https://github.com/utmapp/UTM/releases','https://getutm.app','https://alt.getutm.app')
    if src=='AltStore' and app.get('name')=='AltStore':
        return u in ('https://altstore.io','https://github.com/rileytestut/AltStore','https://github.com/rileytestut/AltStore/releases')
    return False
def match(posts,apps):
    matched={}
    for p in posts:
        if rejection(p):continue
        for a in apps:
            if any(official_match(a,h) for h in p['links']):
                matched[a['id']]=p['id'].split('/')[0]
    return matched
def fetch(channel,before=None):
    target='https://t.me/s/'+channel+('?before='+str(before) if before else '')
    req=urllib.request.Request(target,headers={'User-Agent':'Mozilla/5.0 IPA-Hub/1.6'})
    with urllib.request.urlopen(req,timeout=12) as r:
        if canonical(r.geturl()).lower()!=target.split('?')[0].lower():raise ValueError('unexpected preview redirect')
        raw=r.read(3000001)
        if len(raw)>3000000:raise ValueError('preview too large')
    parser=Preview(channel);parser.feed(raw.decode('utf-8','replace'))
    if not parser.posts and before is None:raise ValueError('no readable public messages')
    return parser.posts
def history(channel,reader=fetch):
    unique={}
    cursor=None
    pages=0
    for _ in range(5):
        try:
            batch=reader(channel,cursor)
        except Exception as exc:
            if not unique:
                raise
            print(channel,'partial history:',type(exc).__name__)
            return list(unique.values()),pages,True
        previous=len(unique)
        for post in batch:
            number=int(post['id'].split('/')[-1])
            if number>0 and (cursor is None or number<cursor):
                unique.setdefault(number,post)
        if len(unique)==previous:
            break
        pages+=1
        cursor=min(unique)
        if cursor==1:
            break
    return list(unique.values()),pages,False

def candidates(posts,apps):
    known={a.get('source','')[8:].lower() for a in apps if a.get('source','').startswith('GitHub: ')}
    known.add('utmapp/utm')
    found=set()
    for post in posts:
        if rejection(post):
            continue
        for link in post['links']:
            url=canonical(link)
            m=re.fullmatch(r'https://github\.com/([a-z0-9-]+/[a-z0-9_.-]+)/releases(?:/download/[^/]+/[^/]+\.ipa|/latest|/tag/[^/]+)?',url,re.I)
            if not m or m[1].split('/')[-1] in ('.','..'):
                continue
            if not (url.lower().endswith('.ipa') or re.search(r'\bipa\b',' '.join(post['text']),re.I)):
                continue
            if m[1].lower() not in known and not any(official_match(a,link) for a in apps):
                found.add(m[1].lower())
    return sorted(found)[:50]

def scan():
    data=json.loads(OUT.read_text());apps=data.get('apps',[])
    for a in apps:a.pop('telegramSources',None)
    statuses=[]
    for channel in CHANNELS:
        st={'channel':channel,'state':'unavailable','messages':0,'matches':0,'adsFiltered':0,'rightsFiltered':0}
        try:
            posts,pages,partial=history(channel)
            found=match(posts,apps)
            st.update(pages=pages,partial=partial,candidates=candidates(posts,apps))
            for a in apps:
                if a['id'] in found:a.setdefault('telegramSources',[]).append(channel)
            st.update(state='ok',messages=len(posts),matches=len(found),adsFiltered=sum(rejection(p)=='ad' for p in posts),rightsFiltered=sum(rejection(p)=='rights' for p in posts))
        except Exception as ex:
            st['reason']='redirect' if 'redirect' in str(ex) else 'empty' if 'no readable' in str(ex) else 'network'
            print(channel,'public preview unavailable:',type(ex).__name__)
        statuses.append(st)
    data['telegram']={'checked':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mode':'official-link-match','channels':statuses}
    OUT.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def test():
    p=Preview('ae86_ios')
    p.feed('<div class="tgme_widget_message" data-post="ae86_ios/1"><div class="tgme_widget_message_text">Official <a href="https://github.com/SideStore/SideStore/releases">release</a></div><div>ignore <a href="https://bad.test/x.ipa">other</a></div></div><div class="tgme_widget_message" data-post="ae86_ios/2"><div class="tgme_widget_message_text">付费破解 <a href="https://github.com/Other/App/releases">release</a></div></div>')
    apps=[{'id':'side','source':'GitHub: SideStore/SideStore','versions':[]},{'id':'other','source':'GitHub: Other/App','versions':[]}]
    assert len(p.posts)==2 and len(p.posts[0]['links'])==1
    assert match(p.posts,apps)=={'side':'ae86_ios'}
    assert not official_match(apps[0],'https://github.com/SideStore/SideStore-fake/releases')
    assert not official_match(apps[0],'https://evil.test/SideStore/SideStore/releases')
    assert not official_match(apps[0],'https://github.com/SideStore/SideStore/issues/1')
    assert rejection({'text':['去广告、开源修改版']})==''
    assert rejection({'text':['广告合作 联系客服']})=='ad'
    assert rejection({'text':['#广告 推广']})=='ad'
    assert rejection({'text':['内购破解 解锁会员']})=='rights'
    assert match([{'id':'ae86_ios/3','text':['开源修改版，去广告'],'links':['https://github.com/SideStore/SideStore/releases']}],apps)=={'side':'ae86_ios'}
    assert match([{'id':'ae86_ios/4','text':['开源修改版'],'links':['https://unknown.test/mod.ipa']}],apps)=={}
    def page(channel,cursor):
        if cursor==2:raise TimeoutError()
        return [{'id':channel+'/'+str(i)} for i in ([4,3] if cursor is None else [3,2])]
    rows,pages,partial=history('example',page)
    assert len(rows)==3 and pages==2 and partial
    assert history('example',lambda c,n:rows)[1:]==(1,False)
    sample={'text':['IPA'],'links':['https://github.com/New/App/releases/latest','https://github.com.evil.test/Fake/App/releases','https://github.com/SideStore/SideStore/releases/latest']}
    assert candidates([sample,sample],apps)==['new/app']
    assert candidates([dict(sample,text=['#广告 IPA'])],apps)==[]
    assert official_match(apps[0],sample['links'][-1])
    print('Telegram preview parser, ad separation and official-source tests passed')
if __name__=='__main__':
    test() if '--self-test' in sys.argv else scan()

