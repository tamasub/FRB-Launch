"""Offline regression: no actual network, credentials or public writes."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/blog'))
from article_core import prepare
from clients import Qiita, ApiError, request
from urllib.error import HTTPError
from git_images import GitImages, GitRepo, GitError, SUBJECT
import subprocess
from publish import execute

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aI1sAAAAASUVORK5CYII=')
CONFIG={'image_publish':{'image_directory':'FRB_Images','remote':'origin','branch':'main'}}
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
        return {'private':False,'visibility':'public'}

class FakeImages:
    def __init__(self,transport): self.transport=transport
    def validate(self): pass
    def preview(self,assets):
        return {'root':'F:/FRB','target':['tester','FRB','main'],'changes':[],'pending':[],'new':[a.remote for a in assets if a.remote not in self.transport.files]}
    def ensure_all(self,assets,**kwargs):
        created=set()
        for asset in assets:
            if asset.remote in self.transport.files:
                if self.transport.files[asset.remote]!=asset.content: raise ValueError('上書きしません')
            else:
                self.transport.files[asset.remote]=asset.content
                self.transport.writes.append(('Git','PUSH',asset.remote,None));created.add(asset.remote)
            if self.transport('Public image','GET',asset.url,raw=True)!=asset.content:
                raise ValueError('一致しません')
        return created

class TestApiErrorDiagnostics(unittest.TestCase):
    def request_error(self,body,service='Qiita',token='secret-test-token'):
        error=HTTPError('https://example.invalid/items',422,'Unprocessable Entity',{},io.BytesIO(body))
        with patch('clients.OPENER.open',side_effect=error) as opener:
            with self.assertRaises(ApiError) as caught:
                request(service,'POST','https://example.invalid/items',token,payload={'title':'test'})
        self.assertEqual(caught.exception.status,422);opener.assert_called_once()
        return str(caught.exception)
    def test_qiita_validation_message_visible(self):
        data={'type':'unprocessable_entity','message':'title has already been used. Please choose a different title.','private_debug':'NEVER SHOW THIS'}
        message=self.request_error(json.dumps(data).encode())
        self.assertIn('Qiita POST: HTTP 422',message)
        self.assertIn('Qiita error type: unprocessable_entity',message)
        self.assertIn(data['message'],message);self.assertNotIn(data['private_debug'],message)
    def test_credentials_redacted_and_controls_removed(self):
        data={'type':'unprocessable_entity','message':'拒否 secret-test-token\nBearer other-secret\x1b[31m'}
        message=self.request_error(json.dumps(data).encode())
        self.assertIn('拒否',message);self.assertNotIn('secret-test-token',message);self.assertNotIn('other-secret',message);self.assertNotIn('\x1b',message)
        self.assertIn('[REDACTED]',message)
    def test_invalid_or_oversized_response_retains_status(self):
        for body in (b'<html>private response</html>',b'[]',b'\xff',b'x'*8193):
            with self.subTest(body=body[:30]): self.assertEqual(self.request_error(body),'Qiita POST: HTTP 422')
    def test_github_error_body_not_exposed(self):
        self.assertEqual(self.request_error(b'{"message":"private debug"}',service='GitHub'),'GitHub POST: HTTP 422')
    def test_message_is_bounded(self):
        message=self.request_error(json.dumps({'message':'a'*1000}).encode())
        self.assertLess(len(message),700);self.assertTrue(message.endswith('…'))

class TestPublisher(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.folder=self.root/'FRB _ Test';self.folder.mkdir()
        (self.folder/'one.png').write_bytes(PNG);(self.folder/'two.png').write_bytes(PNG)
        self.ic={'image_roots':{'images_Root_1':str(self.root)},'variables':{}}
        self.transport=FakeTransport();self.db=self.root/'journal.sqlite3'
        cred=self.root/'credentials.json';cred.write_text(json.dumps({'default':'qiita','credentials':[{'name':'qiita','accessToken':'fake-test-token'}]}));self.cfg={**CONFIG,'qiita_credentials':str(cred)}
        self.env=patch.dict(os.environ,{'QIITA_TOKEN':'wrong-token'});self.env.start();os.environ.pop('FRB_IMAGE_GITHUB_TOKEN',None)
        self.target=patch('article_core.github_target',return_value=('tester','FRB','main'));self.target.start()
        self.q=Qiita(self.cfg,self.transport);self.g=FakeImages(self.transport)
    def tearDown(self): self.target.stop();self.env.stop();self.tmp.cleanup()
    def snap(self,body='本文',extra='',target='qiita',aid=''):
        return {'title':'fallback','body':f'---\ntitle: "FRB / Test"\npublish_target: {target}\nprivate: true\ntags: [Markdown, FRB]\nqiita_id: "{aid}"\nimage_root: "%images_Root_1%"\nimage_storage_id: "%title%"\n{extra}---\n\n{body}\n'}
    def plan(self,*args,**kwargs): return prepare(self.snap(*args,**kwargs),self.cfg,self.ic)
    def run_plan(self,plan,approve=True): return execute(plan,self.cfg,qiita=self.q,github=self.g,approval=lambda _:approve,journal=self.db)
    def img(self,name='one.png',width=''):
        return '![画像](%image_root%/%image_storage_id%/'+name+(' "frb-width='+width+'"' if width else '')+')'
    def test_original_template(self):
        doc=json.loads(Path(__file__).with_name('legacy_template.json').read_text(encoding='utf8'));self.assertEqual(doc['view_def']['actions'][0]['script'],'./publish.py');doc['body']=self.snap()['body'];old=json.dumps(doc);plan=prepare(doc,self.cfg,self.ic)
        self.assertTrue(plan.payload['private']);self.assertEqual(plan.assets,());self.assertNotIn('publish_target',plan.payload);self.assertEqual(json.dumps(doc),old)
    def test_upgrade_existing_document_preserves_body(self):
        from upgrade_document import upgrade
        doc=json.loads(Path(__file__).with_name('legacy_template.json').read_text(encoding='utf8'))
        doc['body']=self.snap(self.img(),aid='a'*20)['body'];target=self.root/'existing.json';target.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8');original=target.read_bytes()
        self.assertTrue(upgrade(target));updated=json.loads(target.read_text(encoding='utf8'))
        self.assertIn('actions: ["qiita.publish"]',updated['body']);self.assertIn(self.img(),updated['body']);self.assertIn('a'*20,updated['body']);self.assertNotIn('publish_target:',updated['body']);self.assertEqual(updated['title'],doc['title']);self.assertEqual(updated['view_def']['actions'],[]);self.assertEqual(target.with_name(target.name+'.before-production.bak').read_bytes(),original)
        self.assertFalse(upgrade(target))
    def test_title_is_document_property_only(self):
        doc=self.snap();doc['body']=doc['body'].replace('title: "FRB / Test"\n','')
        with self.assertRaisesRegex(ValueError,'title'):prepare(doc,self.cfg,self.ic)
        doc=self.snap();doc['body']=doc['body'].replace('title: "FRB / Test"','title: ""')
        with self.assertRaisesRegex(ValueError,'タイトルが空'):prepare(doc,self.cfg,self.ic)
    def test_credentials_precedence(self): self.assertEqual(self.q.token,'fake-test-token')
    def test_hash_dedup_width_and_code(self):
        doc=self.snap(self.img(width='32')+'\n\n'+self.img('two.png')+'\n\n```md\n'+self.img()+'\n%title%\n```\n\n`%title%`\n\n%title%');old=json.dumps(doc)
        p=prepare(doc,self.cfg,self.ic);self.assertEqual(len(p.assets),1);a=p.assets[0];self.assertEqual(a.digest,hashlib.sha256(PNG).hexdigest());self.assertEqual(a.remote,f'FRB_Images/{a.digest[:2]}/{a.digest[2:4]}/{a.digest}.png');self.assertIn('width="32"',p.payload['body']);self.assertEqual(p.payload['body'].count(a.url),2);self.assertIn('`%title%`',p.payload['body']);self.assertIn(self.img()+'\n%title%',p.payload['body']);self.assertIn('FRB / Test',p.payload['body']);self.assertEqual(json.dumps(doc),old)
    def test_changed_bytes_new_path(self):
        a=self.plan(self.img()).assets[0];(self.folder/'one.png').write_bytes(PNG+b'changed');b=self.plan(self.img()).assets[0];self.assertNotEqual(a.remote,b.remote)
    def test_cancel_no_writes(self): self.assertIsNone(self.run_plan(self.plan(self.img()),False));self.assertEqual(self.transport.writes,[])
    def test_upload_then_publish_and_reuse(self):
        p=self.plan(self.img());r=self.run_plan(p);self.assertEqual(r['id'],'a'*20);self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('Git','PUSH'),('Qiita','POST')]);self.assertEqual((self.folder/'one.png').read_bytes(),PNG)
        p2=self.plan(self.img('two.png'),aid='a'*20);self.run_plan(p2);self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('Git','PUSH'),('Qiita','POST'),('Qiita','PATCH')]);self.assertEqual(len(self.transport.files),1)
    def test_same_new_post_allowed(self):
        p=self.plan();self.run_plan(p);self.run_plan(p)
        self.assertEqual([w[1] for w in self.transport.writes],['POST','POST'])
        with sqlite3.connect(self.db) as db:self.assertEqual(db.execute('SELECT count(*) FROM publication_attempts').fetchone()[0],2)
    def test_ambiguous_post_no_automatic_retry(self):
        p=self.plan();self.transport.fail_post=True
        with self.assertRaises(ApiError):self.run_plan(p)
        self.assertEqual(len(self.transport.writes),1)
        self.transport.fail_post=False;self.run_plan(p)
        self.assertEqual(len(self.transport.writes),2)
    def test_422_result_shows_reason_and_no_automatic_retry(self):
        from publish import main
        inp=self.root/'input.json';prepared=self.root/'prepared.json';out=self.root/'result.json'
        inp.write_text(json.dumps(self.snap(),ensure_ascii=False),encoding='utf8')
        error=ApiError('Qiita','POST',422,'Qiita error message: title has already been used.')
        with patch('publish.config_load',return_value=self.cfg),patch('publish.image_config',return_value=self.ic),patch('publish.Qiita',return_value=self.q),patch('publish.GitImages',return_value=self.g),patch('publish.journal_path',return_value=self.db),patch.object(self.q,'publish',side_effect=error) as send:
            self.assertEqual(main(['--prepare',str(inp),str(prepared)]),0)
            (self.root/'approved.json').write_text(json.dumps({'seal':json.loads(prepared.read_text(encoding='utf8'))['seal']}))
            self.assertEqual(main([str(inp),str(out)]),1)
            send.assert_called_once()
        result=json.loads(out.read_text(encoding='utf8'))
        self.assertIn('HTTP 422',result['detail']);self.assertIn('title has already been used.',result['detail']);self.assertIn('自動更新は行いません',result['detail']);self.assertNotIn('property_updates',result)
        with sqlite3.connect(self.db) as db: self.assertEqual(db.execute('SELECT count(*) FROM publication_attempts').fetchone()[0],0)
    def test_image_failure_stops_post(self):
        self.transport.fail_raw=True
        with self.assertRaisesRegex(ValueError,'一致しません'): self.run_plan(self.plan(self.img()))
        self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('Git','PUSH')])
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
    def test_action_preflight_and_single_approval_sidecar(self):
        from publish import main
        inp=self.root/'input.json';prepared=self.root/'prepared.json';out=self.root/'result.json'
        inp.write_text(json.dumps(self.snap(self.img()),ensure_ascii=False),encoding='utf8')
        with patch('publish.config_load',return_value=self.cfg),patch('publish.image_config',return_value=self.ic),patch('publish.Qiita',return_value=self.q),patch('publish.GitImages',return_value=self.g),patch('publish.journal_path',return_value=self.db):
            self.assertEqual(main(['--prepare',str(inp),str(prepared)]),0)
            approval=json.loads(prepared.read_text(encoding='utf8'))
            self.assertEqual(approval['yes_text'],'同期して投稿');self.assertEqual(self.transport.writes,[])
            self.assertFalse(self.db.exists())
            self.assertEqual(main([str(inp),str(out)]),1);self.assertEqual(self.transport.writes,[])
            (self.root/'approved.json').write_text(json.dumps({'seal':approval['seal']}))
            (self.folder/'one.png').write_bytes(PNG+b'changed')
            self.assertEqual(main([str(inp),str(out)]),1);self.assertEqual(self.transport.writes,[])
            (self.folder/'one.png').write_bytes(PNG)
            self.assertEqual(main([str(inp),str(out)]),0)
            self.assertEqual(json.loads(out.read_text(encoding='utf8'))['property_updates'],{'qiita_id':'a'*20})
            self.assertEqual([(x[0],x[1]) for x in self.transport.writes],[('Git','PUSH'),('Qiita','POST')])
    def test_prior_success_does_not_block_preflight(self):
        from publish import inspect_publication
        p=self.plan();self.run_plan(p)
        original=self.db.read_bytes()
        inspect_publication(p,self.cfg,qiita=self.q,github=self.g,journal=self.db)
        self.assertEqual(self.db.read_bytes(),original)
        self.assertEqual(len(self.transport.writes),1)
    def test_journal_success(self):
        self.run_plan(self.plan());db=sqlite3.connect(self.db);self.assertEqual(db.execute('SELECT state, article_id FROM publication_attempts').fetchone(),('success','a'*20));db.close()
class TestGitImages(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.repo=self.root/'work';self.remote=self.root/'remote.git'
        self.cmd('init','--bare','--initial-branch=main',str(self.remote),root=self.root)
        self.cmd('init','--initial-branch=main',str(self.repo),root=self.root)
        self.cmd('config','user.name','FRB Test');self.cmd('config','user.email','frb-test@example.invalid')
        self.cmd('config','commit.gpgsign','false');self.cmd('config','core.autocrlf','false')
        (self.repo/'.gitignore').write_text('*.tmp\n');(self.repo/'article.md').write_text('original\n')
        self.cmd('add','.');self.cmd('commit','-m','initial');self.cmd('remote','add','origin',str(self.remote));self.cmd('push','origin','main')
        self.initial=self.cmd('rev-parse','HEAD').strip()
        self.config={'image_publish':{**CONFIG['image_publish'],'repository_path':str(self.repo)}}
        self.target_patch=patch.object(GitRepo,'target',return_value=('tester','FRB','main'));self.target_patch.start()
        self.g=GitImages(self.config,self.transport)
        self.source=self.root/'source';self.source.mkdir();(self.source/'one.png').write_bytes(PNG)
        self.ic={'image_roots':{'images_Root_1':str(self.source)},'variables':{}}
        self.fail_raw=False;self.public=True
    def tearDown(self): self.target_patch.stop();self.tmp.cleanup()
    def cmd(self,*args,root=None):
        return subprocess.check_output(['git','-C',str(root or self.repo),*args],stderr=subprocess.PIPE).decode('utf-8')
    def transport(self,service,method,url,token=None,payload=None,raw=False):
        assert token is None and method=='GET'
        if not raw:return {'private':not self.public,'visibility':'public' if self.public else 'private'}
        if self.fail_raw:return b'wrong'
        path=url.split('/main/',1)[1]
        return subprocess.check_output(['git','-C',str(self.remote),'show','refs/heads/main:'+path],stderr=subprocess.PIPE)
    def assets(self,two=False):
        files=[self.source/'one.png']
        if two:
            p=self.source/'two.png';p.write_bytes(PNG+b'two');files.append(p)
        body='---\ntitle: test\npublish_target: qiita\nprivate: true\ntags: [FRB]\n---\n'+ '\n\n'.join('![x](<'+p.as_posix()+'>)' for p in files)
        return prepare({'body':body},self.config,self.ic).assets
    def publish(self,assets):self.g.validate();return self.g.ensure_all(assets,approved=self.g.preview(assets))
    def remote_head(self):return self.cmd('rev-parse','refs/heads/main',root=self.remote).strip()
    def test_sync_all_approved_changes(self):
        (self.repo/'.gitignore').write_text('*.tmp\n# local\n');(self.repo/'article.md').write_text('staged\n');self.cmd('add','article.md');(self.repo/'article.md').write_text('unstaged\n')
        (self.repo/'新規.md').write_text('new');(self.repo/'ignored.tmp').write_text('ignored')
        assets=self.assets(True);approved=self.g.preview(assets)
        self.assertEqual(set(approved['files']),{'.gitignore','article.md','新規.md'})
        self.assertEqual(self.g.ensure_all(assets,approved=approved),{a.remote for a in assets})
        self.assertEqual(self.cmd('status','--porcelain'),'')
        changed=self.cmd('-c','core.quotePath=false','diff','--name-only',self.initial,'HEAD').splitlines()
        self.assertEqual(set(changed),{a.remote for a in assets}|{'.gitignore','article.md','新規.md'})
        self.assertEqual(self.cmd('rev-list','--count',self.initial+'..HEAD').strip(),'1');self.assertEqual(self.remote_head(),self.cmd('rev-parse','HEAD').strip())
        for a in assets:self.assertEqual((self.repo/a.remote).read_bytes(),a.content)
        head=self.remote_head();self.assertEqual(self.publish(assets),set());self.assertEqual(self.remote_head(),head)
    def test_unrelated_ahead_synced_including_intermediate_paths(self):
        (self.repo/'article.md').write_text('unrelated\n');self.cmd('commit','-am','unrelated')
        (self.repo/'temporary.md').write_text('temporary');self.cmd('add','temporary.md');self.cmd('commit','-m','temporary');self.cmd('rm','temporary.md');self.cmd('commit','-m','remove')
        assets=self.assets();approved=self.g.preview(assets)
        self.assertEqual(approved['pending'],['article.md','temporary.md'])
        self.g.ensure_all(assets,approved=approved)
        self.assertEqual(self.remote_head(),self.cmd('rev-parse','HEAD').strip())
    def test_changed_after_approval_rejected_even_same_filename(self):
        (self.repo/'article.md').write_text('before');assets=self.assets();approved=self.g.preview(assets)
        (self.repo/'article.md').write_text('after')
        with self.assertRaisesRegex(GitError,'確認後'):self.g.ensure_all(assets,approved=approved)
        self.assertEqual(self.remote_head(),self.initial);self.assertFalse((self.repo/assets[0].remote).exists())
    def test_text_only_sync_and_deletion(self):
        (self.repo/'article.md').unlink();approved=self.g.preview(())
        self.assertIn('article.md',approved['files']);self.g.ensure_all((),approved=approved)
        self.assertEqual(self.cmd('ls-tree','--name-only','HEAD'),' .gitignore\n'.lstrip())
        self.assertEqual(self.remote_head(),self.cmd('rev-parse','HEAD').strip())
    def test_empty_net_staged_changes(self):
        (self.repo/'article.md').write_text('staged');self.cmd('add','article.md');(self.repo/'article.md').write_text('original\n')
        self.publish(())
        self.assertEqual(self.remote_head(),self.initial);self.assertEqual(self.cmd('status','--porcelain'),'')
    def test_ignored_path_only_approved_force_added(self):
        (self.repo/'.gitignore').write_text('/FRB_Images/\n');assets=self.assets()
        draft=self.repo/'FRB_Images/aa/bb'/('a'*64+'.png');draft.parent.mkdir(parents=True);draft.write_bytes(PNG)
        self.publish(assets);self.assertNotEqual(self.remote_head(),self.initial)
        self.assertEqual((self.repo/assets[0].remote).read_bytes(),PNG)
        self.assertNotIn(draft.relative_to(self.repo).as_posix(),self.cmd('ls-files'))
    def test_visible_and_staged_unrelated_hashes_excluded_from_publish(self):
        # Actual FRB config uses images rather than default FRB_Images.
        self.config['image_publish']['image_directory']='images'
        self.g=GitImages(self.config,self.transport)
        article,visible=self.assets(True)
        def draft(content):
            digest=hashlib.sha256(content).hexdigest()
            path=f'images/{digest[:2]}/{digest[2:4]}/{digest}.png'
            p=self.repo/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
            return path
        draft(visible.content)
        staged=draft(PNG+b'staged draft'); self.cmd('add',staged)
        index_before=self.cmd('ls-files','--stage','--',staged)
        (self.repo/'通常の 記事.md').write_text('normal sync')
        self.cmd('rm','article.md') # already-staged deletion is still synced
        (self.repo/'.gitignore').write_text('*.tmp\n/'+article.remote+'\n')
        approved=self.g.preview((article,))
        self.assertEqual(approved['excluded_images'],sorted([visible.remote,staged]))
        self.assertTrue(all(path not in '\n'.join(approved['changes']) for path in approved['excluded_images']))
        self.assertEqual(self.remote_head(),self.initial)
        self.assertFalse((self.repo/article.remote).exists())
        self.assertEqual(self.g.ensure_all((article,),approved=approved),{article.remote})
        self.assertEqual(self.remote_head(),self.cmd('rev-parse','HEAD').strip())
        self.assertEqual(set(self.cmd('-c','core.quotePath=false','ls-tree','-r','--name-only','HEAD').splitlines()),{'.gitignore','通常の 記事.md',article.remote})
        self.assertEqual((self.repo/visible.remote).read_bytes(),visible.content)
        self.assertEqual((self.repo/staged).read_bytes(),PNG+b'staged draft')
        self.assertEqual(self.cmd('ls-files','--stage','--',staged),index_before)
        self.assertIn('?? '+visible.remote,self.cmd('status','--porcelain','--untracked-files=all'))
        self.assertIn('A  '+staged,self.cmd('status','--porcelain'))
    def test_current_article_in_place_hash_uploaded_and_other_left_local(self):
        self.config['image_publish']['image_directory']='images'
        self.g=GitImages(self.config,self.transport)
        article,draft=self.assets(True)
        for a in (article,draft):
            p=self.repo/a.remote;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(a.content)
        ic={'image_roots':{'images_root':str(self.repo/'images')}}
        body='---\ntitle: test\nactions: [qiita.publish]\nprivate: true\ntags: [FRB]\nimage_root: "%images_root%"\nimage_storage_mode: hash\n---\n![x](%image_root%/'+article.remote.split('/',1)[1]+')'
        plan=prepare({'body':body},self.config,ic)
        self.assertEqual(plan.assets[0].path,self.repo/article.remote)
        self.assertIn(article.url,plan.payload['body'])
        approved=self.g.preview(plan.assets)
        self.assertEqual(approved['excluded_images'],[draft.remote])
        self.assertEqual(self.g.ensure_all(plan.assets,approved=approved),{article.remote})
        self.assertIn(article.remote,self.cmd('ls-tree','-r','--name-only','HEAD'))
        self.assertNotIn(draft.remote,self.cmd('ls-tree','-r','--name-only','HEAD'))
        self.assertEqual((self.repo/draft.remote).read_bytes(),draft.content)
    def test_only_excluded_staged_image_does_not_commit(self):
        a=self.assets()[0]; p=self.repo/a.remote;p.parent.mkdir(parents=True);p.write_bytes(a.content)
        self.cmd('add',a.remote)
        approved=self.g.preview(())
        self.assertEqual(approved['changes'],[])
        self.assertEqual(approved['excluded_images'],[a.remote])
        self.assertEqual(self.g.ensure_all((),approved=approved),set())
        self.assertEqual(self.remote_head(),self.initial)
        self.assertEqual(self.cmd('rev-parse','HEAD').strip(),self.initial)
        self.assertIn('A  '+a.remote,self.cmd('status','--porcelain'))
    def test_unrelated_unpublished_hash_in_pending_commit_blocks_push(self):
        a=self.assets()[0];p=self.repo/a.remote;p.parent.mkdir(parents=True);p.write_bytes(a.content)
        self.cmd('add',a.remote);self.cmd('commit','-m','other draft')
        with self.assertRaisesRegex(GitError,'本文外の未公開画像が既存の未同期コミット'):
            self.g.preview(())
        self.assertEqual(self.remote_head(),self.initial)
        self.assertNotEqual(self.cmd('rev-parse','HEAD').strip(),self.initial)
        self.assertEqual(p.read_bytes(),a.content)
    def test_excluded_image_change_after_confirmation_rejected(self):
        article,draft=self.assets(True);p=self.repo/draft.remote;p.parent.mkdir(parents=True);p.write_bytes(draft.content)
        approved=self.g.preview((article,));p.write_bytes(PNG+b'changed')
        with self.assertRaisesRegex(GitError,'確認後'):
            self.g.ensure_all((article,),approved=approved)
        self.assertEqual(self.remote_head(),self.initial)
        self.assertFalse((self.repo/article.remote).exists())
    def test_excluded_image_unchanged_on_cancel_and_confirmation_lists_it(self):
        from publish import inspect_publication
        article,draft=self.assets(True);p=self.repo/draft.remote;p.parent.mkdir(parents=True);p.write_bytes(draft.content)
        body='---\ntitle: test\npublish_target: qiita\nprivate: true\ntags: [FRB]\n---\n![x](<'+article.path.as_posix()+'>)'
        plan=prepare({'body':body},self.config,self.ic)
        fake=FakeTransport();credential=self.root/'creds.json';credential.write_text(json.dumps({'default':'qiita','credentials':[{'name':'qiita','accessToken':'fake'}]}))
        self.config['qiita_credentials']=str(credential);q=Qiita(self.config,fake)
        confirmation=inspect_publication(plan,self.config,qiita=q,github=self.g)[-1]
        lists={s['caption']:s['items'] for s in confirmation['sections'] if s['type']=='list'}
        self.assertEqual(lists['同期除外（本文外の未公開画像・ローカルに保持）'],[draft.remote])
        self.assertEqual(lists['未コミット'],[])
        self.assertIsNone(execute(plan,self.config,qiita=q,github=self.g,approval=lambda _:False,journal=self.root/'journal.sqlite3'))
        self.assertEqual(self.remote_head(),self.initial);self.assertEqual(fake.writes,[])
        self.assertEqual(p.read_bytes(),draft.content)
    def test_in_place_hash_and_missing_restore(self):
        a=self.assets()[0];p=self.repo/a.remote;p.parent.mkdir(parents=True);p.write_bytes(PNG)
        (self.repo/'.gitignore').write_text('/FRB_Images/\n')
        cfg={'image_roots':{'root':str(self.repo/'FRB_Images')}}
        body='---\ntitle: test\nactions: [qiita.publish]\nprivate: true\ntags: [FRB]\nimage_root: "%root%"\nimage_storage_mode: hash\n---\n![x](%image_root%/'+a.remote.split('/',1)[1]+')'
        plan=prepare({'body':body},self.config,cfg);self.assertEqual(plan.assets[0].path,p);self.publish(plan.assets);head=self.remote_head()
        p.unlink();plan=prepare({'body':body},self.config,cfg);self.assertEqual(p.read_bytes(),PNG);self.publish(plan.assets);self.assertEqual(self.remote_head(),head)
    def test_existing_wrong_bytes_blocked(self):
        assets=self.assets();p=self.repo/assets[0].remote;p.parent.mkdir(parents=True);p.write_bytes(b'wrong')
        with self.assertRaisesRegex(GitError,'上書きしません'):self.publish(assets)
        self.assertEqual(p.read_bytes(),b'wrong');self.assertEqual(self.remote_head(),self.initial)
    def test_private_repo_blocked(self):
        self.public=False
        with self.assertRaisesRegex(ValueError,'public'):self.publish(self.assets())
        self.assertEqual(self.remote_head(),self.initial)
    def test_remote_ahead_blocked(self):
        other=self.root/'other';self.cmd('clone',str(self.remote),str(other),root=self.root)
        self.cmd('config','user.name','FRB Test',root=other);self.cmd('config','user.email','frb-test@example.invalid',root=other)
        (other/'article.md').write_text('remote change\n');self.cmd('commit','-am','remote change',root=other);self.cmd('push','origin','main',root=other)
        head=self.remote_head();assets=self.assets()
        with self.assertRaisesRegex(GitError,'リモート側'):self.publish(assets)
        self.assertEqual(self.remote_head(),head);self.assertFalse((self.repo/assets[0].remote).exists())
    def test_retry_own_failed_push(self):
        assets=self.assets();original=self.g.git.run
        def run(*args,**kwargs):
            if args[0]=='push':raise GitError('simulated push failure')
            return original(*args,**kwargs)
        with patch.object(self.g.git,'run',side_effect=run):
            with self.assertRaisesRegex(GitError,'simulated'):self.publish(assets)
        head=self.cmd('rev-parse','HEAD').strip();self.assertNotEqual(head,self.initial);self.assertEqual(self.remote_head(),self.initial)
        self.assertEqual(self.publish(assets),set());self.assertEqual(self.remote_head(),head)
    def test_url_verification_failure(self):
        assets=self.assets();self.fail_raw=True
        with self.assertRaisesRegex(ValueError,'一致しません'):self.publish(assets)
        self.assertNotEqual(self.remote_head(),self.initial);self.fail_raw=False;self.assertEqual(self.publish(assets),set())
    def test_deleted_hash_folder_recreated_without_commit(self):
        import shutil
        assets=self.assets();self.publish(assets);a=assets[0];head=self.remote_head()
        shutil.rmtree((self.repo/a.remote).parent.parent)
        self.assertFalse((self.repo/a.remote).exists())
        approved=self.g.preview(assets)
        self.assertEqual((self.repo/a.remote).read_bytes(),a.content)
        self.assertEqual(approved['changes'],[])
        self.assertEqual(self.g.ensure_all(assets,approved=approved),set())
        self.assertEqual(self.remote_head(),head)
    def test_unreferenced_public_image_deletion_blocked(self):
        assets=self.assets(True);self.publish(assets);head=self.remote_head()
        (self.repo/assets[1].remote).unlink()
        with self.assertRaisesRegex(GitError,'公開済み画像'):self.g.preview(assets[:1])
        self.assertEqual(self.remote_head(),head)
    def test_staged_deleted_referenced_image_restored(self):
        assets=self.assets();self.publish(assets);head=self.remote_head()
        self.cmd('rm',assets[0].remote)
        approved=self.g.preview(assets);self.g.ensure_all(assets,approved=approved)
        self.assertEqual(self.remote_head(),head);self.assertEqual(self.cmd('status','--porcelain'),'')
    def test_target_parsing_real_git_config(self):
        self.target_patch.stop()
        self.cmd('remote','set-url','origin','https://github.com/tamasub/FRB.git')
        self.assertEqual(GitRepo(self.config).target(),('tamasub','FRB','main'))
        self.cmd('remote','set-url','--push','origin','https://github.com/tamasub/Other')
        with self.assertRaisesRegex(ValueError,'一致'):GitRepo(self.config).target()
    def test_wrong_root(self):
        path=self.repo/'FRB_Images';path.mkdir()
        config={'image_publish':{**self.config['image_publish'],'repository_path':str(path)}}
        with self.assertRaisesRegex(ValueError,'Git管理ルート'):GitRepo(config)

if __name__=='__main__': unittest.main(verbosity=2)
