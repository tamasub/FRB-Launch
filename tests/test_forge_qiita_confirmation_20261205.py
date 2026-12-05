"""Shared native approval regression, without real Qt or network."""
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import Mock
import pytest
import forge_action_host as host

@pytest.fixture
def setup(tmp_path, monkeypatch):
    qt=ModuleType('PySide6.QtWidgets');qt.QMessageBox=NS(StandardButton=NS(Yes=1))
    monkeypatch.setitem(sys.modules,'PySide6.QtWidgets',qt)
    background=ModuleType('processing_display');background._run_qt_background=lambda fn:fn();background.processing_display=lambda:NS(run_reported=lambda fn,**kw:fn(lambda e:None))
    monkeypatch.setitem(sys.modules,'processing_display',background)
    folder=tmp_path/'examples/forge/qiita_publish';folder.mkdir(parents=True)
    script=folder/'publish.py';script.write_text('pass');doc=folder/'doc.json';doc.write_text('{}')
    request={'action':{'enabled':True,'script':'publish.py','show_progress':True,'show_completion':True},'snapshot':{'body':'未保存'}}
    seal='a'*64
    sections=[{'type':'list','caption':'未コミット','items':[' M .gitignore']},{'type':'list','caption':'コミット済み・未同期','items':['articles/test.md']}]
    paths=[]
    def prepare(script_path,inp,out):
        assert script_path==script and json.loads(inp.read_text(encoding='utf8'))==request['snapshot']
        assert not (inp.parent/'approved.json').exists();paths.append(inp)
        return {'seal':seal,'sections':sections,'title':'Qiita 投稿 — 実行確認','question':'Git同期とQiita投稿を実行しますか？','yes_text':'同期して投稿'}
    preflight=Mock(side_effect=prepare);monkeypatch.setattr(host,'_prepare_installed_action',preflight)
    def run(script_path,inp,out,**kw):
        assert json.loads((inp.parent/'approved.json').read_text(encoding='utf8'))=={'seal':seal}
        assert json.loads(inp.read_text(encoding='utf8'))==request['snapshot']
        return NS(success=True,message='完了',error='',returncode=0)
    controller=NS(_action_running=False,run_action=Mock(side_effect=run),notify=Mock())
    kwargs=dict(owner=None,controller=controller,launch_home=tmp_path,git_options=tmp_path/'unused')
    return NS(doc=doc,script=script,request=request,kwargs=kwargs,preflight=preflight,controller=controller,sections=sections,paths=paths)

def test_one_native_confirmation_then_execute(setup):
    s=setup;confirm=Mock(return_value=1)
    assert host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)['success']
    confirm.assert_called_once();s.preflight.assert_called_once();s.controller.run_action.assert_called_once()
    assert confirm.call_args.kwargs['yes_text']=='同期して投稿'
    assert confirm.call_args.kwargs['sections'][:2]==s.sections
    assert not s.paths[0].exists() and s.doc.read_text()=='{}'

def test_cancel_has_no_execution(setup):
    s=setup;confirm=Mock(return_value=0)
    assert not host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)['success']
    confirm.assert_called_once();s.controller.run_action.assert_not_called()
    assert not s.paths[0].exists()

def test_changed_script_blocks_execution(setup):
    s=setup
    def confirm(*args,**kwargs):
        s.script.write_text('changed');return 1
    with pytest.raises(ValueError,match='確認後'):host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)
    s.controller.run_action.assert_not_called()

def test_other_script_cannot_opt_into_preflight(setup):
    s=setup;other=s.doc.parent/'other.py';other.write_text('pass');s.request['action']['script']='other.py'
    s.request['snapshot']['seal']='a'*64
    confirm=Mock(return_value=0)
    assert not host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)['success']
    s.preflight.assert_not_called();s.controller.run_action.assert_not_called()
    assert confirm.call_args.kwargs['yes_text']=='実行'


def test_preflight_failure_visible_and_releases_request(setup):
    s=setup;confirm=Mock(return_value=1)
    s.preflight.side_effect=ValueError('事前確認エラー')
    with pytest.raises(ValueError,match='事前確認エラー'):
        host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)
    confirm.assert_not_called();s.controller.run_action.assert_not_called()
    s.controller.notify.assert_called_once()
    assert s.controller.notify.call_args.args[0].detail=='事前確認エラー'
    assert not s.controller._forge_request_running
    s.preflight.side_effect=None
    s.preflight.return_value={'seal':'a'*64,'sections':s.sections,'title':'確認','question':'実行？','yes_text':'実行'}
    assert host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)['success']
    confirm.assert_called_once()


def test_result_property_updates_forwarded_only_on_success(setup):
    s=setup;confirm=Mock(return_value=1)
    s.controller.run_action.side_effect=None
    for success in (True,False):
        s.controller.run_action.return_value=NS(success=success,message='結果',error='',returncode=0 if success else 1,property_updates={'qiita_id':'a'*20})
        result=host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)
        assert ('property_updates' in result)==success
        if success: assert result['property_updates']=={'qiita_id':'a'*20}


def test_registered_action_uses_installed_script_not_document_path(setup):
    s=setup; home=s.kwargs['launch_home']; installed=home/'src/blog/publish.py';installed.parent.mkdir(parents=True);installed.write_text('pass')
    (home/'defaults').mkdir();(home/'defaults/forger_actions.json').write_text(json.dumps({'actions':{'qiita.publish':{'script':'src/blog/publish.py','preflight':True}}}))
    s.request['action']['action_ref']='qiita.publish';s.request['action']['script']='malicious.py'
    s.preflight.side_effect=None;s.preflight.return_value={'seal':'a'*64,'sections':s.sections,'title':'確認','question':'実行？','yes_text':'実行'}
    s.controller.run_action.side_effect=None;s.controller.run_action.return_value=NS(success=True,message='完了',error='',returncode=0)
    confirm=Mock(return_value=1);assert host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)['success']
    confirm.assert_called_once();assert s.preflight.call_args.args[0]==installed;assert s.controller.run_action.call_args.args[0]==installed
    s.request['action']['action_ref']='unknown'
    with pytest.raises(ValueError,match='未登録'):host.run_document_action(s.doc,s.request,confirm=confirm,**s.kwargs)
