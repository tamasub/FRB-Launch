"""Offline regression: no actual network, credentials or public writes."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from article_core import prepare
from clients import GitHubImages, Qiita, ApiError
from publish import execute

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aI1sAAAAASUVORK5CYII=')
CONFIG={'github':{'owner':'tester','repo':'FRB_Images','branch':'main'}}
class FakeTransport:
    def __init__(self): self.files={};self.writes=[];self.fail_raw=False;self.fail_post=False;self.current=None
    def __call__(self,service,method,url,token=None,payload=None,raw=False):
        if service=='Qiita':
            if url.endswith('authenticated_user'): return {'id':'tester'}
            if method=='GET': return self.current or {'id':'a'*20,'user':{'id':'tester'},'private':True,'updated_at':'2026-12-05T00:00:00Z','title':'old'}
            self.writes.append((service,method,url,payload))
            if self.fail_post: raise ApiError(service,method,None)
            return {'id':'a'*20,'url':'https://qiita.com/tester/items/'+'a'*20}
        if raw:
            if self.fail_raw: return b'wrong'
            return self.files[url.split('/main/',1)[1]]
        if '/contents/' in url:
            path=url.split('/contents/',1)[1].split('?')[0]
            if method=='PUT':
                self.writes.append((service,method,url,payload));assert 'sha' not in payload
                if path in self.files: raise ApiError(service,method,422)
                self.files[path]=base64.b64decode(payload['content']);return {}
            if path not in self.files: raise ApiError(service,method,404)
            b=self.files[path];return {'type':'file','size':len(b),'sha':hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()}
        if '/branches/' in url:return {}
        return {'private':False,'visibility':'public'}

class TestPublisher(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.folder=self.root/'FRB _ Test';self.folder.mkdir()
        (self.folder/'one.png').write_bytes(PNG);(self.folder/'two.png').write_bytes(PNG)
        self.ic={'image_roots':{'images_Root_1':str(self.root)},'variables':{}}
        self.transport=FakeTransport();self.db=self.root/'journal.sqlite3'
        cred=self.root/'credentials.json';cred.write_text(json.dumps({'default':'qiita','credentials':[{'name':'qiita','accessToken':'fake-test-token'}]}));self.cfg={**CONFIG,'qiita_credentials':str(cred)}
        self.env=patch.dict(os.environ,{'FRB_IMAGE_GITHUB_TOKEN':'fake-github-token','QIITA_TOKEN':'wrong-token'});self.env.start()
        self.q=Qiita(self.cfg,self.transport);self.g=GitHubImages(('tester','FRB_Images','main'),self.transport)
    def tearDown(self): self.env.stop();self.tmp.cleanup()
    def snap(self,body='本文',extra='',target='qiita',aid=''):
        return {'title':'fallback','body':f'---\ntitle: "FRB / Test"\npublish_target: {target}\nprivate: true\ntags: [Markdown, FRB]\nqiita_id: "{aid}"\nimage_root: "%images_Root_1%"\nimage_storage_id: "%title%"\n{extra}---\n\n{body}\n'}
    def plan(self,*args,**kwargs): return prepare(self.snap(*args,**kwargs),self.cfg,self.ic)
    def run_plan(self,plan,approve=True): return execute(plan,self.cfg,qiita=self.q,github=self.g,approval=lambda _:approve,journal=self.db)
    def img(self,name='one.png',width=''):
        return '![画像](%image_root%/%image_storage_id%/'+name+(' "frb-width='+width+'"' if width else '')+')'
    def test_original_template(self):
        doc=json.loads(Path('Qiita 投稿.json').read_text());old=json.dumps(doc);plan=prepare(doc,self.cfg,self.ic)
        self.assertTrue(plan.payload['private']);self.assertEqual(plan.assets,());self.assertNotIn('publish_target',plan.payload);self.assertEqual(json.dumps(doc),old)
    def test_credentials_precedence(self): self.assertEqual(self.q.token,'fake-test-token')
    def test_hash_dedup_width_and_code(self):
        doc=self.snap(self.img(width='32')+'\n\n'+self.img('two.png')+'\n\n```md\n'+self.img()+'\n%title%\n```\n\n`%title%`\n\n%title%');old=json.dumps(doc)
        p=prepare(doc,self.cfg,self.ic);self.assertEqual(len(p.assets),1);a=p.assets[0];self.assertEqual(a.digest,hashlib.sha256(PNG).hexdigest());self.assertEqual(a.remote,f'images/{a.digest[:2]}/{a.digest[2:4]}/{a.digest}.png');self.assertIn('width="32"',p.payload['body']);self.assertEqual(p.payload['body'].count(a.url),2);self.assertIn('`%title%`',p.payload['body']);self.assertIn(self.img()+'\n%title%',p.payload['body']);self.assertIn('FRB / Test',p.payload['body']);self.assertEqual(json.dumps(doc),old)
    def test_changed_bytes_new_path(self):
        a=self.plan(self.img()).assets[0];(self.folder/'one.png').write_bytes(PNG+b'changed');b=self.plan(self.img()).assets[0];self.assertNotEqual(a.remote,b.remote)
    def test_cancel_no_writes(self): self.assertIsNone(self.run_plan(self.plan(self.img()),False));self.assertEqual(self.transport.writes,[])
    def test_upload_then_publish_and_reuse(self):
        p=self.plan(self.img());r=self.run_plan(p);self.assertEqual(r['id'],'a'*20);self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('GitHub','PUT'),('Qiita','POST')]);self.assertEqual((self.folder/'one.png').read_bytes(),PNG)
        p2=self.plan(self.img('two.png'),aid='a'*20);self.run_plan(p2);self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('GitHub','PUT'),('Qiita','POST'),('Qiita','PATCH')]);self.assertEqual(len(self.transport.files),1)
    def test_duplicate_new_stopped(self):
        p=self.plan();self.run_plan(p)
        with self.assertRaisesRegex(ValueError,'同じ新規投稿'): self.run_plan(p)
        self.assertEqual(len(self.transport.writes),1)
    def test_ambiguous_post_stopped(self):
        p=self.plan();self.transport.fail_post=True
        with self.assertRaises(ApiError):self.run_plan(p)
        with self.assertRaisesRegex(ValueError,'結果不明'): self.run_plan(p)
        self.assertEqual(len(self.transport.writes),1)
    def test_image_failure_stops_post(self):
        self.transport.fail_raw=True
        with self.assertRaisesRegex(ValueError,'一致しません'): self.run_plan(self.plan(self.img()))
        self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('GitHub','PUT')])
    def test_remote_conflict_never_overwrite(self):
        p=self.plan(self.img());self.transport.files[p.assets[0].remote]=b'wrong'
        with self.assertRaisesRegex(ValueError,'上書きしません'):self.run_plan(p)
        self.assertEqual(self.transport.writes,[])
    def test_unowned_and_public_update_blocked(self):
        p=self.plan(aid='a'*20);self.transport.current={'user':{'id':'other'},'private':True}
        with self.assertRaisesRegex(ValueError,'ログインユーザー'): self.run_plan(p)
        self.transport.current={'user':{'id':'tester'},'private':False}
        with self.assertRaisesRegex(ValueError,'限定共有へ戻す'): self.run_plan(p)
        self.assertEqual(self.transport.writes,[])
    def test_bad_data_before_network(self):
        for snap in [self.snap(target='zenn'),self.snap(extra='private: false\n'),self.snap(self.img('missing.png')),self.snap('![x](relative.png)'),self.snap('![x](%missing%/x.png)'),self.snap('![x][ref]\n\n[ref]: /local.png'),self.snap('<img src="local.png">'),self.snap('<row>\n<box>hi</box>\n</row>'),self.snap('```frb-table\n{}\n```')]:
            with self.subTest(snap=snap['body']):
                with self.assertRaises((ValueError,FileNotFoundError)):prepare(snap,self.cfg,self.ic)
        self.assertEqual(self.transport.writes,[])
    def test_external_http_no_upload(self):
        p=self.plan('![外部](https://example.org/img.png "frb-width=120")');self.assertEqual(p.assets,());self.assertIn('width="120"',p.payload['body']);self.assertIn('https://example.org/img.png',p.payload['body'])
    def test_registered_absolute_path(self):
        p=self.plan('![画像](<'+(self.folder/'one.png').as_posix()+'>)');self.assertEqual(len(p.assets),1)
    def test_journal_success(self):
        self.run_plan(self.plan());db=sqlite3.connect(self.db);self.assertEqual(db.execute('SELECT state, article_id FROM publication_attempts').fetchone(),('success','a'*20));db.close()
if __name__=='__main__': unittest.main(verbosity=2)
