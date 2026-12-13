import tempfile, unittest, contextlib, io
from expand import *

class Tests(unittest.TestCase):
    def test_build(self):
        rows, blobs = read_seeds('coverage_sources.zip')
        ids = {r['page_id'] for r in rows}
        calls = []
        def fake(**kw):
            if 'pageids' in kw:
                pid = kw['pageids']
                self.assertIn(pid,ids)
                calls.append(pid)
                first = 'plcontinue' not in kw
                title = 'Common alias' if first else 'Unique '+str(pid)
                d = {'query':{'pages':[dict(pageid=pid,links=[dict(ns=0,title=title)])]}}
                if first:
                    d['continue'] = {'continue':'||','plcontinue':'next'}
                return {'data':d}
            t = kw['titles']
            pid = rows[0]['page_id'] if t=='Common alias' else int(t.split()[-1])+1000000000
            p = dict(pageid=pid,ns=0,title=t,extract='Example',lastrevid=77)
            return dict(data={'query':{'pages':[p]}},url='mock',at='mock')
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            build(fake,rows,blobs,root,1)
            self.assertEqual(len(calls),60)
            with zipfile.ZipFile(root/'onehop_k1.zip') as z:
                m = json.loads(z.read('coverage_sources/manifest.json'))
                self.assertEqual(len({r['page_id'] for r in m}),60)
                for r in m:
                    self.assertEqual(sha(z.read('coverage_sources/'+r['raw_file'])),r['sha256'])
    def test_resume(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            a = API(Path(tmp),'test')
            a.session.get = Mock(return_value=Mock(status_code=200,url='test'))
            a.session.get.return_value.json.return_value={'query':{'pages':[]}}
            a(titles='Test')
            b = API(Path(tmp),'test')
            b.session.get = Mock(side_effect=AssertionError)
            b(titles='Test')

if __name__=='__main__':
    unittest.main()
