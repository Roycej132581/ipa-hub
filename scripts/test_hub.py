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
        rules=hub.configure(projects,[])
        self.assertIn('aidoku/aidoku',rules['repos'])
        with patch.object(sync,'get_json',side_effect=lambda url: {} if '/releases?' not in url else [dict(tag_name='1',assets=[dict(name='Aidoku.ipa',state='uploaded',browser_download_url='https://github.com/Aidoku/Aidoku/releases/download/1/Aidoku.ipa')])]):
            self.assertEqual(sync.release_project(projects[0])['name'],'Aidoku')
    def test_discovery(self):
        def fake(url):
            return {'items':[{'full_name':'new/test'}]} if '/search/' in url else {'assets':[dict(name='Example.ipa')]}
        self.assertEqual(hub.discover(fake,{'repos':[]}),['new/test'])
        self.assertEqual(hub.check('https://invalid.example/a.ipa'),'unknown')
if __name__=='__main__':unittest.main()
