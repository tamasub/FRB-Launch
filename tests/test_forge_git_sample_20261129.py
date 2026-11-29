import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from forge_git_contract import commit_inputs
from forge_action_host import run_document_action


def test_git_sample_real_commit(tmp_path, monkeypatch):
    repo=tmp_path/'repo';repo.mkdir()
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()
    git('init','-q');git('config','user.name','Forge Test');git('config','user.email','forge@example.invalid')
    (repo/'file.txt').write_text('before');git('add','file.txt');git('commit','-qm','base')
    (repo/'file.txt').write_text('after');(repo/'untracked.txt').write_text('untracked')
    state=tmp_path/'FRBLaunch'/'UserConfig';state.mkdir(parents=True)
    options={'version':2,'enabled':True,'include_untracked':False,'repositories':[{'id':'test','name':'Test','path':str(repo)}]}
    (state/'git_commit_options.json').write_text(json.dumps(options),encoding='utf8')
    archive=tmp_path/'日本語.zip';archive.touch()
    input_path=tmp_path/'input.json';result_path=tmp_path/'result.json'
    data={'zip_path':str(archive),'repository_id':'test','commit_message':''};input_path.write_text(json.dumps(data),encoding='utf8')
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    with pytest.raises(ValueError):commit_inputs({**data,'repository_id':''},options)
    result=subprocess.run([sys.executable,str(ROOT/'examples/forge/git_commit.py'),str(input_path),str(result_path)],capture_output=True,encoding='utf8')
    assert result.returncode==0,result.stderr+result.stdout
    assert git('log','-1','--format=%s')=='日本語.zip'
    assert git('status','--porcelain')=='?? untracked.txt'
    assert json.loads(result_path.read_text(encoding='utf8'))['message']=='Gitコミット完了'
    assert 'FRB_PROGRESS ' in result.stdout
    assert git('remote')==''


def test_native_confirm_snapshot_and_flags(tmp_path,monkeypatch):
    qt=ModuleType('PySide6.QtWidgets');qt.QMessageBox=NS(StandardButton=NS(Yes=1));monkeypatch.setitem(sys.modules,'PySide6.QtWidgets',qt)
    script=tmp_path/'run.py';script.write_text('pass');doc=tmp_path/'doc.json';doc.write_text('{}')
    request={'action':{'enabled':True,'script':'run.py','show_progress':False,'show_completion':False},'snapshot':{'body':'未保存'}}
    paths=[]
    def run(script_path,inp,out,**kw):
        assert script_path==script and json.loads(inp.read_text(encoding='utf8'))==request['snapshot']
        assert not out.exists() and not kw['show_progress'] and not kw['show_completion'];paths.append(inp)
        return NS(success=True,message='完了',error='',returncode=0)
    controller=NS(_action_running=False,run_action=Mock(side_effect=run))
    kwargs=dict(owner=None,controller=controller,launch_home=tmp_path,git_options=tmp_path/'unused')
    assert not run_document_action(doc,request,confirm=Mock(return_value=0),**kwargs)['success'];controller.run_action.assert_not_called()
    assert run_document_action(doc,request,confirm=Mock(return_value=1),**kwargs)['success']
    assert doc.read_text()=='{}' and not paths[0].exists() and not controller._forge_request_running

def test_git_confirmation_sections(tmp_path,monkeypatch):
    from message_dialog_contract import validate_sections
    import context_menu_actions as actions
    qt=ModuleType('PySide6.QtWidgets');qt.QMessageBox=NS(StandardButton=NS(Yes=1));monkeypatch.setitem(sys.modules,'PySide6.QtWidgets',qt)
    background=ModuleType('processing_display');background._run_qt_background=lambda fn:fn();monkeypatch.setitem(sys.modules,'processing_display',background)
    folder=tmp_path/'examples/forge';folder.mkdir(parents=True);script=folder/'git_commit.py';script.write_text('pass');doc=folder/'doc.json';doc.write_text('{}')
    archive=tmp_path/'日本語.zip';archive.touch()
    options={'version':2,'enabled':True,'include_untracked':False,'repositories':[{'id':'test','name':'FRB Launch','path':str(tmp_path)}]}
    changes=[f' M src/{i}.py' for i in range(53)]
    monkeypatch.setattr(actions,'read_git_commit_options',lambda _:options)
    monkeypatch.setattr(actions,'git_commit_preview',lambda _:dict(repository=tmp_path,changes=changes,include_untracked=False))
    request={'action':{'enabled':True,'script':'git_commit.py','show_progress':True,'show_completion':True},'snapshot':{'zip_path':str(archive),'repository_id':'test','commit_message':''}}
    controller=NS(_action_running=False,run_action=Mock())
    confirm=Mock(return_value=0)
    assert not run_document_action(doc,request,owner=None,confirm=confirm,controller=controller,launch_home=tmp_path,git_options=tmp_path/'unused')['success']
    sections=validate_sections(confirm.call_args.kwargs['sections'])
    assert sections[0]['value']=='FRB Launch' and sections[1]['value']=='日本語.zip'
    assert sections[2]['items']==changes and str(tmp_path) in sections[-1]['value']
    controller.run_action.assert_not_called()
