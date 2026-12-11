"""Read public Telegram previews; corroborate only pre-approved official sources.
Never download Telegram attachments, repost message text, or bypass restrictions.
"""
import json,pathlib,datetime,urllib.request,urllib.parse,re,sys
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'site'/'catalog.json'
CHANNELS=['ae86_ok','ae86_ios','iosrxwy','iOS_TrollStore']
BLOCK=re.compile(r'破解|去广告|解锁会员|解锁付费|内购破解|盗版|激活码|付费解锁|体育博彩|赌场|博彩|cracked|pirated|premium unlocked|modded|hack(ed)?\s+ipa',re.I)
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
        return l==base or l==base+'/releases' or l.startswith(base+'/releases/tag/')
    if src=='UTM':
        return u in ('https://github.com/utmapp/UTM','https://github.com/utmapp/UTM/releases','https://getutm.app','https://alt.getutm.app')
    if src=='AltStore' and app.get('name')=='AltStore':
        return u in ('https://altstore.io','https://github.com/rileytestut/AltStore','https://github.com/rileytestut/AltStore/releases')
    return False
def match(posts,apps):
    matched={}
    for p in posts:
        if BLOCK.search(' '.join(p['text'])):continue
        for a in apps:
            if any(official_match(a,h) for h in p['links']):
                matched[a['id']]=p['id'].split('/')[0]
    return matched
def fetch(channel):
    target='https://t.me/s/'+channel
    req=urllib.request.Request(target,headers={'User-Agent':'Mozilla/5.0 IPA-Hub/1.3'})
    with urllib.request.urlopen(req,timeout=12) as r:
        if canonical(r.geturl()).lower()!=target.lower():raise ValueError('unexpected preview redirect')
        raw=r.read(3000001)
        if len(raw)>3000000:raise ValueError('preview too large')
    parser=Preview(channel);parser.feed(raw.decode('utf-8','replace'))
    if not parser.posts:raise ValueError('no readable public messages')
    return parser.posts
def scan():
    data=json.loads(OUT.read_text());apps=data.get('apps',[])
    for a in apps:a.pop('telegramSources',None)
    statuses=[]
    for channel in CHANNELS:
        st={'channel':channel,'state':'unavailable','messages':0,'matches':0}
        try:
            posts=fetch(channel);found=match(posts,apps)
            for a in apps:
                if a['id'] in found:a.setdefault('telegramSources',[]).append(channel)
            st.update(state='ok',messages=len(posts),matches=len(found))
        except Exception as ex:
            print(channel,'public preview unavailable:',type(ex).__name__)
        statuses.append(st)
    data['telegram']={'checked':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mode':'official-link-match','channels':statuses}
    OUT.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def test():
    p=Preview('ae86_ios')
    p.feed('<div class="tgme_widget_message" data-post="ae86_ios/1"><div class="tgme_widget_message_text">Official <a href="https://github.com/SideStore/SideStore/releases">release</a></div><div>ignore <a href="https://bad.test/x.ipa">other</a></div></div><div class="tgme_widget_message" data-post="ae86_ios/2"><div class="tgme_widget_message_text">破解 <a href="https://github.com/Other/App/releases">release</a></div></div>')
    apps=[{'id':'side','source':'GitHub: SideStore/SideStore','versions':[]},{'id':'other','source':'GitHub: Other/App','versions':[]}]
    assert len(p.posts)==2 and len(p.posts[0]['links'])==1
    assert match(p.posts,apps)=={'side':'ae86_ios'}
    assert not official_match(apps[0],'https://github.com/SideStore/SideStore-fake/releases')
    assert not official_match(apps[0],'https://evil.test/SideStore/SideStore/releases')
    assert not official_match(apps[0],'https://github.com/SideStore/SideStore/issues/1')
    print('Telegram preview parser and filtering tests passed')
if __name__=='__main__':
    test() if '--self-test' in sys.argv else scan()
