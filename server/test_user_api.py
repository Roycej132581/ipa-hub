import asyncio,datetime,io,os,plistlib,tempfile,zipfile,contextlib
from types import SimpleNamespace as Obj
from fastapi.testclient import TestClient
from telethon.tl.types import MessageMediaDocument

def package():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as archive:
        archive.writestr('Payload/App.app/Info.plist',plistlib.dumps(dict(CFBundleIdentifier='cn.example.test',CFBundleExecutable='app',CFBundleVersion='1')))
        archive.writestr('Payload/App.app/app',b'test-only')
    return buf.getvalue()

raw=package()
class Mock:
    entity=Obj(id=456,username='ae86_ok',broadcast=True,noforwards=False)
    def __init__(self):
        self.rows=[Obj(id=i,document=Obj(id=i+100,size=len(raw)),media=MessageMediaDocument(),file=Obj(name='Sample'+str(i)+'.ipa'),raw_text='',date=datetime.datetime.now(datetime.timezone.utc),noforwards=False) for i in range(1,8)]
        self.rows[0].noforwards=True
        self.rows[1].raw_text='广告合作'
        self.rows[2].media.ttl_seconds=5
        self.downloads=0
    async def get_entity(self,channel):return self.entity
    async def iter_messages(self,entity,min_id,reverse,limit):
        for row in self.rows:
            if row.id>min_id:yield row
    async def get_messages(self,entity,ids):return self.rows[ids-1]
    async def iter_download(self,media,request_size):
        self.downloads+=1
        yield raw[:24]
        if media is not self.rows[6].media:yield raw[24:]

async def check():
    mock=Mock()
    with contextlib.closing(app.connect()) as db,TestClient(app.app) as c:
        assert c.get('/api/telegram').status_code==401
        c.headers['Authorization']='Bearer '+app.TOKEN
        for i in range(2):await worker.scan(mock,db,'ae86_ok')
        state=c.get('/api/telegram?q=ae86_ok').json()
        assert state['count']==4 and mock.downloads==0
        mock.rows[5].document.id=911
        for item in state['rows']:
            url='/api/telegram/'+str(item['id'])
            assert c.post(url).status_code==400
            assert c.post(url,data={'authorized':'true'}).status_code==200
            assert c.post(url,data={'authorized':'true'}).status_code==409
        await worker.drain(mock,db)
        assert mock.downloads==3
        assert {x['state'] for x in c.get('/api/telegram').json()['rows']}=={'published','duplicate','unavailable','retry'}
        data=c.get('/catalog.json').json()
        v=data['apps'][0]['versions'][0]
        assert v['telegram']['post']=='ae86_ok/4'
        assert c.get(v['url']).content==raw
        r=c.get(v['url'],headers={'Range':'bytes=0-23'})
        assert r.status_code==206 and r.content==raw[:24]
        assert c.delete('/api/packages/'+v['sha256']).status_code==200
        assert c.get(v['url']).status_code==404
        print('Incremental sync, exclusions, approval, replacement, truncation, dedup, download, range and removal passed')

with tempfile.TemporaryDirectory() as root:
    os.environ.update(IPA_HOME=root,IPA_TIMER='0')
    import app,user_api as worker
    asyncio.run(check())
