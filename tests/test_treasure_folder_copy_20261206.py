"""Launch folder Treasure entry, native clipboard completion and cancellation (Qt-free)."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
from context_menu_config import load_context_menus, visible_context_entries

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT/'src/app.py').read_text(encoding='utf-8')
HOST = (ROOT/'src/option_settings_window.py').read_text(encoding='utf-8')


def method(source, cls, name, env):
    owner = next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name==cls)
    fn = next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name==name)
    ns = dict(env)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),name,'exec'),ns)
    return ns[name]


def test_folder_dispatch_captures_target_not_current_directory(tmp_path):
    selected=tmp_path/'選択';selected.mkdir()
    file=tmp_path/'file.md';file.touch()
    owner=NS(error=Mock(),open_treasure_explorer=Mock())
    fn=method(APP,'Launcher','perform_filesystem_context_action',{'Path':Path,'QTimer':NS(singleShot=lambda _,cb:cb())})
    fn(owner,'treasure_explore',str(selected),'folder')
    owner.open_treasure_explorer.assert_called_once_with(selected)
    fn(owner,'treasure_explore',str(file),'file')
    assert owner.open_treasure_explorer.call_count==1
    assert not owner.error.called


def test_background_folder_menu_places_treasure_immediately_after_paste(tmp_path):
    class Menu:
        def __init__(self): self.items=[]
        def addAction(self,title,callback=None):
            a=NS(title=title,callback=callback,setEnabled=Mock(),setIcon=Mock(),setIconVisibleInMenu=Mock(),isSeparator=lambda:False)
            self.items.append(a);return a
        def addSeparator(self): self.items.append(NS(title='---',isSeparator=lambda:True,setVisible=Mock()))
        def actions(self): return self.items
        def setMinimumWidth(self,*_): pass
        def setMaximumWidth(self,*_): pass
    current=tmp_path/'current';current.mkdir();chosen=tmp_path/'chosen';chosen.mkdir()
    menu=Menu()
    def new(m,**_):return NS(menuAction=lambda:m.addAction('新規作成'))
    owner=NS(expanded_view=NS(current_directory=lambda:str(current),add_lane_new_submenu=new),
             _create_files_context_menu=lambda *_:menu,_context_paste_enabled=lambda *_:True,
             perform_filesystem_context_action=Mock(),error=Mock())
    fn=method(APP,'Launcher','show_expanded_background_paste_menu',{
        'Path':Path,'load_context_menus':load_context_menus,'visible_context_entries':visible_context_entries,
        'CONTEXT_MENU_OPTIONS':ROOT/'config/context_menu_options.json','context_action_icon':lambda _:'icon',
        'QTimer':NS(singleShot=lambda _,cb:cb())})
    assert fn(owner,'pos',files_exp_rename_target=str(chosen),return_menu=True) is menu
    labels=[a.title for a in menu.items]
    i=labels.index('貼り付け');assert labels[i+1:i+5]==['---','宝箱から探索','---','新規作成'],labels
    menu.items[i+2].callback(True)
    owner.perform_filesystem_context_action.assert_called_once_with('treasure_explore',str(chosen),'folder')


def test_native_ready_copy_cancel_and_late_callback():
    clipboard=Mock()
    fn=method(HOST,'OptionSettingsWindow','_quick_dive_result',{'json':json,'QGuiApplication':NS(clipboard=lambda:clipboard)})
    for state,expected in [({'done':True,'text':'日本語\n本文'},'日本語\n本文'),({'done':True},None)]:
        timer=NS(isActive=Mock(return_value=True),stop=Mock())
        owner=NS(_treasure_folder=Path('.'),_quick_timer=timer,_quick_dive_polling=True,
                 isVisible=lambda:False,label=NS(hide=Mock()),show=Mock(),raise_=Mock(),activateWindow=Mock(),close=Mock())
        fn(owner,json.dumps({'ready':True}))
        owner.show.assert_called_once();owner.activateWindow.assert_called_once();assert owner._quick_dive_ready
        clipboard.reset_mock();fn(owner,json.dumps(state))
        timer.stop.assert_called_once();owner.close.assert_called_once()
        if expected is None: clipboard.setText.assert_not_called()
        else: clipboard.setText.assert_called_once_with(expected)
        timer.isActive.return_value=False;clipboard.reset_mock();fn(owner,json.dumps({'done':True,'text':'late'}));clipboard.setText.assert_not_called()


def test_treasure_close_releases_host_and_hides_dialog():
    # Model QDialog's virtual reject dispatch and QWidget's nested-close guard.
    # Test the actual methods together, not a Mock of close().
    class Dialog:
        def close(self):
            if self.closing:
                return True  # nested QWidget.close cannot hide the dialog
            self.closing=True
            event=NS(accepted=True)
            event.ignore=lambda: setattr(event,'accepted',False)
            event.accept=lambda: setattr(event,'accepted',True)
            try:
                self.closeEvent(event)
                if event.accepted: self.visible=False
                return event.accepted
            finally: self.closing=False
        def closeEvent(self,event):
            if self.visible:
                self.reject()
                if self.visible: event.ignore()
        def reject(self):
            self.visible=False
            self.rejected+=1
    owner=next(n for n in ast.parse(HOST).body if isinstance(n,ast.ClassDef) and n.name=='OptionSettingsWindow')
    methods=[n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name in ('reject','closeEvent','_quick_dive_result')]
    cls=ast.ClassDef(name='TestDialog',bases=[ast.Name(id='Dialog',ctx=ast.Load())],keywords=[],body=methods,decorator_list=[])
    cb=Mock()
    scope={'Dialog':Dialog,'json':json,'QProcess':NS(ProcessState=NS(NotRunning=0)), 'QGuiApplication':NS(clipboard=lambda:cb)}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),'host','exec'),scope)
    for trigger in ('copy','cancel','escape','native-close'):
        d=scope['TestDialog']();d.visible=True;d.closing=False;d.rejected=0
        d._treasure_folder=Path('.');d._document_path=None;d._quick_dive_polling=True
        d._quick_timer=Mock();d._quick_timer.isActive.return_value=True
        d._quick_timer.stop.side_effect=lambda: setattr(d._quick_timer.isActive,'return_value',False)
        d._airgrid_dismiss_timer=Mock();d._airgrid_windows=[];d._desktop_shell=None
        d._process=Mock();d._process.state.return_value=1;d._process.waitForFinished.return_value=True
        cb.reset_mock()
        if trigger=='copy': d._quick_dive_result(json.dumps({'done':True,'text':'記事本文\n'}))
        elif trigger=='cancel': d._quick_dive_result(json.dumps({'done':True}))
        elif trigger=='escape': d.reject()
        else: assert d.close()
        assert not d.visible, trigger
        assert d.rejected==1, trigger
        d._process.terminate.assert_called_once()
        assert not d._quick_timer.isActive()
        d._airgrid_dismiss_timer.stop.assert_called_once()
        if trigger=='copy': cb.setText.assert_called_once_with('記事本文\n')
        else: cb.setText.assert_not_called()
        d._quick_dive_result(json.dumps({'done':True,'text':'late'}))
        assert cb.setText.call_count==int(trigger=='copy')
