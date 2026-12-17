"""Read public Telegram previews; corroborate only pre-approved official sources.
Never download Telegram attachments, repost message text, or bypass restrictions.
"""
import concurrent.futures
import json,pathlib,datetime,urllib.request,urllib.parse,re,sys
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'site'/'catalog.json'
CHANNELS="""ae86_ok ae86_ios iosrxwy iOS_TrollStore
abcios iosjumo iparxwy ibilibili tossichannel link_hyrule_channel iokhk wxfx8 jianjiaoPD
iapps IPAOMTK ipahubdl iOS_Programs ipacentral lPAUniverse HIZ_IPA_IOS theipabox
appbankRU ipaworldd ipswguru amaryt ipafire appsiphone1 jtisvn trollersteamvn
ipastore_ir IPA_FILES_IOSs fileipa Planbreak appleAppsir ios778 Helper_iOS
iosboom3 SultanModsiOS zamanraheem tokermodipa helloworld_1024""".split()
ADS=re.compile(r'广告合作|广告投放|广告位招租|商务合作|商务推广|有偿推广|付费推广|赞助广告|代理招商|招代理|推广返佣|开户链接|注册返利|充值返利|博彩|赌场|体育投注|接广告|广告联系|推广链接|赞助商[:：]|(?:^|\s)[#＃]广告(?:\s|$)|\b(?:paid promotion|sponsored post|advertise with us|affiliate link|casino|sports betting)\b',re.I)
UNAUTHORIZED=re.compile(r'内购破解|破解付费|付费破解|解锁会员|解锁付费|付费解锁|盗版|盗版激活码|premium unlocked|pirated|cracked paid',re.I)
def rejection(post):
    text=' '.join(post['text']+post.get('file',[]))
    if ADS.search(text):return 'ad'
    if UNAUTHORIZED.search(text) or re.search(r'破解|解锁(?:版|高级|永久|订阅|专业)|会员版|免内购|付费版免费|砸壳|crack(?:ed)?|decrypted|premium[ +_-]*(?:mod|unlock)|pro[ _-]*unlocked|взлом|مهكر',text,re.I):return 'rights'
    return ''
class Preview(HTMLParser):
    fields={'tgme_widget_message_text':'text','tgme_widget_message_document_title':'file',
            'tgme_widget_message_document_extra':'size','tgme_widget_message_document_size':'size'}
    def __init__(self,channel):
        super().__init__(convert_charrefs=True)
        self.channel=channel
        self.title=''
        self.posts=[]
        self.post=None
        self.stack=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta' and a.get('property')=='og:title':
            title=' '.join((a.get('content') or '').split())
            if re.search('[一-龥]',title) and len(title)<=48 and not re.search(r'@|https?:|t\.me/',title,re.I):
                self.title=title
        classes=(a.get('class') or '').split()
        if self.post is None:
            if tag!='div' or 'tgme_widget_message' not in classes:return
            p=a.get('data-post') or ''
            if not re.fullmatch(re.escape(self.channel)+r'/[0-9]{1,16}',p,re.I):return
            self.post=dict(id=p,text=[],links=[],file=[],size=[],photo='',date='',hidden=False)
            self.stack=[]
        if tag=='div':
            field=next((self.fields[c] for c in classes if c in self.fields),None)
            if field in ('file','size'):self.post[field].append('')
            self.stack.append(field or (self.stack[-1] if self.stack else None))
        if any('unsupported' in c or c=='tgme_widget_message_error' for c in classes):
            self.post['hidden']=True
        if tag=='time' and a.get('datetime'):
            self.post['date']=a['datetime'][:32]
        if any(c in classes for c in ('tgme_widget_message_photo_wrap','tgme_widget_message_document_thumb','tgme_widget_message_document_icon')):
            m=re.search(r"""url\(['"]?(https://cdn[0-9]+\.telesco\.pe/[^'"()\s]+)""",a.get('style') or '')
            if m:self.post['photo']=m[1][:1000]
        if self.stack and self.stack[-1]=='text':
            if tag=='a' and a.get('href'):self.post['links'].append(a['href'])
            if tag=='br':self.post['text'].append('\n')
    def handle_endtag(self,tag):
        if self.post is None or tag!='div':return
        self.stack.pop()
        if not self.stack:
            self.posts.append(self.post)
            self.post=None
    def handle_data(self,s):
        if self.post and self.stack and self.stack[-1]:
            field=self.stack[-1]
            if field in ('file','size'):self.post[field][-1]+=s
            else:self.post[field].append(s)

def category(text):
    for pattern,label in [('音乐|播放器音频|music|音频','音乐播放'),('漫画|阅读|小说|reader','阅读工具'),
        ('模拟器|emulator','游戏模拟器'),('游戏|game','游戏娱乐'),('视频|影视|追剧|直播|哔哩|影音','影音播放'),
        ('相册|相机|修图|照片','照片管理'),('文件|下载器|解压','文件管理'),('聊天|微信|QQ|社交','社交通讯'),
        ('笔记|文档|办公','效率办公'),('签名|侧载','签名与安装')]:
        if re.search(pattern,text,re.I):return label
    return '其他应用'

def metadata(post):
    if rejection(post):return []
    text=''.join(post['text']).strip()
    docs=post.get('file',[])
    if len(docs)>1:
        return [item for i,doc in enumerate(docs) if doc.strip().lower().endswith('.ipa')
                for item in metadata(dict(post,file=[doc],size=post.get('size',[])[i:i+1]))]
    doc=''.join(docs).strip()
    size=''.join(post.get('size',[]))
    files=[]
    if doc.lower().endswith('.ipa'):
        files=[(doc,'attachment')]
    else:
        for href in post['links']:
            try:
                path=urllib.parse.unquote(urllib.parse.urlsplit(href).path)
            except ValueError:continue
            if path.lower().endswith('.ipa'):files.append((path.split('/')[-1],'link'))
        if not files:
            files=[(x,'caption') for x in re.findall(r'(?<![\w/])([\w+().@-]{2,110}\.ipa)(?!\w)',text,re.I)]
    output=[]
    for filename,kind in files[:8]:
        if len(filename)>150 or re.search(r'[/\\\x00-\x1f\u202a-\u202e\u2066-\u2069]',filename):continue
        stem=filename[:-4].strip()
        if not stem or not re.search(r'\w',stem):continue
        m=re.search(r'(?i)(?:^|[\s_\-\[(]|[a-z](?=v\d))v?(\d{1,4}(?:\.\d+){1,4})(?![.\d])',stem)
        version=m[1] if m else ''
        if not version:
            ver=re.search(r'(?i)(?:版本(?:号)?|version|\bv)\s*[:：]?\s*v?(\d+(?:\.\d+){1,4})',text)
            if ver:version=ver[1]
        title=stem[:m.start(1)].rstrip(' _-([') if m else stem
        if m and title.lower().endswith('v'):title=title[:-1].rstrip(' _-([')
        size_match=re.search(r'(?i)\d+(?:[.,]\d+)?\s*[KMG]i?B\b',size or text)
        summary=''
        if not version:
            alt=re.search(r'(?i)(?:v|(?<=[^0-9.]))(\d{1,3}\.\d+(?:\.\d+){0,2})',stem)
            if alt:version=alt[1]
        for line in text.splitlines():
            if re.match(r'^\s*(?:软件|应用|功能)?(?:介绍|简介|描述|说明)\s*[:：]',line):
                summary=line.split('：',1)[-1] if '：' in line else line.split(':',1)[-1]
                summary=re.split(r'https?://|@|t\.me/',summary)[0].strip()[:80]
                break
        if not summary:
            summary=next((line.strip()[:70] for line in text.splitlines()
                    if 10<=len(line.strip())<=160 and re.search('[一-龥]',line)
                    and not re.search(r'@|#|https?://|t\.me|\.ipa|推广|加入|客服|广告|购买|证书|返利|联系|赞助|商务|频道|群组|关注|订阅|激活码|密码|口令',line,re.I)), '')
        output.append(dict(file=filename,name=title or stem,kind=kind,version=version,
             size=size_match[0] if size_match else '',category=category(stem+' '+text[:240]),
             summary=summary,photo=post.get('photo',''),date=post.get('date',''),post=post['id']))
    return output

def aggregate(rows):
    unique={}
    for row in sorted(rows,key=lambda r:r['date'],reverse=True):
        key=(row['file'].casefold(),row['version'])
        if key not in unique:unique[key]={**row,'posts':[]}
        entry=unique[key]
        if row['post'] not in entry['posts']:entry['posts'].append(row['post'])
        if row['kind']=='attachment':entry['kind']='attachment'
        for name in ('size','summary','photo'):
            if not entry[name]:entry[name]=row[name]
    return list(unique.values())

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
    req=urllib.request.Request(target,headers={'User-Agent':'Mozilla/5.0 IPA-Hub/2.1'})
    with urllib.request.urlopen(req,timeout=12) as r:
        if canonical(r.geturl()).lower()!=target.split('?')[0].lower():raise ValueError('unexpected preview redirect')
        raw=r.read(3000001)
        if len(raw)>3000000:raise ValueError('preview too large')
    parser=Preview(channel);parser.feed(raw.decode('utf-8','replace'))
    if not parser.posts and before is None:raise ValueError('no readable public messages')
    if parser.posts:parser.posts[0]['channelTitle']=parser.title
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

def read_channel(channel):
    try:return history(channel)
    except Exception as exc:return exc

def scan():
    data=json.loads(OUT.read_text());apps=data.get('apps',[])
    for a in apps:a.pop('telegramSources',None)
    statuses=[];records=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(read_channel,CHANNELS))
    for channel,result in zip(CHANNELS,results):
        st={'channel':channel,'state':'unavailable','messages':0,'matches':0,'adsFiltered':0,'rightsFiltered':0}
        try:
            if isinstance(result,Exception):raise result
            posts,pages,partial=result
            found=match(posts,apps)
            items=[row for post in posts for row in metadata(post)]
            records.extend(items)
            st.update(title=next((p['channelTitle'] for p in posts if p.get('channelTitle')),''),ipaCount=len(aggregate(items)),documents=sum(bool(p.get('file')) for p in posts),
                      hidden=sum(bool(p.get('hidden')) for p in posts),captions=sum(bool(p['text']) for p in posts))
            st.update(pages=pages,partial=partial,candidates=candidates(posts,apps))
            for a in apps:
                if a['id'] in found:a.setdefault('telegramSources',[]).append(channel)
            st.update(state='ok',messages=len(posts),matches=len(found),adsFiltered=sum(rejection(p)=='ad' for p in posts),rightsFiltered=sum(rejection(p)=='rights' for p in posts))
        except Exception as ex:
            st['reason']='redirect' if 'redirect' in str(ex) else 'empty' if 'no readable' in str(ex) else 'network'
            print(channel,'public preview unavailable:',type(ex).__name__)
        statuses.append(st)
    data['telegram']={'checked':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mode':'preview-metadata','records':aggregate(records),'channels':statuses}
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
    parser=Preview('demo')
    parser.feed("""<div class="tgme_widget_message" data-post="demo/6"><a><div class="tgme_widget_message_document_title">Music Box_v2.3.1.ipa</div><div class="tgme_widget_message_document_extra">13.4 MB</div></a><div class="tgme_widget_message_text">音乐<br>简介：离线音乐播放器</div><time datetime="2026-01-01T00:00:00+00:00"></time></div>""")
    item=metadata(parser.posts[0])[0]
    assert (item['version'],item['size'],item['name'],item['category'],item['summary'])==('2.3.1','13.4 MB','Music Box','音乐播放','离线音乐播放器')
    assert len(aggregate([item,dict(item,post='x/5')])[0]['posts'])==2
    assert not metadata(dict(parser.posts[0],text=['广告合作']))
    assert not metadata(dict(parser.posts[0],file=['other.jpg'],text=['just IPA']))
    assert metadata(dict(parser.posts[0],file=[],text=['Demo_1.2.ipa']))[0]['kind']=='caption'
    multi=Preview('demo')
    multi.feed('<div class="tgme_widget_message" data-post="demo/11">'+''.join('<div class="tgme_widget_message_document_title">'+f+'</div><div class="tgme_widget_message_document_extra">'+size+'</div>' for f,size in [('X.tipa','5 MB'),('A.ipa','10 MB'),('B.ipa','20 MB')])+'</div>')
    assert [(x['file'],x['size']) for x in metadata(multi.posts[0])]==[('A.ipa','10 MB'),('B.ipa','20 MB')]
    assert len(CHANNELS)==len(set(x.lower() for x in CHANNELS))
    print('Telegram preview parser, ad separation and official-source tests passed')
if __name__=='__main__':
    test() if '--self-test' in sys.argv else scan()

