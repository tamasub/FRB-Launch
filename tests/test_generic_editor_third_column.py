"""Portable behavioral contracts for the actual Qt host method bodies.
Windows QWidget/WebEngine rendering and native shortcuts still need smoke tests.
"""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from functools import partial
from frb_webview import create_view

ROOT = Path(__file__).resolve().parents[1]

def fn(file, name, **env):
    tree = ast.parse((ROOT/'src'/file).read_text(encoding='utf8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), file, 'exec'), env)
    return env[name]

@pytest.mark.parametrize('inline', [False, True])
def test_files_route_uses_actual_editor_root_before_native_shell(tmp_path, inline):
    import json
    root = tmp_path/'actual'; (root/'defs').mkdir(parents=True)
    (root/'defs'/'doc.json').write_text('{"editor":"generic_editor"}')
    data = tmp_path/'doc.json';data.write_text(json.dumps({'view_def':{'editor':'generic_editor'} if inline else 'doc.json'}))
    launcher = NS(expander=lambda: NS(values={'studio_root':str(tmp_path/'stale')}), generic_document_root=Mock(return_value=root))
    view = NS(_workspace_mode='files', launcher=launcher, show_generic_document_preview=Mock(return_value=True))
    assert fn('expanded_view.py','preview_bookmark_from_list')(view, {'_file':str(data)})
    view.show_generic_document_preview.assert_called_once_with(str(data))
    launcher.generic_document_root.assert_called_once_with(str(tmp_path/'stale'))


def test_new_dock_uses_existing_editor_without_new_server_and_reselect_preserves():
    widget = NS(_close_pending=False, _close_approved=False, _document_path=Path('文書.json'),
                hide=Mock(), setParent=Mock(), rebind_editor_view=Mock(), setMinimumSize=Mock(), show=Mock(), leave_desktop_shell=Mock(),
                isWindow=lambda: False, isVisible=lambda: False,
                destroyed=NS(connect=Mock()), view=NS(setFocus=Mock()))
    panel = NS(_generic_widget=None, _target=None, _process=None, _external_key=None,
               release_generic_for_switch=Mock(return_value=True), content_stack=Mock(),
               title_label=Mock(), _sync_popout_button=Mock(), _generic_destroyed=Mock())
    open_doc = fn('studio_preview_panel.py','open_generic_document', Qt=NS(WindowType=NS(Widget=1)))
    assert open_doc(panel, widget)
    assert panel._generic_widget is widget
    panel.title_label.setText.assert_called_with('FRB Forger — 文書.json')
    widget.leave_desktop_shell.assert_called_once_with()
    widget.setParent.assert_called_once_with(panel.content_stack, 1)
    widget.rebind_editor_view.assert_called_once_with()
    panel.content_stack.addWidget.assert_called_once_with(widget)
    assert open_doc(panel, widget)
    panel.content_stack.addWidget.assert_called_once_with(widget)
    widget.destroyed.connect.assert_called_once()
    panel.release_generic_for_switch.assert_called_once()


def test_popout_preserves_live_widget_and_refuses_during_close():
    widget = desktop_widget()
    widget._close_pending = True
    panel = NS(_generic_widget=widget, content_stack=Mock(), host=object(),
               _sync_popout_button=Mock())
    release = release_method()
    assert not release(panel)
    assert panel._generic_widget is widget
    panel.content_stack.removeWidget.assert_not_called()
    widget._close_pending=False
    assert release(panel)
    assert panel._generic_widget is None
    panel.content_stack.removeWidget.assert_called_once_with(widget)
    widget.setParent.assert_not_called()
    widget.rebind_editor_view.assert_not_called()
    widget.show_desktop.assert_called_once_with((1220, 450, 700, 600), activate=False)
    panel.content_stack.setCurrentWidget.assert_called_once_with(panel.host)



def desktop_widget():
    point = NS(x=lambda: 1500, y=lambda: 650)
    screen = NS(width=lambda: 1920, height=lambda: 1050, left=lambda: 0,
                top=lambda: 0, right=lambda: 1919, bottom=lambda: 1049)
    return NS(_close_pending=False, _close_approved=False, _desktop_flags=2,
              _frb_desktop_geometry=None, _document_path=Path('文書.json'),
              mapToGlobal=Mock(return_value=point), size=lambda: NS(width=lambda:700,height=lambda:600),
              screen=lambda: NS(availableGeometry=lambda:screen), hide=Mock(),
              setParent=Mock(),rebind_editor_view=Mock(),setMinimumSize=Mock(),resize=Mock(),move=Mock(),show=Mock(),
              setAttribute=Mock(),raise_=Mock(),activateWindow=Mock(),view=NS(setFocus=Mock()),
              leave_desktop_shell=Mock(), show_desktop=Mock(), activate_desktop=Mock(), is_desktop=lambda:True,
              destroyed=NS(connect=Mock()))


def release_method():
    return fn('studio_preview_panel.py','release_generic_for_switch',
              Qt=NS(WidgetAttribute=NS(WA_ShowWithoutActivating=3)), QPoint=lambda x,y:(x,y), QRect=lambda *v:v)


def test_explicit_popout_hides_column_before_foreground_handoff():
    widget=desktop_widget()
    calls=[]
    panel=NS(_generic_widget=widget, content_stack=Mock(),host=object(),_sync_popout_button=Mock(),
             popout_requested=NS(emit=lambda:calls.append('hide pane')))
    panel.release_generic_for_switch=lambda:release_method()(panel)
    widget.activate_desktop.side_effect=lambda:calls.append('activate desktop')
    pop=fn('studio_preview_panel.py','pop_out_generic_document')
    assert pop(panel)
    assert calls==['hide pane','activate desktop']
    assert not pop(panel)  # repeated release cannot hide an unrelated guest


def test_return_roundtrip_reuses_web_page_and_saved_desktop_geometry():
    widget=desktop_widget()
    geometry=NS(x=lambda:100,y=lambda:120,width=lambda:850,height=lambda:620)
    widget.isWindow=lambda:True
    widget.isVisible=lambda:True
    widget.normalGeometry=lambda:geometry
    widget.leave_desktop_shell.side_effect=lambda:setattr(widget,'_frb_desktop_geometry',geometry)
    widget._process=object()
    page=object()
    widget.view.page=lambda:page
    panel=NS(_generic_widget=None,_target=None,_process=None,_external_key=None,
             content_stack=Mock(),host=object(),title_label=Mock(),_sync_popout_button=Mock(),
             _generic_destroyed=Mock())
    panel.release_generic_for_switch=lambda:release_method()(panel)
    open_doc=fn('studio_preview_panel.py','open_generic_document',Qt=NS(WindowType=NS(Widget=1)))
    process=widget._process
    for _ in range(2):
        assert open_doc(panel,widget)
        assert panel._generic_widget is widget
        assert panel.release_generic_for_switch()
        assert panel._generic_widget is None
        assert widget._process is process and widget.view.page() is page
    assert widget.show_desktop.call_args_list[-1].args==((100,120,850,620),)
    widget.destroyed.connect.assert_called_once()
    widget.activate_desktop.assert_not_called() # automatic release doesn't steal focus


def test_desktop_return_uses_existing_widget_and_refuses_stale_session():
    widget=desktop_widget();widget.label=Mock()
    view=NS(isHidden=lambda:False,show_files_view=Mock(),show_generic_document_preview=Mock(return_value=True))
    launch=NS(generic_document_session=Mock(return_value=widget),expanded_view=view,view_mode='expanded',
              isVisible=lambda:False,isMinimized=lambda:False,show_launcher_normal_or_saved=Mock(),
              raise_=Mock(),activateWindow=Mock())
    redock=fn('app.py','redock_generic_document')
    assert redock(launch,widget)
    launch.show_launcher_normal_or_saved.assert_called_once()
    view.show_generic_document_preview.assert_called_once_with(str(widget._document_path),existing_widget=widget)
    launch.generic_document_session.return_value=None
    assert not redock(launch,widget)
    view.show_generic_document_preview.assert_called_once()


def test_deferred_return_does_not_resurrect_closed_widget():
    widget=desktop_widget()
    launch=NS(generic_document_session=Mock(return_value=None))
    view=NS(launcher=launch)
    assert not fn('expanded_view.py','show_generic_document_preview')(view,'文書.json',existing_widget=widget)


def test_return_button_does_not_close_or_reopen_document():
    widget=desktop_widget();widget.isWindow=lambda:True;widget._redock_document=Mock()
    request=fn('option_settings_window.py','request_redock')
    request(widget)
    widget._redock_document.assert_called_once_with(widget)
    widget._close_pending=True
    request(widget)
    widget._redock_document.assert_called_once()


def test_preview_close_delegates_to_existing_document_confirmation():
    widget=NS(close=Mock())
    panel=NS(_generic_widget=widget,isHidden=lambda:False)
    view=NS(studio_preview=panel,_hide_studio_preview_only=Mock())
    fn('expanded_view.py','close_studio_preview')(view)
    widget.close.assert_called_once()
    view._hide_studio_preview_only.assert_not_called()


def test_native_save_entry_point_is_shared_for_both_modes():
    for document in (None, Path('doc.json')):
        page=NS(runJavaScript=Mock())
        widget=NS(_document_path=document,view=NS(page=lambda:page))
        fn('option_settings_window.py','request_save')(widget)
        page.runJavaScript.assert_called_once_with('window.frbEditorSave && window.frbEditorSave()')
    source=(ROOT/'src'/'option_settings_window.py').read_text(encoding='utf8')
    assert 'QShortcut(QKeySequence("Ctrl+S"), self)' in source
    assert 'WidgetWithChildrenShortcut' in source
    assert 'self._save_shortcut.activated.connect(self.request_save)' in source


def test_folder_history_and_width_have_independent_generic_editor_owner():
    from third_column_folder_history import ThirdColumnFolderHistory
    from third_column_width_preferences import width_setting, list_setting
    history=ThirdColumnFolderHistory()
    assert history.remember('generic_editor', r'C:\研究\文書.json')
    assert history.candidates()==(r'C:\研究',)
    assert width_setting('generic_editor')!=width_setting('studio')
    assert list_setting('generic_editor')!=list_setting('options')


def test_explicit_popout_tool_mode_dismisses_launch_not_editor():
    widget=desktop_widget()
    panel=NS(_generic_widget=widget, release_generic_for_switch=Mock(return_value=True),
             launcher=NS(dismiss_on_outside_click=True,dismiss=Mock()),popout_requested=NS(emit=Mock()))
    pop=fn('studio_preview_panel.py','pop_out_generic_document')
    assert pop(panel)
    panel.launcher.dismiss.assert_called_once()
    widget.activate_desktop.assert_called_once()


def test_rebind_replaces_only_surface_not_page_or_process():
    old=Mock();new=Mock();page=object();process=object();profile=object();layout=Mock()
    layout.indexOf.return_value=0
    widget=NS(_document_path=Path('doc.json'),view=old,_page=page,_process=process,_profile=profile,
              _editor_layout=layout,_apply_editor_surface_background=Mock(),update=Mock())
    widget._release_view=lambda:fn('option_settings_window.py','_release_view')(widget)
    fn('option_settings_window.py','rebind_editor_view',create_view=partial(create_view, view_factory=Mock(return_value=new)))(widget)
    assert widget.view is new and widget._page is page and widget._process is process and widget._profile is profile
    old.setPage.assert_called_once_with(None);new.setPage.assert_called_once_with(page)
    layout.removeWidget.assert_called_once_with(old);layout.insertWidget.assert_called_once_with(0,new,1)
    old.hide.assert_called_once();old.deleteLater.assert_called_once();new.show.assert_called_once()
    new.load.assert_not_called();layout.activate.assert_called_once()


def test_fresh_desktop_shell_is_separate_from_session_and_preserves_page():
    shell=Mock();shell.body=Mock();page=object();process=object();new=Mock();factory=Mock(return_value=new)
    widget=NS(_desktop_shell=None,_frb_desktop_geometry=None,_redock_document=Mock(),
              hide=Mock(),setParent=Mock(),return_button=Mock(),show=Mock(),label=Mock(),destroyed=Mock(),
              _release_view=Mock(),_editor_footer=Mock(),_apply_native_titlebar_theme=Mock(),activate_desktop=Mock(),
              _page=page,_process=process,_trace_desktop_surface=Mock())
    calls=[];shell.show.side_effect=lambda:calls.append('shell shown')
    factory.side_effect=lambda parent:(calls.append('new surface') or new)
    show=fn('option_settings_window.py','show_desktop',_ForgerDesktopShell=Mock(return_value=shell),
            create_view=partial(create_view, view_factory=factory),QHBoxLayout=Mock(),QTimer=NS(singleShot=Mock()),
            Qt=NS(WidgetAttribute=NS(WA_ShowWithoutActivating=2)))
    show(widget,(1,2,700,600),activate=False)
    assert widget._desktop_shell is shell and widget._page is page and widget._process is process
    widget.setParent.assert_not_called();widget.show.assert_not_called()
    factory.assert_called_once_with(shell);new.setPage.assert_called_once_with(page)
    shell.body.addWidget.assert_called_once_with(new,1);widget._release_view.assert_called_once_with()
    shell.setGeometry.assert_called_once_with((1,2,700,600))
    assert calls==['shell shown','new surface'];widget.activate_desktop.assert_not_called()
    show(widget);widget.activate_desktop.assert_called_once();factory.assert_called_once()
    leave=fn('option_settings_window.py','leave_desktop_shell');leave(widget)
    assert widget._desktop_shell is None and widget._frb_desktop_geometry is shell.normalGeometry.return_value
    widget._editor_footer.addWidget.assert_any_call(widget.label,1);shell.deleteLater.assert_called_once()


def test_web_confirmation_does_not_use_origin_as_title():
    owner=NS(dialog_owner=Mock(),_document_path=Path("doc.json"),_confirm_close=Mock(return_value=1))
    confirm=fn('option_settings_window.py','javaScriptConfirm',QMessageBox=NS(StandardButton=NS(Yes=1)))
    assert confirm(NS(editor=owner),'http://127.0.0.1/?token=secret','未保存の変更を破棄しますか？')
    owner._confirm_close.assert_called_once_with('FRB Forger','未保存の変更を破棄しますか？',owner=owner.dialog_owner.return_value,yes_text='OK',no_text='Cancel')
    owner._confirm_close.return_value=2;assert not confirm(NS(editor=owner),'url','message')


def test_breadcrumb_chevron_offsets_are_scoped_to_files():
    source=(ROOT/'src/expanded_view.py').read_text(encoding='utf8')
    tree=ast.parse(source)
    calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='combo_chevron_icon']
    assert len(calls)==2
    for call in calls:
        assert {k.arg:ast.literal_eval(k.value) for k in call.keywords}=={'offset_x':2,'offset_y':1}


@pytest.mark.parametrize('document,title', [(Path('doc.json'),'FRB Forger'),(None,'FRB Launch')])
def test_web_dialogs_share_launcher_confirmation_and_notice(document,title):
    owner=NS(dialog_owner=Mock(),_document_path=document,_confirm_close=Mock(return_value=1),_show_notice=Mock())
    box=NS(StandardButton=NS(Yes=1),Icon=NS(Information=3))
    confirm=fn('option_settings_window.py','javaScriptConfirm',QMessageBox=box)
    alert=fn('option_settings_window.py','javaScriptAlert',QMessageBox=box)
    assert confirm(NS(editor=owner),'secret URL','confirm')
    owner._confirm_close.assert_called_once_with(title,'confirm',owner=owner.dialog_owner.return_value,yes_text='OK',no_text='Cancel')
    alert(NS(editor=owner),'secret URL','alert')
    owner._show_notice.assert_called_once_with(3,title,'alert',owner=owner.dialog_owner.return_value)


def test_all_editor_constructors_supply_common_dialog_callbacks():
    count=0
    for filename in ('app.py','studio_preview_panel.py'):
        tree=ast.parse((ROOT/'src'/filename).read_text(encoding='utf8'))
        for call in ast.walk(tree):
            if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Name) or call.func.id!='OptionSettingsWindow': continue
            count+=1
            kw={k.arg:ast.unparse(k.value) for k in call.keywords}
            receiver='self' if filename=='app.py' else 'self.launcher'
            assert kw['confirm_close']==receiver+'.ask_remote_confirmation'
            assert kw['show_notice']==receiver+'.show_launch_notice'
    assert count==3
