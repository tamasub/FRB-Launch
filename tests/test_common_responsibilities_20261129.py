"""Behavioral tests for common owners; runs without Windows or Qt."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import Mock
import pytest
import log_manager as logs
import script_execution as scripts
import processing_display as processing
from log_retention import script_run_retention_days

ROOT = Path(__file__).resolve().parents[1]


def test_text_timestamp_japanese_and_rotation(tmp_path):
    path = tmp_path/'app.log'
    assert logs.append_text(path, '日本語', max_bytes=1)
    assert re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d 日本語\n', path.read_text())
    assert logs.append_text(path, '次の記録', max_bytes=1)
    assert '日本語' in path.with_name('app.log.old').read_text()
    assert '次の記録' in path.read_text()
    assert logs.append_text(path, '第三の記録', max_bytes=1)
    assert '次の記録' in path.with_name('app.log.old').read_text()


def test_jsonl_concurrent_and_existing_fields(tmp_path):
    path = tmp_path/'trace.jsonl'
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(lambda i: logs.append_json(path, {'event':'日本語','i':i}), range(100)))
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert sorted(row['i'] for row in rows) == list(range(100))
    assert all(row['time'] and row['event']=='日本語' for row in rows)


def test_run_log_retention_protects_current_and_unrelated(tmp_path):
    old = tmp_path/('20260101_010101_'+'a'*32+'.log')
    old.write_bytes(b'old')
    os.utime(old,(time.time()-31*86400,)*2)
    unrelated = tmp_path/'my-important.log'; unrelated.write_bytes(b'keep')
    with logs.capture_run(tmp_path) as (first, stream):
        logs.write_raw(stream, b'\x81\x40\n')
        assert not old.exists() and unrelated.read_bytes()==b'keep'
        os.utime(first,(time.time()-40*86400,)*2)
        with logs.capture_run(tmp_path) as (second, output):
            logs.write_raw(output, b'new')
            assert first.exists() and second != first
    assert first.read_bytes()==b'\x81\x40\n'
    assert second.read_bytes()==b'new'


def test_retention_policy_disable_and_invalid(tmp_path):
    opt=tmp_path/'policy.json'
    opt.write_text('{"enabled":false}')
    assert script_run_retention_days(opt) is None
    opt.write_text('{"script_run_retention_days":3}')
    assert script_run_retention_days(opt)==3
    opt.write_text('{"script_run_retention_days":-1}')
    with pytest.warns(RuntimeWarning):
        assert script_run_retention_days(opt) is None


def test_real_child_roundtrip_with_unicode_and_result(tmp_path,monkeypatch):
    # Replace only the Windows interpreter lookup; execute the real local child.
    original=scripts.hidden_command
    def host(path,env,arguments=(),**kwargs):
        command=original(path,env,arguments,**kwargs)
        assert command[:2]==['py.exe','-3']
        return [sys.executable, *command[2:]]
    monkeypatch.setattr(scripts,'hidden_command',host)
    input_path=tmp_path/'入力 資料 & %.json'; input_path.write_text('{"month":"11月"}',encoding='utf-8')
    result_path=tmp_path/'結果.json'
    script=tmp_path/'業務.py'
    script.write_text('''import json,sys
from pathlib import Path
x=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
print('通常ログ',flush=True)
print('FRB_PROGRESS '+json.dumps({'type':'MESSAGE','message':'読込中'},ensure_ascii=False),flush=True)
print('FRB_PROGRESS '+json.dumps({'type':'PROGRESS','message':'処理中','current':2,'total':3},ensure_ascii=False),flush=True)
print('FRB_PROGRESS invalid',flush=True)
Path(sys.argv[2]).write_text(json.dumps({'message':x['month']+' 完了','detail':'3件'},ensure_ascii=False),encoding='utf-8')
''',encoding='utf-8')
    events=[]
    result=scripts.execute_action(script,tmp_path/'logs',input_path,result_path,progress=events.append)
    assert result.success and result.source=='FRB Forge' and result.message=='11月 完了' and result.detail=='3件'
    assert [e['type'] for e in events]==['MESSAGE','PROGRESS']
    assert events[1]['current']==2
    assert '通常ログ' in scripts.read_log(result) and 'FRB_PROGRESS invalid' in scripts.read_log(result)
    assert input_path.read_text(encoding='utf-8')=='{"month":"11月"}'
    # Existing result is rejected rather than reporting stale success.
    assert not scripts.execute_action(script,tmp_path/'logs',input_path,result_path).success


@pytest.mark.parametrize('body',[b'FRB_PROGRESS []',b'FRB_PROGRESS {"type":"PROGRESS","message":"x","current":4,"total":3}',b'FRB_PROGRESS {"type":"MESSAGE","message":123}',b'normal log'])
def test_invalid_progress_is_not_a_control_event(body):
    assert scripts.parse_progress(body) is None


def test_result_contract_error_keeps_exit_code(tmp_path,monkeypatch):
    script=tmp_path/'a.py';script.touch()
    inp=tmp_path/'input.json';inp.write_text('{}')
    out=tmp_path/'result.json'
    def run(*args,**kwargs):
        out.write_text('[]')
        return subprocess.CompletedProcess([],0)
    monkeypatch.setattr(scripts,'run_internal_process',run)
    result=scripts.execute_action(script,tmp_path/'logs',inp,out)
    assert not result.success and result.returncode==0 and 'Result JSON' in result.error


@pytest.mark.parametrize('suffix',['.ps1','.py','.mjs','.exe','.bat'])
def test_action_argument_contract_keeps_paths_literal(tmp_path,suffix):
    script=tmp_path/('work'+suffix);script.touch(); env={}
    args=[str(tmp_path/'日本語 & %TEMP% !.json'),str(tmp_path/'result.json')]
    command=scripts.hidden_command(script,env,args,extended=True)
    if suffix=='.bat':
        assert command=='cmd.exe /d /v:off /s /c ""%FRB_COMPLETION_SCRIPT_PATH%" "%FRB_COMPLETION_ARG_0%" "%FRB_COMPLETION_ARG_1%""'
        assert env['FRB_COMPLETION_ARG_0']==args[0]
        with pytest.raises(ValueError): scripts.hidden_command(script,{},['x" & bad'],extended=True)
    else:
        assert command[-2:]==args
    if suffix in ('.mjs','.exe'):
        assert not scripts.supports_script(script)  # unchanged Launch menu


def test_common_guard_rejects_new_bypasses(tmp_path):
    spec=importlib.util.spec_from_file_location('common_guard', ROOT/'scripts/check_common_responsibilities.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
    assert not guard.violations(ROOT)
    (tmp_path/'src').mkdir();(tmp_path/'src'/'new.py').write_text('''import subprocess as sp
sp.Popen(['x'])
app.setOverrideCursor('wait')
CompletionBalloon(result, False, None, None, 0)
open('new.log','a')
''')
    issues=guard.violations(tmp_path)
    assert len(issues)==4
    assert all('bypasses shared' in issue for issue in issues)


def test_reported_display_delivers_only_on_owner_and_always_releases(monkeypatch):
    class Timer:
        def __init__(self): self.timeout=NS(connect=lambda fn:setattr(self,'tick',fn))
        def setInterval(self,interval): pass
        def start(self): pass
        def stop(self): pass
    qt=ModuleType('PySide6.QtCore');qt.QTimer=Timer
    monkeypatch.setitem(sys.modules,'PySide6.QtCore',qt)
    dialog=Mock();app=Mock();manager=processing.ProcessingDisplay(app,'wait','exclude',lambda *a,**kw:dialog)
    monkeypatch.setattr(processing,'_run_qt_background',lambda callback:callback())
    def work(report):
        report({'type':'MESSAGE','message':'準備中'})
        report({'type':'PROGRESS','message':'処理中','current':1,'total':2})
        return 'result'
    assert manager.run_reported(work)=='result'
    dialog.report.assert_called_once_with({'type':'PROGRESS','message':'処理中','current':1,'total':2})
    dialog.close.assert_called_once();app.restoreOverrideCursor.assert_called_once()
    assert manager.depth==0
    def fail(report): raise OSError('failure')
    with pytest.raises(OSError): manager.run_reported(fail)
    assert manager.depth==0 and app.restoreOverrideCursor.call_count==2


def test_common_completion_entry_reuses_notification_and_processing(monkeypatch,tmp_path):
    source=(ROOT/'src/script_completion_ui.py').read_text()
    tree=ast.parse(source)
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ScriptCompletionController')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='run_action')
    env={};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<adapter>','exec'),env)
    result=object(); execute=Mock(return_value=result)
    monkeypatch.setattr(scripts,'execute_action',execute)
    manager=NS(run_reported=lambda callback,**kw:callback('progress sink'))
    monkeypatch.setattr(processing,'processing_display',lambda:manager)
    owner=NS(_action_running=False, _retention_days=lambda:30,log_dir=tmp_path,notify=Mock())
    assert env['run_action'](owner,'script','input','result') is result
    owner.notify.assert_called_once_with(result)
    assert execute.call_args.kwargs==dict(progress='progress sink',source='FRB Forge',retention_days=30)
    assert not owner._action_running
