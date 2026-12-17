import hub,sync,unittest,tempfile,json,pathlib
from unittest.mock import patch

class TestHub(unittest.TestCase):
    def test_sources(self):
        rows=[{'name':'Demo','url':'https://example.org/feed.json'}]
        with tempfile.TemporaryDirectory() as root:
            path=pathlib.Path(root)/'s'
            path.write_text(json.dumps(rows))
            sources=[]
            rules=hub.configure([],sources,path)
            self.assertEqual(rules['feeds']['Feed: Demo'],'example.org')
            item=dict(name='Demo',bundleIdentifier='test',version='1',downloadURL='https://example.org/files/main.ipa')
            self.assertEqual(len(sync.parse({'apps':[item]},*sources[0])),1)
            for url in ('http://example.org/a.ipa','https://bad.org/a.ipa','https://example.org/file.exe'):
                item['downloadURL']=url
                self.assertFalse(sync.parse({'apps':[item]},*sources[0]))
        for row in [dict(name='a',repo='../a'),dict(name='test',url='https://127.0.0.1'),dict(name='test',url='http://localhost')]:
            with self.assertRaises(ValueError):hub.validate(row)
    def test_github(self):
        projects=[]
        with tempfile.TemporaryDirectory() as root:
            cfg=pathlib.Path(root)/'test.json'
            cfg.write_text(json.dumps([dict(name='Aidoku',repo='Aidoku/Aidoku')]))
            rules=hub.configure(projects,[],cfg)
        self.assertIn('aidoku/aidoku',rules['repos'])
        with patch.object(sync,'get_json',side_effect=lambda url: {} if '/releases?' not in url else [dict(tag_name='1',assets=[dict(name='Aidoku.ipa',state='uploaded',browser_download_url='https://github.com/Aidoku/Aidoku/releases/download/1/Aidoku.ipa')])]):
            self.assertEqual(sync.release_project(projects[0])['name'],'Aidoku')
    def test_older_stable(self):
        project=next(x for x in sync.PROJECTS if x['name']=='iSH')
        def fake(url):
            if 'per_page' in url:return [dict(tag_name='nightly',prerelease=True)]
            if url.endswith('/latest'):
                return dict(tag_name='v1',assets=[dict(state='uploaded',name='iSH.ipa',browser_download_url='https://github.com/ish-app/ish/releases/download/v1/iSH.ipa')])
            return {}
        with patch.object(sync,'get_json',side_effect=fake):
            self.assertEqual(sync.release_project(project)['versions'][0]['version'],'1')
    def test_discovery(self):
        def fake(url):
            return {'items':[{'full_name':'new/test'}]} if '/search/' in url else {'assets':[dict(name='Example.ipa')]}
        self.assertEqual(hub.discover(fake,{'repos':[]}),['new/test'])
        self.assertEqual(hub.check('https://invalid.example/a.ipa'),'unknown')
if __name__=='__main__':unittest.main()
