"""Portable tests of the actual workspace methods (Qt native rendering is separate)."""
import ast
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'src/forger_workspace.py').read_text(encoding='utf8')
TREE = ast.parse(SOURCE)


def func(name, file='forger_workspace.py', **env):
    tree = TREE if file == 'forger_workspace.py' else ast.parse((ROOT/'src'/file).read_text(encoding='utf8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    env.update(json=json, os=os, Path=Path);env.setdefault('time',time)
    exec(compile(ast.Module(body=[node], type_ignores=[]), file, 'exec'), env)
    return env[name]


def session(name):
    return NS(_document_path=Path(name), _close_pending=False, _close_approved=False,
              _action_pending=False, _airgrid_windows=[], _page=Mock(), _process=object(),
              view=Mock(), close=Mock(return_value=True), request_save=Mock(), _store_editor_heights=Mock())


def workspace():
    a,b,c=(session(x) for x in ['A.json','B.json','C.json'])
    surface=NS(owner=Mock(), views={x:s.view for x,s in zip('abc',(a,b,c))}, tabs=Mock(), add=Mock(),
               detach=Mock(), restore_view=Mock(), sync_tabs=Mock())
    w=NS(sessions=dict(zip('abc',(a,b,c))),active_key='b',_dirty={'a':True,'b':True},_polling=set(),
         _close_pending=False,_close_approved=False,_closing=False,_close_ticket=0,
         _surface=surface, _desktop_shell=None, _confirm=Mock(return_value=1), _show_status=Mock(),
         _sync=Mock(), _session_closed=Mock(), dialog_owner=Mock(), close=Mock(), _timer=Mock(),
         active_document_changed=Mock(), _document_path=b._document_path, view=b.view, _status_override=None)
    w._cancel_close=lambda keys:func('_cancel_close')(w,keys)
    return w,a,b,c


@pytest.mark.parametrize('payload,expected', [(None,'unknown'),('invalid','unknown'),('{}','unknown'),
    ('{"dirty":false}','clean'),('{"dirty":true}','dirty'),('{"dirty":false,"saving":true}','busy'),
    ('{"saving":true}','busy')])
def test_close_state_never_treats_unknown_or_busy_as_clean(payload,expected):
    assert func('decode_close_state')(payload)[0]==expected


def test_tab_switch_and_shortcuts_are_current_document_only():
    w,a,b,c=workspace()
    select=func('select')
    w.select=lambda key:select(w,key)
    assert select(w,'a') and w.active_key=='a'
    func('request_save')(w);a.request_save.assert_called_once();b.request_save.assert_not_called()
    func('step')(w,1);assert w.active_key=='b'
    func('step')(w,-1);assert w.active_key=='a'
    func('step')(w,-1);assert w.active_key=='c'
    func('request_save')(w);c.request_save.assert_called_once()
    for s in (a,b,c): s._page.runJavaScript.assert_not_called();s.close.assert_not_called()


def test_move_preserves_all_pages_and_processes():
    w,a,b,c=workspace();old=w._surface;dest=Mock()
    before=[(s._page,s._process) for s in (a,b,c)]
    func('_move_views')(w,dest)
    assert w._surface is dest and w.active_key=='b'
    for key,s in w.sessions.items():
        old.detach.assert_any_call(key,s);dest.restore_view.assert_any_call(key,s)
        s.close.assert_not_called();s.request_save.assert_not_called()
    assert [(s._page,s._process) for s in (a,b,c)]==before


def finish(w,keys,states,answer=1):
    w._closing=True;w._close_ticket=1;w._confirm.return_value=answer
    for k in keys:w.sessions[k]._close_pending=True
    func('_finish_close',QMessageBox=NS(StandardButton=NS(Yes=1)))(w,1,keys,states)


def test_close_all_cancel_leaves_even_clean_tab_untouched():
    w,a,b,c=workspace()
    finish(w,['a','b','c'],{'a':('clean',{}),'b':('dirty',{}),'c':('unknown',{})},answer=0)
    assert list(w.sessions)==['a','b','c'] and not w._closing
    for s in (a,b,c):s.close.assert_not_called();assert not s._close_pending
    w._confirm.assert_called_once();assert 'B.json' in w._confirm.call_args.args[1] and 'C.json' in w._confirm.call_args.args[1]
    assert 'A.json' not in w._confirm.call_args.args[1]


def test_close_busy_never_confirms_or_closes_any_tab():
    w,a,b,c=workspace()
    finish(w,['a','b','c'],{'a':('clean',{}),'b':('busy',{}),'c':('dirty',{})})
    w._confirm.assert_not_called();w._show_status.assert_called_once()
    for s in (a,b,c):s.close.assert_not_called()


def test_close_one_dirty_tab_keeps_other_sessions_and_active_key():
    w,a,b,c=workspace()
    finish(w,['a'],{'a':('dirty',{'editorHeights':{'body':420}})})
    assert list(w.sessions)==['b','c'] and w.active_key=='b'
    a.close.assert_called_once();a._store_editor_heights.assert_called_once_with({'body':420})
    b.close.assert_not_called();c.close.assert_not_called();w.close.assert_not_called()
    w._session_closed.assert_called_once_with('a')


def test_close_active_selects_adjacent_and_close_all_stops_workspace():
    w,a,b,c=workspace()
    finish(w,['b'],{'b':('clean',{})});assert w.active_key=='c';w._confirm.assert_not_called()
    b.close.assert_called_once();a.close.assert_not_called();c.close.assert_not_called()
    finish(w,['a','c'],{'a':('dirty',{}),'c':('clean',{})})
    assert not w.sessions and w._close_approved
    w.close.assert_called_once();w._timer.stop.assert_called_once()
    a.close.assert_called_once();c.close.assert_called_once()


def test_close_checks_all_before_any_discard_and_timeout_preserves_all():
    w,a,b,c=workspace();callbacks={};scheduled=[]
    w._finish_close=Mock();w._close_timeout=Mock()
    a._page.runJavaScript.side_effect=lambda _,cb:callbacks.update(a=cb)
    b._page.runJavaScript.side_effect=lambda _,cb:callbacks.update(b=cb)
    qtimer=NS(singleShot=lambda ms,fn:scheduled.append((ms,fn)))
    func('_begin_close',QTimer=qtimer,decode_close_state=func('decode_close_state'))(w,['a','b'])
    callbacks['a']('{"dirty":false}');assert not any(ms==0 for ms,_ in scheduled)
    callbacks['b']('{"dirty":true}');assert any(ms==0 for ms,_ in scheduled)
    [fn() for ms,fn in scheduled if ms==0];w._finish_close.assert_called_once()
    func('_close_timeout')(w,w._close_ticket,['a','b'],{})
    assert not w._closing and list(w.sessions)==['a','b','c']
    for s in (a,b,c):s.close.assert_not_called()


def test_native_tab_state_poll_is_read_only():
    editor=(ROOT.parent/'FRB_Studio/components/generic_editor/editor.js').read_text(encoding='utf8')
    assert 'window.frbEditorTabState=()=>JSON.stringify({dirty:editor.dirty})' in editor
    assert 'workspace_tabs' in editor and 'window.frbEditorCloseState' in editor
    assert 'FRB Launchへ戻す' in SOURCE and '第3列へ戻す' not in SOURCE


def test_path_reopen_uses_same_workspace_without_constructing_session(tmp_path):
    path=tmp_path/'記事.json';path.write_text('{}')
    key=os.path.normcase(str(path.resolve()))
    w=NS(_close_pending=False,_close_approved=False,select=Mock())
    launch=NS(_generic_document_windows={key:object()},_forger_workspace=w,_show_forger_workspace=Mock())
    # Imports inside the production method are not needed by the duplicate path.
    node=next(n for n in ast.walk(ast.parse((ROOT/'src/app.py').read_text(encoding='utf8'))) if isinstance(n,ast.FunctionDef) and n.name=='open_generic_document')
    node.body=[n for n in node.body if not isinstance(n,ast.ImportFrom)]
    env={'Path':Path,'os':os,'time':time};exec(compile(ast.Module(body=[node],type_ignores=[]),'app.py','exec'),env)
    assert env['open_generic_document'](launch,str(path),dock=False) is w
    w.select.assert_called_once_with(key);launch._show_forger_workspace.assert_called_once_with(w)
    assert func('generic_document_session','app.py')(launch,str(path)) is w


def test_external_workspace_receives_new_file_without_creating_dock():
    w=NS(is_desktop=lambda:True)
    launch=NS(_forger_workspace=w,open_generic_document=Mock())
    view=NS(launcher=launch)
    assert func('show_generic_document_preview','expanded_view.py')(view,'別記事.json')
    launch.open_generic_document.assert_called_once_with('別記事.json',dock=False)


def test_find_shortcut_only_targets_active_document():
    w,a,b,c=workspace()
    func('request_find')(w)
    b._page.runJavaScript.assert_called_once_with('window.frbEditorFind ? window.frbEditorFind() : false')
    a._page.runJavaScript.assert_not_called();c._page.runJavaScript.assert_not_called()
    w._close_pending=True
    func('request_find')(w)
    assert b._page.runJavaScript.call_count==1

def test_startup_metrics_receipt_uses_native_elapsed_without_navigation():
    summary={'trace':'web.startup.summary','metrics':{'success':1,'ready_ms':300,'finished_ms':301},'slowest_js':'/components/example.js'}
    frame={'trace':'web.startup.frame','metrics':{'frame_ms':332,'visible':1}}
    payload=(json.dumps(summary)+'\n'+json.dumps(frame)+'\n').encode()
    s=NS(_stdout='',_process=NS(readAllStandardOutput=Mock(side_effect=[payload[:35],payload[35:]])),_forge_trace=Mock(),_startup_started=10.0,view=Mock())
    trace=func('_startup_trace','option_settings_window.py',time=NS(monotonic=lambda:10.5))
    s._startup_trace=lambda event,**fields:trace(s,event,**fields)
    receive=func('_on_output','option_settings_window.py')
    receive(s);s._forge_trace.assert_not_called()
    receive(s)
    s._forge_trace.assert_any_call('web.startup.summary',elapsed_ms=500.0,metrics=summary['metrics'],slowest_js=summary['slowest_js'])
    s._forge_trace.assert_any_call('web.startup.frame',elapsed_ms=500.0,metrics=frame['metrics'])
    assert s._forge_trace.call_count==2 and s._stdout==''
    s.view.load.assert_not_called()
