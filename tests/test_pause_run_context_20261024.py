"""Replacement contract: explicit visible or opt-in hidden script execution."""
import ast
import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import subprocess

import pytest
import process_runner
import script_execution as execution
from context_menu_config import load_context_menus, visible_search_context_entries

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'config/context_menu_options.json'


def test_config_replaces_pause_and_keeps_search_readonly(tmp_path):
    menus = load_context_menus(CONFIG)
    assert [x for x in menus['file'] if x.get('action_id') in execution.SCRIPT_ACTIONS] == [
        {'action_id':'run_in_powershell','title':'PowerShellで実行'},
        {'action_id':'run_with_completion','title':'処理実行(完了💬付き)'}]
    assert not any(x.get('action_id') in execution.SCRIPT_ACTIONS for x in menus['folder'])
    assert not any(x.get('action_id') in execution.SCRIPT_ACTIONS for x in visible_search_context_entries(menus['file'], 'file'))
    assert not any(x.get('action_id') == 'run_with_pause' for x in menus['file'])
    data = json.loads(CONFIG.read_text(encoding='utf-8'))
    data['menus']['file'].append({'action_id':'run_with_pause','title':'legacy'})
    old = tmp_path / 'legacy.json'; old.write_text(json.dumps(data))
    assert load_context_menus(old) == menus


@pytest.mark.parametrize('suffix', ['.PS1','.py','.BAT','.cmd'])
def test_command_has_literal_path_and_visible_console(tmp_path, monkeypatch, suffix):
    path = tmp_path / ("O'Brian & 日本語 %foo% !" + suffix); path.touch()
    launch = Mock(); monkeypatch.setattr(execution, 'start_process', launch)
    execution.run_in_powershell(path)
    program,args,cwd = launch.call_args.args
    assert program == 'powershell.exe' and '-NoExit' in args
    command = base64.b64decode(args[-1]).decode('utf-16-le')
    assert str(path).replace("'","''") in command
    assert 'Set-Location -LiteralPath' in command and 'Read-Host' not in command
    assert cwd == str(tmp_path)
    assert launch.call_args.kwargs == {'show_console': True}


@pytest.mark.parametrize('suffix,code',[('.ps1',0),('.py',1),('.bat',0),('.CMD',7)])
def test_hidden_execution_uses_shared_boundary_and_records_output(tmp_path, monkeypatch, suffix, code):
    path=tmp_path / ('日本語 & %TEMP% !'+suffix); path.touch()
    monkeypatch.setattr(process_runner,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(subprocess,'CREATE_NO_WINDOW',0x08000000,raising=False)
    def run(command, **kwargs):
        assert kwargs['creationflags']==0x08000000
        assert kwargs['stdin']==subprocess.DEVNULL and kwargs['stderr']==subprocess.STDOUT
        assert kwargs['cwd']==str(tmp_path)
        assert not kwargs.get('shell')
        if suffix.lower() in ('.bat','.cmd'):
            assert command=='cmd.exe /d /v:off /s /c ""%FRB_COMPLETION_SCRIPT_PATH%""'
            assert kwargs['env']['FRB_COMPLETION_SCRIPT_PATH']==str(path)
        else:
            assert command[-1]==str(path)
            if suffix=='.ps1': assert '-NonInteractive' in command
            else: assert kwargs['env']['PYTHONIOENCODING']=='utf-8'
        kwargs['stdout'].write('通常出力\nエラー出力'.encode('utf-8'))
        return subprocess.CompletedProcess(command,code)
    monkeypatch.setattr(subprocess,'run',run)
    result=execution.execute_script(path,tmp_path/'logs')
    assert result.returncode==code and result.success==(code==0)
    assert execution.read_log(result)=='通常出力\nエラー出力'
    assert result.log_path.is_file()


def test_launch_error_and_unsupported_files(tmp_path,monkeypatch):
    path=tmp_path/'test.py';path.touch()
    def fail(*args,**kwargs):raise FileNotFoundError('py.exe')
    monkeypatch.setattr(execution,'run_internal_process',fail)
    result=execution.execute_script(path,tmp_path/'logs')
    assert not result.success and result.returncode is None
    assert 'py.exe' in execution.read_log(result)
    for ext in ('.exe','.txt','.lnk'):
        p=tmp_path/('x'+ext);p.touch()
        assert not execution.supports_script(p)
        with pytest.raises(ValueError):execution.visible_command(p)
    assert not execution.execute_script(tmp_path/'missing.py',tmp_path/'logs').success


def test_japanese_legacy_and_bounded_log(tmp_path):
    p=tmp_path/'sample.log';p.write_bytes('日本語'.encode('cp932'))
    r=execution.ScriptResult(p,0,0,p)
    assert execution.read_log(r)=='日本語'
    p.write_bytes(b'a'*30+b'last')
    assert execution.read_log(r,4).endswith('last')
    assert '末尾のみ' in execution.read_log(r,4)


def test_dispatch_only_explicit_action_and_keeps_commander():
    source=(ROOT/'src/app.py').read_text(encoding='utf-8')
    tree=ast.parse(source)
    launcher=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Launcher')
    menu=next(n for n in launcher.body if isinstance(n,ast.FunctionDef) and n.name=='show_launch_context_menu')
    action=next(n for n in launcher.body if isinstance(n,ast.FunctionDef) and n.name=='perform_filesystem_context_action')
    assert 'in SCRIPT_ACTIONS and not supports_script(path)' in ast.get_source_segment(source,menu)
    assert "action_id == 'run_with_completion' and kind == 'file'" in ast.get_source_segment(source,action)
    assert "action_id == 'commander_run' and kind == 'file'" in ast.get_source_segment(source,action)
    assert source.count('controller.submit(path)')==1
    ui=(ROOT/'src/script_completion_ui.py').read_text(encoding='utf-8')
    assert 'WindowDoesNotAcceptFocus' in ui and 'WA_ShowWithoutActivating' in ui
    tree = ast.parse(ui)
    balloon = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'CompletionBalloon')
    assert 'QTimer' not in ast.unparse(balloon)
    assert 'close.clicked.connect(self.close)' in ast.unparse(balloon)
    log = next(n for n in balloon.body if isinstance(n, ast.FunctionDef) and n.name == '_show_log')
    assert ast.unparse(log.body[-1]) == 'callback(result)'
    assert 'threading.Thread(target=work, daemon=True' in ui


@pytest.mark.parametrize('suffix', ['.ps1','.py','.BAT','.cmd','.exe','.txt'])
def test_actual_file_menu_exposes_only_supported_scripts(tmp_path,suffix):
    from context_menu_resolver import resolve_context_target
    from context_menu_config import visible_context_entries
    source=(ROOT/'src/app.py').read_text(encoding='utf-8')
    cls=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='Launcher')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='show_launch_context_menu')
    env=dict(Path=Path, resolve_context_target=resolve_context_target,load_context_menus=load_context_menus,
             visible_context_entries=visible_context_entries, CONTEXT_MENU_OPTIONS=CONFIG,context_action_icon=Mock())
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),'<menu>','exec'),env)
    path=tmp_path/('demo'+suffix);path.touch()
    class Menu:
        def __init__(self): self.actions={}
        def addAction(self,title,cb): self.actions[title]=cb;return Mock()
        def addSeparator(self):pass
        def isEmpty(self):return not self.actions
    menu=Menu()
    host=SimpleNamespace(data={'items':[{}]},selection=None,authored_items=[],stack=[],
        search=SimpleNamespace(text=lambda:''),_create_files_context_menu=lambda p:menu,
        _context_paste_enabled=lambda p:True,add_open_with_submenu=Mock(),hover_timer=Mock(),
        perform_filesystem_context_action=Mock())
    result=env['show_launch_context_menu'](host,(0,0),{'_browse_file':str(path),'item_kind':'command'},return_menu=True)
    assert result is menu
    for title, action in [('PowerShellで実行','run_in_powershell'),('処理実行(完了💬付き)','run_with_completion')]:
        assert (title in menu.actions)==execution.supports_script(path)
        if title in menu.actions:
            menu.actions[title](True)
            host.perform_filesystem_context_action.assert_called_with(action,str(path),'file')
    assert 'FRB Commanderで実行' not in menu.actions


@pytest.mark.skipif(__import__('os').name!='nt',reason='Windows CMD integration')
def test_windows_actual_batch_preserves_literal_path_and_exit_code(tmp_path):
    path=tmp_path/'日本語 & %TEMP% !.bat'
    path.write_bytes(b'@echo off\r\necho OUT\r\necho ERR 1>&2\r\nexit /b 7\r\n')
    result=execution.execute_script(path,tmp_path/'logs')
    assert result.returncode==7, execution.read_log(result)
    assert 'OUT' in execution.read_log(result) and 'ERR' in execution.read_log(result)


@pytest.mark.parametrize('success,color', [(True, '#468d68'), (False, '#bd5c4d')])
def test_completion_status_icon_paints_colored_disc_and_white_symbol(success, color):
    """Run the real paint method with a painter recorder, without needing Qt."""
    tree = ast.parse((ROOT/'src/script_completion_ui.py').read_text(encoding='utf-8'))
    icon = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'CompletionStatusIcon')
    method = next(n for n in icon.body if isinstance(n, ast.FunctionDef) and n.name == 'paintEvent')
    painter, pen, path = Mock(), Mock(), Mock()
    factory = Mock(return_value=painter)
    factory.RenderHint = SimpleNamespace(Antialiasing='antialias')
    env = dict(QPainter=factory, QColor=lambda value: value, QPen=Mock(return_value=pen),
               QRectF=lambda *args: args, QPointF=lambda *args: args,
               QPainterPath=Mock(return_value=path),
               Qt=SimpleNamespace(PenStyle=SimpleNamespace(NoPen='none'),
                                  PenCapStyle=SimpleNamespace(RoundCap='round'),
                                  PenJoinStyle=SimpleNamespace(RoundJoin='round')))
    exec(compile(ast.Module(body=[method], type_ignores=[]), '<paint>', 'exec'), env)
    env['paintEvent'](SimpleNamespace(success=success), None)
    painter.setBrush.assert_called_once_with(color)
    painter.drawEllipse.assert_called_once_with((0, 0, 40, 40))
    env['QPen'].assert_called_once_with('#ffffff', 3)
    if success:
        env['QPainterPath'].assert_called_once_with((11, 20))
        assert [c.args for c in path.lineTo.call_args_list] == [(18, 27), (30, 13)]
        painter.drawPath.assert_called_once_with(path)
        painter.drawLine.assert_not_called()
    else:
        assert [c.args for c in painter.drawLine.call_args_list] == [((13, 13), (27, 27)), ((27, 13), (13, 27))]
        painter.drawPath.assert_not_called()
    painter.end.assert_called_once_with()
