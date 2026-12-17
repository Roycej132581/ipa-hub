import os,tempfile,io,zipfile,plistlib,hashlib
from PIL import Image
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as home:
    os.environ.update(IPA_HOME=home,IPA_TIMER='0')
    import app
    with TestClient(app.app) as c:
        assert c.get('/api/state').status_code==401
        assert c.get('/admin').status_code==200
        c.headers['Authorization']='Bearer '+app.TOKEN
        rows=c.get('/api/state').json()['sources']
        assert c.put('/api/sources',json=rows+rows).status_code==400
        assert c.put('/api/sources',json=rows+[dict(name='Test',repo='test/project')]).status_code==200
        buf=io.BytesIO()
        png=io.BytesIO()
        Image.new('RGB',(128,128),'green').save(png,format='PNG')
        with zipfile.ZipFile(buf,'w') as z:
            prefix='Payload/Demo.app/'
            z.writestr(prefix+'Info.plist',plistlib.dumps(dict(CFBundleIdentifier='org.demo',CFBundleExecutable='demo',CFBundleVersion='1')))
            z.writestr(prefix+'demo',b'test')
            z.writestr(prefix+'AppIcon60x60.png',png.getvalue())
        def upload(raw,ok=True):
            return c.post('/api/packages',files={'file':('a.ipa',raw)},data={'authorized':ok})
        raw=buf.getvalue()
        assert upload(raw,False).status_code==400 and upload(b'bad').status_code==400
        assert upload(raw).status_code==200 and upload(raw).status_code==409
        item=c.get('/catalog.json').json()['apps'][0]
        assert item['id']=='org.demo' and c.get(item['icon']).content.startswith(b'\x89PNG')
        path=item['versions'][0]['url']
        assert c.get(path).content==raw
        assert c.delete('/api/packages/'+hashlib.sha256(raw).hexdigest()).status_code==200
        assert c.get(path).status_code==404
        print('Admin, source validation, authorization, archive, icon, dedup, byte comparison, removal passed')
