"""Exercise the actual main() startup and existing-instance branches without Qt."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import jump_list

ROOT = Path(__file__).resolve().parents[1]
MAIN = next(n for n in ast.parse((ROOT / 'src/app.py').read_text(encoding='utf-8')).body
            if isinstance(n, ast.FunctionDef) and n.name == 'main')


def run_statements(statements, env):
    fn = ast.FunctionDef(name='run', args=ast.arguments(posonlyargs=[], args=[],
                         kwonlyargs=[], kw_defaults=[], defaults=[]),
                         body=statements, decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[]))
    exec(compile(module, '<startup-contract>', 'exec'), env)
    return env['run']()


@pytest.mark.parametrize('argv, expected', [([], 'show'), (['--preview'], 'show'),
    (['--silent'], 'none'), (['--jump-item=folders'], 'menu'),
    (['--silent', '--jump-item=folders'], 'menu')])
def test_initial_startup(argv, expected):
    branch = next(n for n in MAIN.body if isinstance(n, ast.If)
                  and ast.unparse(n.test) == 'requested_jump_item')
    window = Mock()
    focus = Mock()
    close_splash = Mock()
    timer = SimpleNamespace(singleShot=lambda delay, fn: fn())
    run_statements([branch], dict(requested_jump_item=jump_list.requested_item(argv),
        silent_start='--silent' in argv, window=window, QTimer=timer,
        windows=SimpleNamespace(foreground=lambda: 123), request_executable_open_focus=focus,
        close_startup_splash=close_splash))
    assert window.summon.call_count == int(expected == 'show')
    assert window.summon_menu.call_count == int(expected == 'menu')
    if expected == 'menu':
        window.summon_menu.assert_called_once_with('folders')
    if expected == 'show':
        focus.assert_called_once_with(123, 'exe_startup')
        close_splash.assert_called_once_with()
    elif expected == 'menu':
        focus.assert_not_called()
        close_splash.assert_called_once_with()
    else:
        focus.assert_not_called()
        close_splash.assert_called_once_with()


@pytest.mark.parametrize('argv, payload', [([], b'show\n'), (['--preview'], b'show\n'),
    (['--silent'], None), (['--jump-item=folders'], jump_list.ipc_command('folders')),
    (['--silent', '--jump-item=folders'], jump_list.ipc_command('folders'))])
def test_already_running(argv, payload):
    branch = next(n for n in MAIN.body if isinstance(n, ast.If)
                  and ast.unparse(n.test) == 'not lock.tryLock(0)')
    lock = Mock(); lock.tryLock.return_value = False
    socket = Mock(); socket.waitForConnected.return_value = True
    factory = Mock(return_value=socket)
    result = run_statements([branch], dict(lock=lock, QLocalSocket=factory, name='FRBLaunch-test',
        jump_list=jump_list, requested_jump_item=jump_list.requested_item(argv),
        silent_start='--silent' in argv))
    assert result == 0
    if payload is None:
        factory.assert_not_called()
    else:
        socket.connectToServer.assert_called_once_with('FRBLaunch-test')
        socket.write.assert_called_once_with(payload)
        socket.waitForBytesWritten.assert_called_once_with(1000)


def test_launch_switches_are_not_passed_to_qt():
    assignment = next(n for n in MAIN.body if isinstance(n, ast.Assign)
                      and ast.unparse(n.targets[0]) == 'qt_args')
    env = dict(sys=SimpleNamespace(argv=['FRBLaunch.exe', '--silent', '--preview',
                  '--jump-item=folders', '-platform', 'windows']), jump_list=jump_list)
    exec(compile(ast.Module(body=[assignment], type_ignores=[]), '<qt-args>', 'exec'), env)
    assert env['qt_args'] == ['FRBLaunch.exe', '-platform', 'windows']


def test_startup_shortcut_is_silent():
    script = (ROOT / 'scripts/Set-LaunchStartup.ps1').read_text(encoding='utf-8')
    assert "$shortcut.Arguments = '--silent'" in script
    assert script.index('$shortcut.Arguments') < script.index('$shortcut.Save()')
