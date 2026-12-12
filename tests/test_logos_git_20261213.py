"""Temporary repositories only; no real FRB commits and no network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
from unittest.mock import Mock
from urllib.request import Request,urlopen
from urllib.error import HTTPError

LAUNCH=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LAUNCH/'src'))
sys.path.insert(0,str(LAUNCH.parent/'FRB_Studio/container'))
from logos.engine.work_expression import Expressions
from logos_git import prepare, sections, run_batch
from message_dialog_contract import validate_sections
from logos_menu import attach, ITEM_ID
from launch_virtual_tree import virtual_lookup_node, virtual_execution_row
from logos_launch import open_host

COMMAND='Git.Commit(全FRBリポジトリ).コメント(ダウンロード.files(拡張子:Zip).最新.名前)'


def git(repo,*args):
    return subprocess.run(['git',*args],cwd=repo,check=True,text=True,capture_output=True).stdout.strip()


@pytest.fixture
def repos(tmp_path):
    rs=[]
    for ident in ['frb','launch','studio']:
        p=tmp_path/ident;p.mkdir();git(p,'init','-q');git(p,'config','user.email','test@example.test');git(p,'config','user.name','Test');
        (p/'a.txt').write_text('old');git(p,'add','a.txt');git(p,'commit','-qm','initial')
        rs.append({'id':ident,'name':ident,'path':str(p)})
    config=tmp_path/'git.json';config.write_text(json.dumps({'version':2,'enabled':True,'include_untracked':False,'repositories':rs}))
    return config,[Path(r['path']) for r in rs]


def downloads(tmp_path):
    folder=tmp_path/'Downloads';folder.mkdir()
    for filename,stamp in [('old.zip',100),('新しい.ZIP',200),('new.txt',300)]:
        f=folder/filename;f.write_text('fixture');os.utime(f,(stamp,stamp))
    (folder/'folder.zip').mkdir()
    return folder


def test_expression_intent_and_reuse(tmp_path):
    expr=Expressions(downloads(tmp_path))
    assert expr.evaluate(COMMAND)==('ready_commit',{'repositories':['frb','launch','studio'],'message':'新しい.ZIP'})
    assert expr.evaluate(COMMAND.replace('全FRBリポジトリ','FRB,FRB_Launch,FRB_Studio'))==expr.evaluate(COMMAND)
    assert expr.run('ダウンロード.files(拡張子:Zip).最新.名前',None)['rows']==[['新しい.ZIP']]
    assert expr.evaluate('Git.Status(FRB)')==('status',{'repositories':['frb']})
    runner=Mock()
    for cmd in ['Git.Commit(FRB)','Git.Commit(FRB,FRB).コメント(ダウンロード.files(拡張子:Zip).最新.名前)','Git.Commit(FRB).コメント(ダウンロード.files(拡張子:Pdf).最新.名前)','Git.Push(FRB)','Git.Commit(FRB).コメント(Git.Status(FRB))']:
        with pytest.raises(ValueError): expr.run(cmd,runner)
    runner.assert_not_called()


def test_batch_real_git_and_shared_sections(repos):
    config, paths=repos
    (paths[0]/'a.txt').write_text('first');(paths[2]/'a.txt').write_text('last');(paths[2]/'untracked.txt').write_text('do not commit')
    plan=prepare(config,['frb','launch','studio']);dialog=validate_sections(sections(plan,'日本語.ZIP'))
    assert sum(s.get('caption')=='コミットメッセージ' for s in dialog)==1
    assert sum(s.get('caption')=='リポジトリ' for s in dialog)==3
    assert [git(p,'log','-1','--format=%s') for p in paths]==['initial']*3 # preview does not commit
    report=Mock();output=run_batch(config,plan,'日本語.ZIP',report)
    assert [r[1] for r in output['rows']]==['成功','スキップ','成功']
    assert [git(p,'log','-1','--format=%s') for p in paths]==['日本語.ZIP','initial','日本語.ZIP']
    assert git(paths[2],'ls-files')=='a.txt';assert report.call_count==2


def test_stale_preflight_no_commit(repos):
    config,paths=repos;(paths[0]/'a.txt').write_text('new');plan=prepare(config,['frb','launch','studio'])
    (paths[1]/'a.txt').write_text('unexpected')
    with pytest.raises(ValueError,match='確認後'):run_batch(config,plan,'zip')
    assert [git(p,'log','-1','--format=%s') for p in paths]==['initial']*3


def test_partial_failure_stops_remaining(repos,monkeypatch):
    config,paths=repos
    for p in paths:(p/'a.txt').write_text('new')
    import logos_git
    original=logos_git.commit_tracked_changes
    def fail(repo,*args,**kwargs):
        if repo==paths[1]:raise RuntimeError('fixture failure')
        return original(repo,*args,**kwargs)
    monkeypatch.setattr(logos_git,'commit_tracked_changes',fail)
    out=run_batch(config,prepare(config,['frb','launch','studio']),'zip')
    assert out['outcome']=='error' and [r[1] for r in out['rows']]==['成功','失敗','未実行']
    assert [git(p,'log','-1','--format=%s') for p in paths]==['zip','initial','initial']


def test_menu_projection_no_user_write():
    original={'pages':[{'page_id':'work','title':'My Work'}],'items':[]}
    runtime=attach(original);assert original['items']==[] and attach(runtime)==runtime
    row=virtual_lookup_node(original['pages'],original['items'],'work',ITEM_ID,runtime['items'])
    assert row['runtime_catalog']=='logos_console'
    assert virtual_execution_row([],runtime['items'],'work',ITEM_ID)['launch_actions']==[{'launch_action_type':'LogosConsole'}]
    assert virtual_execution_row([],runtime['items'],'work','fake') is None


def test_work_http_and_sample_denial(tmp_path,monkeypatch):
    downloads(tmp_path);monkeypatch.setenv('USERPROFILE',str(tmp_path))
    runner=Mock(return_value={'columns':['結果'],'rows':[['mock']],'trace':[]})
    h=open_host(LAUNCH,tmp_path,git_runner=runner)
    sample=open_host(LAUNCH,tmp_path)
    def post(host,cmd):
        with urlopen(Request(host.url+'api/run',data=json.dumps({'command':cmd}).encode(),headers={'Content-Type':'application/json'}),timeout=5) as r:return json.load(r)
    try:
        assert post(h,COMMAND)['rows']==[['mock']]
        runner.assert_called_once_with('ready_commit',{'repositories':['frb','launch','studio'],'message':'新しい.ZIP'})
        with pytest.raises(HTTPError):post(sample,COMMAND)
        with pytest.raises(HTTPError):post(h,'Git.Push(FRB)')
        assert runner.call_count==1
    finally:h.close();sample.close()


def test_single_confirmation_cancel_and_all_clean(repos):
    from logos_git import execute_confirmed
    config,paths=repos
    ids=['frb','launch','studio']
    confirm=Mock(return_value=False); execute=Mock()
    clean=execute_confirmed(prepare(config,ids),'zip',confirm=confirm,execute=execute)
    assert all(r[1]=='スキップ' for r in clean['rows']);confirm.assert_not_called();execute.assert_not_called()
    for p in paths:(p/'a.txt').write_text('new')
    plan=prepare(config,ids)
    cancelled=execute_confirmed(plan,'zip',confirm=confirm,execute=execute)
    assert cancelled['outcome']=='cancelled';confirm.assert_called_once();execute.assert_not_called()
    assert [git(p,'log','-1','--format=%s') for p in paths]==['initial']*3
    confirm.reset_mock();confirm.return_value=True
    execute.side_effect=lambda:run_batch(config,plan,'zip')
    committed=execute_confirmed(plan,'zip',confirm=confirm,execute=execute)
    confirm.assert_called_once();execute.assert_called_once()
    assert [r[1] for r in committed['rows']]==['成功']*3
