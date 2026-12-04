"""Regression for the reported dead QMenu and invisible background feedback."""
import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock
import pytest
import menu_lifecycle as ml
import processing_display as pd

ROOT = Path(__file__).resolve().parents[1]


def method(file, name, env):
    tree = ast.parse((ROOT/'src'/file).read_text(encoding='utf-8'))
    fn = next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),file,'exec'),env)
    return env[name]


def test_terminal_filter_ignores_disposed_root_and_unrelated_events(monkeypatch):
    kinds = NS(ActionAdded=1, Show=2, MouseButtonPress=3, MouseButtonRelease=4, KeyPress=5)
    class QObject:
        def __init__(self, parent): pass
    class QMenu:
        def __init__(self):
            self.alive=True
            self.aboutToShow=Mock();self.aboutToHide=Mock();self.triggered=Mock()
            self.isVisible=Mock(return_value=True);self.installEventFilter=Mock()
        def actions(self): return []
    core=ModuleType('PySide6.QtCore');core.QObject=QObject;core.QEvent=NS(Type=kinds);core.Qt=NS()
    widgets=ModuleType('PySide6.QtWidgets');widgets.QMenu=QMenu
    shiboken=ModuleType('shiboken6');shiboken.isValid=lambda o:o.alive
    for name,mod in [('PySide6.QtCore',core),('PySide6.QtWidgets',widgets),('shiboken6',shiboken)]:monkeypatch.setitem(sys.modules,name,mod)
    root=QMenu();ml.install_terminal_menu(root);f=root._frb_terminal_filter
    child=QMenu();f.attach(child)
    assert f.eventFilter(child,NS(type=lambda:99)) is False
    root.isVisible.assert_not_called()
    root.alive=False;root.isVisible.side_effect=RuntimeError('Internal C++ object already deleted')
    for kind in (1,2,3,4,5,99):
        assert f.eventFilter(child,NS(type=lambda:kind)) is False
    f.cleanup();f.prepare()
    root.isVisible.assert_not_called()


def test_launch_shortcut_does_not_probe_modal_for_paint_event():
    owns=Mock(side_effect=AssertionError('not a keyboard event'))
    modal=Mock(side_effect=AssertionError('not a keyboard event'))
    fn=method('expanded_view.py','_launch_action_menu_keyboard',dict(QEvent=NS(Type=NS(KeyPress=1,KeyRelease=2,ContextMenu=3)),QApplication=NS(activeModalWidget=modal)))
    assert fn(NS(_launch_owns_keyboard_source=owns),object(),NS(type=lambda:99)) is False
    owns.assert_not_called();modal.assert_not_called()


def test_webengine_callback_defers_native_execution_and_clears_pending():
    queued=[]
    page=NS(runJavaScript=Mock())
    url='http://127.0.0.1:1234/'
    owner=NS(_action_claimed_sequence=None,_trace_poll_state=Mock(),_action_pending=False,_action_polling=True,_close_pending=False,_close_approved=False,_action_origin=url,_document_path='doc.json',view=NS(url=lambda:NS(toString=lambda:url+'?native=1'),page=lambda:page),_run_action=Mock(return_value={'success':True,'message':'完了'}))
    env=dict(QTimer=NS(singleShot=lambda ms,fn:queued.append(fn)),json=json)
    receive=method('option_settings_window.py','_receive_action',env)
    dispatch=method('option_settings_window.py','_dispatch_action',env)
    owner.dialog_owner=lambda:owner
    owner._dispatch_action=lambda req:dispatch(owner,req)
    packet=lambda n:json.dumps({'stage':'api.accepted','sequence':n,'request':{'id':n}})
    receive(owner,packet(1));receive(owner,packet(2))
    assert len(queued)==1 and owner._action_pending and not owner._action_polling
    owner._run_action.assert_not_called()
    queued.pop()()
    assert not owner._action_pending
    owner._run_action.assert_called_once_with('doc.json',{'id':1},owner)
    assert 'frbFinishAction' in page.runJavaScript.call_args.args[0]
    receive(owner,packet(1))  # no duplicate when JS still holds the request
    assert not queued
    receive(owner,None);receive(owner,'broken')
    assert not queued
    owner._trace_poll_state.assert_called_with('callback.invalid',payload_type='str')
    owner._run_action.side_effect=RuntimeError('failed')
    receive(owner,packet(3));queued.pop()()
    assert not owner._action_pending and 'failed' in page.runJavaScript.call_args.args[0]


def test_webengine_poll_uses_main_world_and_logs_stalled_callback():
    url='http://127.0.0.1:1234/'
    page=NS(runJavaScript=Mock())
    owner=NS(_action_pending=False,_action_polling=False,_close_pending=False,
             _close_approved=False,_action_origin=url,_action_poll_started=None,
             _action_poll_warned=False,_action_poll_state=None,_forge_trace=Mock(),
             _receive_action=Mock(),view=NS(url=lambda:NS(toString=lambda:url+'?native=1'),page=lambda:page))
    clock=Mock(return_value=10.0)
    env=dict(time=NS(monotonic=clock))
    poll=method('option_settings_window.py','_poll_action',env)
    trace=method('option_settings_window.py','_trace_poll_state',env)
    owner._trace_poll_state=lambda stage,**kw:trace(owner,stage,**kw)
    poll(owner)
    assert owner._action_polling
    source,world,callback=page.runJavaScript.call_args.args
    assert 'frbTakeAction' in source and world==0 and callback==owner._receive_action
    clock.return_value=16.0
    poll(owner);poll(owner)
    owner._forge_trace.assert_called_once_with('web.action.state',stage='callback.timeout')
    page.runJavaScript.assert_called_once()
    owner._action_polling=False
    page.runJavaScript.side_effect=RuntimeError('Qt failure')
    poll(owner)
    assert not owner._action_polling
    owner._forge_trace.assert_called_with('web.action.state',stage='callback.error',error_type='RuntimeError')
    owner._trace_poll_state('idle',sequence=0);owner._trace_poll_state('idle',sequence=0)
    assert owner._forge_trace.call_count==3


@pytest.mark.parametrize('failure',[False,True])
def test_modeless_progress_paints_before_worker_and_always_closes(monkeypatch,failure):
    events=[]
    class Timer:
        def __init__(self):self.timeout=NS(connect=lambda fn:None)
        def setInterval(self,ms):pass
        def start(self):events.append('timer_start')
        def stop(self):events.append('timer_stop')
    core=ModuleType('PySide6.QtCore');core.QTimer=Timer
    monkeypatch.setitem(sys.modules,'PySide6.QtCore',core)
    dialog=Mock()
    for name in ('configure_modeless','show','raise_','close','deleteLater'):
        getattr(dialog,name).side_effect=lambda n=name:events.append(n)
    app=Mock();app.processEvents.side_effect=lambda flag:events.append('paint')
    manager=pd.ProcessingDisplay(app,'wait','exclude',lambda *a,**k:dialog)
    def worker(callback):
        assert events==['configure_modeless','show','raise_','paint','timer_start']
        events.append('worker');return callback()
    monkeypatch.setattr(pd,'_run_qt_background',worker)
    monkeypatch.setattr(pd,'_finish_modeless_visibility',lambda t:events.append('min_visible'))
    def operation(report):
        report({'type':'MESSAGE','message':'実行中'})
        if failure:raise OSError('failure')
        return 'ok'
    if failure:
        with pytest.raises(OSError):manager.run_reported(operation,modeless=True)
    else:assert manager.run_reported(operation,modeless=True)=='ok'
    assert events[-3:]==['min_visible','close','deleteLater']
    dialog.report.assert_called_once_with({'type':'MESSAGE','message':'実行中'})
    app.setOverrideCursor.assert_not_called()
    app.restoreOverrideCursor.assert_not_called()


def test_real_qt_modeless_progress_paints_and_allows_unrelated_click():
    import os
    import threading
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    pytest.importorskip('PySide6.QtWidgets')
    from PySide6.QtCore import Qt, QTimer, QEventLoop, QObject, QEvent
    from PySide6.QtWidgets import QApplication, QPushButton
    from PySide6.QtTest import QTest
    from processing_dialog import FilesOperationProgress
    app=QApplication.instance() or QApplication([])
    owner=QPushButton('Unrelated operation');owner.show()
    clicked=[];owner.clicked.connect(lambda:clicked.append(True))
    dialogs=[];painted=[];observed=[];closed=[];release=threading.Event()
    class Observer(QObject):
        def eventFilter(self,obj,event):
            if event.type()==QEvent.Type.Paint:painted.append(True)
            if event.type()==QEvent.Type.Close:closed.append(True)
            return False
    observer=Observer()
    def factory(*args,**kwargs):
        dialog=FilesOperationProgress(*args,**kwargs);dialogs.append(dialog)
        dialog.installEventFilter(observer);dialog.heading.installEventFilter(observer)
        return dialog
    manager=pd.ProcessingDisplay(app,Qt.CursorShape.WaitCursor,QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents,factory)
    def work(report):
        report({'type':'PROGRESS','message':'集計中','current':2,'total':5})
        assert release.wait(4), 'GUI failed to receive progress and independent input'
        return 'done'
    def inspect():
        if not dialogs or not dialogs[0].isVisible():return
        d=dialogs[0]
        if d.bar.isVisible() and d.bar.value()==2:
            observed.append((d.windowModality(),app.overrideCursor(),d.heading.text()))
            QTest.mouseClick(owner,Qt.MouseButton.LeftButton)
            release.set();timer.stop()
    timer=QTimer();timer.timeout.connect(inspect);timer.start(50)
    try:
        assert manager.run_reported(work,parent=owner,modeless=True)=='done'
    finally:
        release.set();timer.stop();owner.close()
    assert clicked and painted and closed
    assert observed[0][0]==Qt.WindowModality.NonModal and observed[0][1] is None
    assert '集計中' in observed[0][2]
